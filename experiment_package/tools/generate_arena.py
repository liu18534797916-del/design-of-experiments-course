#!/usr/bin/env python3
"""Генерация полигона для эксперимента (HW5, тема 2).

Один источник геометрии (WALLS) порождает сразу три артефакта:
  * worlds/arena.world   -- мир Gazebo Harmonic (стены + свет + физика);
  * maps/arena.pgm/.yaml -- статическую карту Nav2 для AMCL и global_costmap;
  * models/obstacle.sdf  -- SDF препятствия для /world/arena/create.

Совмещение источников принципиально: если карта и мир расходятся, AMCL
теряет локализацию, а планировщик считает реальные стены проходимыми.
"""
import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)

# --- Геометрия полигона (метры) -------------------------------------------
ARENA_W = 11.0
ARENA_H = 7.5
WALL_T = 0.2
WALL_H = 1.0

# Внутренняя стена делит полигон на два коридора, проход -- сверху.
# Высота стены выбрана так, чтобы верхний коридор (3.0..7.4 м) оставался
# проходимым при любом положении неизвестного препятствия.
WALLS = [
    (-WALL_T / 2.0, ARENA_H / 2.0, WALL_T, ARENA_H + WALL_T),           # левая
    (ARENA_W + WALL_T / 2.0, ARENA_H / 2.0, WALL_T, ARENA_H + WALL_T),  # правая
    (ARENA_W / 2.0, -WALL_T / 2.0, ARENA_W + WALL_T, WALL_T),           # нижняя
    (ARENA_W / 2.0, ARENA_H + WALL_T / 2.0, ARENA_W + WALL_T, WALL_T),  # верхняя
    (5.0, 1.5, WALL_T, 3.0),                                            # внутренняя
]

START = (1.0, 1.2, 0.0)   # x, y, yaw
GOAL = (9.6, 5.6)         # x, y

OBSTACLE_SIZE = (0.45, 0.45, 0.60)

# Полосы, внутри которых случайно ставятся неизвестные препятствия.
# Полоса 2 прижата к внутренней стене: над препятствием всегда остаётся
# не менее 1.3 м свободного коридора (проверено в check_bands.py).
OBSTACLE_BANDS = [
    # (x_min, x_max, y_min, y_max)
    (2.2, 3.9, 0.70, 2.60),
    (6.1, 8.6, 3.70, 4.70),
]

MAP_RES = 0.05
MAP_MARGIN = 0.5


def wall_sdf(index, cx, cy, sx, sy):
    return f"""    <model name="wall_{index}">
      <static>true</static>
      <pose>{cx:.3f} {cy:.3f} {WALL_H / 2.0:.3f} 0 0 0</pose>
      <link name="link">
        <collision name="collision">
          <geometry><box><size>{sx:.3f} {sy:.3f} {WALL_H:.3f}</size></box></geometry>
        </collision>
        <visual name="visual">
          <geometry><box><size>{sx:.3f} {sy:.3f} {WALL_H:.3f}</size></box></geometry>
          <material>
            <ambient>0.55 0.57 0.60 1</ambient>
            <diffuse>0.55 0.57 0.60 1</diffuse>
            <specular>0.1 0.1 0.1 1</specular>
          </material>
        </visual>
      </link>
    </model>
"""


def build_world():
    walls = "".join(wall_sdf(i, *w) for i, w in enumerate(WALLS))
    return f"""<?xml version="1.0"?>
<sdf version="1.6">
  <world name="arena">

    <physics name="1ms" type="ignored">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>

    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"></plugin>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"></plugin>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"></plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"></plugin>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>

    <scene>
      <shadows>false</shadows>
      <ambient>0.7 0.7 0.7 1</ambient>
      <background>0.85 0.88 0.92 1</background>
    </scene>

    <light type="directional" name="sun">
      <cast_shadows>true</cast_shadows>
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.8 0.8 0.8 1</diffuse>
      <specular>0.2 0.2 0.2 1</specular>
      <attenuation>
        <range>1000</range>
        <constant>0.9</constant>
        <linear>0.01</linear>
        <quadratic>0.001</quadratic>
      </attenuation>
      <direction>-0.5 0.1 -0.9</direction>
    </light>

    <model name="ground_plane">
      <static>true</static>
      <link name="link">
        <collision name="collision">
          <geometry><plane><normal>0 0 1</normal><size>50 50</size></plane></geometry>
        </collision>
        <visual name="visual">
          <geometry><plane><normal>0 0 1</normal><size>50 50</size></plane></geometry>
          <material>
            <ambient>0.75 0.75 0.75 1</ambient>
            <diffuse>0.75 0.75 0.75 1</diffuse>
            <specular>0.1 0.1 0.1 1</specular>
          </material>
        </visual>
      </link>
    </model>

{walls}  </world>
</sdf>
"""


def build_map():
    """Растеризация WALLS в карту занятости (P5 PGM)."""
    x_min, y_min = -MAP_MARGIN, -MAP_MARGIN
    x_max, y_max = ARENA_W + MAP_MARGIN, ARENA_H + MAP_MARGIN
    width = int(round((x_max - x_min) / MAP_RES))
    height = int(round((y_max - y_min) / MAP_RES))

    img = np.full((height, width), 254, dtype=np.uint8)  # free
    xs = x_min + (np.arange(width) + 0.5) * MAP_RES
    ys = y_min + (height - np.arange(height) - 0.5) * MAP_RES
    gx, gy = np.meshgrid(xs, ys)

    for cx, cy, sx, sy in WALLS:
        inside = (np.abs(gx - cx) <= sx / 2.0) & (np.abs(gy - cy) <= sy / 2.0)
        img[inside] = 0

    header = f"P5\n{width} {height}\n255\n".encode("ascii")
    return header + img.tobytes(), width, height, (x_min, y_min)


def build_map_yaml():
    return f"""image: arena.pgm
resolution: {MAP_RES}
origin: [{-MAP_MARGIN}, {-MAP_MARGIN}, 0.0]
negate: 0
occupied_thresh: 0.65
free_thresh: 0.196
"""


def build_obstacle_sdf():
    """SDF препятствия.

    Смещение по z задано в позах collision/visual, а не в позе модели:
    сервис /world/<world>/create перезаписывает позу модели своей, поэтому
    модельный <pose> теряется и коробка оказывается вкопана в землю —
    лидар с плоскостью сканирования на высоте 0.385 м её не видит.
    """
    sx, sy, sz = OBSTACLE_SIZE
    z = sz / 2.0
    return f"""<?xml version="1.0"?>
<sdf version="1.6">
  <model name="obstacle">
    <static>true</static>
    <link name="link">
      <collision name="collision">
        <pose>0 0 {z:.3f} 0 0 0</pose>
        <geometry><box><size>{sx} {sy} {sz}</size></box></geometry>
      </collision>
      <visual name="visual">
        <pose>0 0 {z:.3f} 0 0 0</pose>
        <geometry><box><size>{sx} {sy} {sz}</size></box></geometry>
        <material>
          <ambient>0.80 0.25 0.12 1</ambient>
          <diffuse>0.80 0.25 0.12 1</diffuse>
        </material>
      </visual>
    </link>
  </model>
</sdf>
"""


def main():
    world_path = os.path.join(PKG, "worlds", "arena.world")
    with open(world_path, "w", encoding="utf-8") as f:
        f.write(build_world())

    map_bytes, width, height, origin = build_map()
    with open(os.path.join(PKG, "maps", "arena.pgm"), "wb") as f:
        f.write(map_bytes)
    with open(os.path.join(PKG, "maps", "arena.yaml"), "w", encoding="utf-8") as f:
        f.write(build_map_yaml())

    with open(os.path.join(PKG, "models", "obstacle.sdf"), "w", encoding="utf-8") as f:
        f.write(build_obstacle_sdf())

    print(f"world : {world_path}")
    print(f"map   : {width}x{height} px, origin={origin}, res={MAP_RES}")
    print(f"start : {START}")
    print(f"goal  : {GOAL}")
    print(f"bands : {OBSTACLE_BANDS}")


if __name__ == "__main__":
    main()
