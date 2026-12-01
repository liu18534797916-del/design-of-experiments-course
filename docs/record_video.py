#!/usr/bin/env python3
"""Записать 30-секундное видео одного опыта.

Рассчитан на то, что стенд уже поднят с графикой:

    ros2 launch experiment_package experiment.launch.py gui:=true
    rviz2 -d docs/hw5_view.rviz --ros-args \
        -r /tf:=/scout/tf -r /tf_static:=/scout/tf_static

Подписки в hw5_view.rviz уже переписаны на /scout/..., а /tf и /tf_static
остаются глобальными в RViz, поэтому их надо перепривязать к пространству
имён стенда.

Скрипт расставляет окна Gazebo и RViz рядом, снимает область экрана
через ffmpeg x11grab и запускает один опыт. Окна двигаются через
Xlib/EWMH — xdotool и wmctrl в системе отсутствуют, поэтому логика
взята из rec.py прошлой работы (лежит в .scout_hw3_staging).

    python3 docs/record_video.py find         показать найденные окна
    python3 docs/record_video.py shot         сохранить кадр-постер
    python3 docs/record_video.py run [сек]    записать видео
"""
import argparse
import math
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, '/home/shuai/桌面/.scout_hw3_staging')

import rec  # noqa: E402

OUT = Path('/home/shuai/桌面/hw5_ws/docs/video')
VIDEO = OUT / 'experiment_30s.mp4'
POSTER = OUT / 'poster.png'

# Раскладка: Gazebo слева, RViz справа. Ширины 1060 + 800 оставляют
# запас под рамки окон mutter: при 1112 + 808 окно RViz упиралось в
# край экрана, и его панель инструментов обрезалась.
GEO = [
    ('Gazebo', (0, 0, 1060, 1040)),
    ('RViz', (1060, 0, 800, 1040)),
]

COMBO = 12          # max_vel_x = 0.65, max_vel_theta = 1.25 — середина плана
WARMUP = Path('/tmp/hw5_video_warmup.csv')
RUN = Path('/tmp/hw5_video_run.csv')


def set_above(on):
    """Прижать окна стенда поверх остальных на время записи.

    x11grab снимает экран целиком, поэтому окно IDE, получившее фокус
    (например, когда печатают команду), закрывает сцену: попытка
    1 декабря записала редактор вместо Gazebo. Состояние ABOVE держит
    окна сверху, даже если фокус уходит в другое место.
    """
    d = rec.X.XOpenDisplay(b':1')
    for patt, _ in GEO:
        wid, _, _ = rec.find(patt)
        if wid:
            rec.state_modify(d, wid, 1 if on else 0, '_NET_WM_STATE_ABOVE')
    rec.X.XSync(d, 0)
    rec.X.XCloseDisplay(d)


def prepare_stage():
    """Поставить сцену в исходное положение до старта записи.

    Опыт сам сбрасывает среду, но уже после включения ffmpeg, и робот
    телепортируется с прошлой цели на старт прямо в кадре. Здесь тот же
    сброс делается заранее: снять препятствия прошлого опыта и вернуть
    робота в design.START.
    """
    import rclpy
    from ros_gz_interfaces.msg import Entity
    from ros_gz_interfaces.srv import DeleteEntity, SetEntityPose
    from experiment_package import design

    rclpy.init()
    node = rclpy.create_node('hw5_stage_prep')
    try:
        rm = node.create_client(DeleteEntity, '/world/arena/remove')
        sp = node.create_client(SetEntityPose, '/world/arena/set_pose')
        for cli in (rm, sp):
            if not cli.wait_for_service(timeout_sec=15.0):
                print(f'  сервис {cli.srv_name} не поднялся', file=sys.stderr)
                return
        for idx in range(len(design.OBSTACLE_BANDS)):
            req = DeleteEntity.Request()
            req.entity.name = f'{design.OBSTACLE_PREFIX}_{idx}'
            req.entity.type = Entity.MODEL
            rclpy.spin_until_future_complete(node, rm.call_async(req),
                                            timeout_sec=5.0)
        x0, y0, yaw0 = design.START
        req = SetEntityPose.Request()
        req.entity.name = 'scout'
        req.entity.type = Entity.MODEL
        req.pose.position.x, req.pose.position.y = x0, y0
        req.pose.orientation.z = math.sin(yaw0 / 2.0)
        req.pose.orientation.w = math.cos(yaw0 / 2.0)
        rclpy.spin_until_future_complete(node, sp.call_async(req),
                                        timeout_sec=5.0)
        print(f'  сцена сброшена: робот в ({x0}, {y0})', file=sys.stderr, flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()


def run_experiment(out, timeout=None):
    """Один опыт в отдельном процессе; ошибки не валят запись."""
    cmd = ['ros2', 'run', 'experiment_package', 'run_experiment',
           '--only-combo', str(COMBO), '--reps', '1', '--out', str(out)]
    print('  запуск:', ' '.join(cmd), file=sys.stderr, flush=True)
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['find', 'shot', 'run'])
    ap.add_argument('secs', nargs='?', type=float, default=30.0)
    ap.add_argument('--fps', type=int, default=25)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)

    if args.cmd == 'find':
        for patt, box in GEO:
            wid, name, geo = rec.find(patt)
            print(f'{patt:10s} -> {name!r} 0x{wid:x} {geo}  цель {box}')
        return 0

    for p in (WARMUP, RUN):
        if p.exists():
            p.unlink()

    rec.arrange(GEO, settle=1.2)
    box, names = rec.region_of([p for p, _ in GEO])
    print(f'область записи {box} ({names})', file=sys.stderr, flush=True)

    if args.cmd == 'shot':
        rc, err = rec.shot_region(box, str(POSTER))
        print('кадр сохранён' if rc == 0 else f'ошибка: {err}')
        return rc

    # прогрев: первый опыт после старта стенда медленнее обычного
    print('прогрев...', file=sys.stderr, flush=True)
    warm = run_experiment(WARMUP)
    try:
        warm.wait(timeout=180)
    except subprocess.TimeoutExpired:
        warm.kill()

    prepare_stage()
    time.sleep(1.5)          # дать локализатору и RViz принять новую позу

    set_above(True)
    try:
        print(f'запись {args.secs:.0f} с...', file=sys.stderr, flush=True)
        rec.arrange(GEO, settle=0.6)      # поднять окна уже поверх всех
        proc = rec.start_region(str(VIDEO), box, fps=args.fps)
        time.sleep(1.0)
        trial = run_experiment(RUN)
        time.sleep(max(args.secs - 1.0, 1.0))
        rec.stop(proc)
    finally:
        set_above(False)
    print('видео:', VIDEO, os.path.getsize(VIDEO), 'байт', file=sys.stderr)
    if trial.poll() is None:
        trial.terminate()
    return 0


if __name__ == '__main__':
    sys.exit(main())
