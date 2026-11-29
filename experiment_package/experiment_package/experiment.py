"""Проведение опытов: сброс среды, один опыт, весь план.

Схема одного опыта:
    1. удалить препятствия предыдущего опыта;
    2. телепортировать робота в START (сервис Gazebo set_pose);
    3. заново инициализировать AMCL стартовой позой и дождаться TF;
    4. дать сканеру пару замеров с новой позы и очистить costmap
       (иначе в карте остаются «фантомные» препятствия от старой позы);
    5. заспавнить два новых неизвестных препятствия (create);
    6. убедиться, что ближнее препятствие попало в global_costmap;
    7. отправить цель NavigateToPose и замерить время по модельным часам.
"""
import os
import time

import rclpy
from ament_index_python.packages import get_package_share_directory
from tf2_ros import Buffer, TransformListener

from . import design
from .gazebo_control import GazeboControl
from .navigation_control import NavigationControl, sim_now
from .utils import append_csv, init_csv, read_csv

FIELDS = [
    'combo_id', 'level_x', 'level_theta', 'max_vel_x', 'max_vel_theta',
    'x1_coded', 'x2_coded', 'repetition',
    'obs1_x', 'obs1_y', 'obs2_x', 'obs2_y',
    'status', 'time_sim', 'time_wall', 'speed_ok', 'attempts', 'obs_seen',
    'stamp',
]

KEY_FIELDS = ('combo_id', 'repetition')


class Experiment:

    def __init__(self, node, out_csv, reps=design.REPETITIONS,
                 timeout=90.0, namespace='scout'):
        self.node = node
        self.out_csv = out_csv
        self.reps = reps
        self.timeout = timeout
        self.namespace = namespace

        self.gz = GazeboControl(node)
        self.tf_buffer = Buffer(node=node)
        self.tf_listener = TransformListener(self.tf_buffer, node)
        self.nav = NavigationControl(node, tf_buffer=self.tf_buffer)

        sdf_path = os.path.join(get_package_share_directory('experiment_package'),
                                'models', 'obstacle.sdf')
        with open(sdf_path, encoding='utf-8') as f:
            self.obstacle_sdf = f.read()

    # -- служебное ---------------------------------------------------------
    def wait_ready(self):
        if not self.gz.wait_for_services():
            self.node.get_logger().error('Сервисы Gazebo не поднялись')
            return False
        if not self.nav.wait_ready():
            return False
        return True

    def trials(self):
        combos = design.combinations()
        for combo in combos:
            for rep in range(1, self.reps + 1):
                layout = design.obstacle_layout(combo['combo_id'], rep)
                yield combo, rep, layout

    # -- среда -------------------------------------------------------------
    def reset_environment(self, layout):
        """Сброс среды перед опытом. Возвращает тайминги фаз (с, настенные)."""
        timings = {}
        t_start = time.monotonic()

        # 1. убрать препятствия прошлого опыта
        t0 = time.monotonic()
        for idx in range(len(design.OBSTACLE_BANDS)):
            self.gz.remove_obstacle(f'{design.OBSTACLE_PREFIX}_{idx}')
        rclpy.spin_once(self.node, timeout_sec=0.05)
        timings['remove'] = time.monotonic() - t0

        # 2. вернуть робота на старт
        t0 = time.monotonic()
        x0, y0, yaw0 = design.START
        self.gz.move_robot(self.namespace, x0, y0, yaw0)
        timings['teleport'] = time.monotonic() - t0

        # 3. вернуть робота на старт и подтвердить, что локализация его приняла
        t0 = time.monotonic()
        localized = self.nav.reset_pose(x0, y0, yaw0)
        timings['pose'] = time.monotonic() - t0
        timings['localized'] = localized

        # 4. пара замеров сканера с новой позы, затем очистка карт
        t0 = time.monotonic()
        self.nav.wait_costmaps_settled(settle_time=0.3)
        timings['preroll'] = time.monotonic() - t0
        t0 = time.monotonic()
        self.nav.clear_costmaps()
        timings['clear'] = time.monotonic() - t0

        # 5. неизвестные препятствия
        t0 = time.monotonic()
        for obs in layout:
            ok = self.gz.spawn_obstacle(obs['name'], obs['x'], obs['y'],
                                        self.obstacle_sdf)
            if not ok:
                self.node.get_logger().warn(
                    f"Не удалось заспавнить {obs['name']} в ({obs['x']}, {obs['y']})")
        timings['spawn'] = time.monotonic() - t0

        # 6. ближнее препятствие должно попасть в global_costmap
        t0 = time.monotonic()
        seen = self.nav.wait_obstacle_detected(layout[:1], timeout=5.0)
        timings['detect'] = time.monotonic() - t0
        timings['obs_seen'] = bool(seen and all(seen.values()))

        t0 = time.monotonic()
        self.nav.wait_costmaps_settled()
        timings['settle'] = time.monotonic() - t0
        timings['total'] = time.monotonic() - t_start
        return timings

    # -- один опыт ---------------------------------------------------------
    def do_trial(self, combo, rep, layout, detailed=False, max_attempts=3):
        """Один опыт с повторами при сбое навигации.

        Сбой (ABORTED/TIMEOUT) означает, что робот не доехал, и время в отчёт
        брать нельзя. Повтор идёт с тем же положением препятствий, поскольку
        именно оно является контролируемым условием повтора; число попыток
        пишется в CSV, чтобы отбраковка была видна в анализе.
        """
        attempts = 0
        timings = {}
        while True:
            attempts += 1
            timings = self.reset_environment(layout)
            if detailed:
                self.node.get_logger().info(
                    'тайминги сброса, с: ' + ', '.join(
                        f'{k}={v:.2f}' for k, v in timings.items()
                        if k not in ('localized', 'obs_seen'))
                    + f", localized={timings.get('localized')}"
                    + f", obs_seen={timings.get('obs_seen')}")

            gx, gy = design.GOAL
            if not timings.get('localized'):
                # Без подтверждённой стартовой позы отклик недействителен:
                # робот мог «уже стоять в цели», и опыт занял бы 0.05 с.
                status, dur_sim, dur_wall = 'NO_LOC', 0.0, 0.0
            else:
                status, dur_sim, dur_wall = self.nav.navigate(
                    gx, gy, 0.0, timeout=self.timeout)
            if status in ('SUCCEEDED', 'NO_LOC') or attempts >= max_attempts:
                break
            self.node.get_logger().warn(
                f'combo={combo["combo_id"]} rep={rep}: {status} после '
                f'{dur_sim:.1f} с, повтор {attempts + 1}/{max_attempts}')

        return {
            'combo_id': combo['combo_id'],
            'level_x': combo['level_x'],
            'level_theta': combo['level_theta'],
            'max_vel_x': combo['max_vel_x'],
            'max_vel_theta': combo['max_vel_theta'],
            'x1_coded': combo['x1_coded'],
            'x2_coded': combo['x2_coded'],
            'repetition': rep,
            'obs1_x': layout[0]['x'], 'obs1_y': layout[0]['y'],
            'obs2_x': layout[1]['x'], 'obs2_y': layout[1]['y'],
            'status': status,
            'time_sim': round(dur_sim, 3),
            'time_wall': round(dur_wall, 3),
            'speed_ok': self._last_speed_ok,
            'attempts': attempts,
            'obs_seen': timings.get('obs_seen', False),
            'stamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        }

    _last_speed_ok = True

    # -- весь план ---------------------------------------------------------
    def run(self, limit=None, retry_failed=False, only_combo=None):
        init_csv(self.out_csv, FIELDS)

        done = set()
        for row in read_csv(self.out_csv):
            if retry_failed and row['status'] != 'SUCCEEDED':
                continue
            done.add((row['combo_id'], row['repetition']))

        todo = [(c, r, lay) for c, r, lay in self.trials()
                if (str(c['combo_id']), str(r)) not in done]
        if only_combo is not None:
            todo = [t for t in todo if t[0]['combo_id'] == only_combo]
        if limit:
            todo = todo[:limit]

        total = len(todo)
        self.node.get_logger().info(
            f'Опытов к выполнению: {total} (уже в файле: {len(done)})')
        if total == 0:
            return

        cur_combo = None
        t_start = sim_now(self.node)
        for idx, (combo, rep, layout) in enumerate(todo, start=1):
            if combo['combo_id'] != cur_combo:
                ok = self.nav.set_speed_limits(combo['max_vel_x'],
                                               combo['max_vel_theta'])
                self._last_speed_ok = ok
                cur_combo = combo['combo_id']
                self.node.get_logger().info(
                    f"[комбинация {cur_combo}] max_vel_x={combo['max_vel_x']:.3f} "
                    f"max_vel_theta={combo['max_vel_theta']:.3f} "
                    f"(параметры применены: {ok})")

            row = self.do_trial(combo, rep, layout, detailed=idx <= 2)
            append_csv(self.out_csv, row, FIELDS)

            elapsed = sim_now(self.node) - t_start
            eta = elapsed / idx * (total - idx)
            self.node.get_logger().info(
                f"[{idx}/{total}] combo={row['combo_id']:02d} rep={rep:02d} "
                f"status={row['status']:<9s} t_sim={row['time_sim']:7.2f} с  "
                f"попыток={row['attempts']}  "
                f"осталось ~{eta / 60.0:5.1f} мин")

        self.node.get_logger().info(f'Готово. Результаты: {self.out_csv}')
