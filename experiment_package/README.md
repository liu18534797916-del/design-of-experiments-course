# HW5.M2.2026.2 — Влияние предельной скорости робота на время навигации

Домашнее задание №5 по дисциплине «Планирование, проведение и анализ
экспериментов». Тема 2: влияние предельной линейной скорости `max_vel_x`
и предельной угловой скорости `max_vel_theta` планировщика DWB на время
прохождения маршрута в полигоне с неизвестными препятствиями.

Пакет `experiment_package` содержит план эксперимента, автоматизированный
цикл проведения опытов в Gazebo Harmonic и запись результатов в CSV.

## Факторы и отклик

| Роль | Величина | Уровни |
|---|---|---|
| X1 | `max_vel_x`, м/с | 0,30 · 0,475 · 0,65 · 0,825 · 1,00 |
| X2 | `max_vel_theta`, рад/с | 0,50 · 0,875 · 1,25 · 1,625 · 2,00 |
| Y | время навигации T, с | модельное время Gazebo |

План — полный факторный 5 × 5 с 10 повторностями: **250 опытов**.
Кодированные уровни −1, −0,5, 0, +0,5, +1.

## Зависимости

* ROS 2 Jazzy, Gazebo Harmonic 8 (`ros_gz_sim`, `ros_gz_bridge`);
* `nav2_bringup`, `nav2_smac_planner`, `nav2_dwb_controller`;
* пакеты робота SCOUT из предыдущих работ: `scout_description`,
  `scout_gazebo`, `scout_control` (лежат в отдельном рабочем пространстве);
* `numpy`.

Пакеты робота не входят в этот репозиторий: они сдавались отдельно по
курсу Navigation2 (работы HW2/HW3). Перед сборкой их нужно собрать и
добавить в `AMENT_PREFIX_PATH`. Без них `experiment.launch.py` не найдёт
описание робота и модель мира.

## Сборка

```bash
mkdir -p ~/hw5_ws/src && cd ~/hw5_ws/src
git clone -b hw5_liu_shuaishuai git@github.com:alneremin/design-of-experiments-course.git
cp -r design-of-experiments-course/experiment_package .
cd ~/hw5_ws
colcon build --packages-select experiment_package
source install/setup.bash
```

## Запуск

Стенд (Gazebo, робот, Nav2, локализатор по истинной позе) и цикл опытов
запускаются разными процессами: стенд должен подняться до первого опыта.

```bash
# терминал 1 — стенд
source /opt/ros/jazzy/setup.bash
source <путь>/install/setup.bash        # рабочее пространство со scout_*
source ~/hw5_ws/install/setup.bash
ros2 launch experiment_package experiment.launch.py

# терминал 2 — план опытов
source ~/hw5_ws/install/setup.bash
ros2 run experiment_package run_experiment --reps 10 \
    --out ~/hw5_results/experiment.csv
```

Повторный запуск `run_experiment` продолжает план с места остановки:
уже записанные пары (комбинация, повторность) пропускаются, поэтому
прерванную серию можно дозапустить, не теряя данные.

Один опыт вне плана (например, для видеозаписи) запускается так:

```bash
ros2 run experiment_package run_experiment --only-combo 12 --reps 1 \
    --out /tmp/demo.csv
```

`--only-combo` принимает номер комбинации 0…24 в порядке
`design.trials()`; 12 — это центральная комбинация X₁ = 0,65 м/с,
X₂ = 1,25 рад/с.

## Структура пакета

```
experiment_package/
├── experiment_package/
│   ├── design.py              план: уровни факторов, кодирование, расстановка
│   ├── gazebo_control.py      обёртка над сервисами Gazebo (spawn/delete/set_pose)
│   ├── navigation_control.py  параметры DWB, локализация, очистка карт, цель
│   ├── gt_localizer.py        map→odom по истинной позе Gazebo
│   ├── experiment.py          цикл плана, запись CSV, повторы при сбое
│   ├── utils.py               чтение и дозапись CSV
│   └── main.py                точка входа run_experiment
├── launch/experiment.launch.py
├── config/nav2_params.yaml    Nav2: SMAC 2D + DWB, 7 критиков
├── worlds/arena.world         полигон 11,0 × 7,5 м
├── maps/arena.pgm|yaml        статическая карта полигона
├── models/obstacle.sdf        неизвестное препятствие 0,45 × 0,45 × 0,60 м
├── tools/generate_arena.py    генерация карты и модели мира
└── tools/check_bands.py       проверка полос расстановки препятствий
```

## Формат результата

`experiment.csv` — по строке на опыт, 19 полей:

```
combo_id, level_x, level_theta, max_vel_x, max_vel_theta, x1_coded, x2_coded,
repetition, obs1_x, obs1_y, obs2_x, obs2_y, status, time_sim, time_wall,
speed_ok, attempts, obs_seen, stamp
```

`status` — итог `NavigateToPose` (`SUCCEEDED`, `ABORTED`, `TIMEOUT`,
`NO_LOC`); `time_sim` — модельное время Gazebo от отправки цели до
достижения; `attempts` — число попыток (опыт повторяется при сбое, не
более трёх раз); `obs_seen` — попало ли препятствие в карту затрат.

## Воспроизводимость

Расстановка препятствий детерминирована: зерно генератора равно
`10 000 + номер повторности`, поэтому все 25 комбинаций внутри одной
повторности видят одинаковую обстановку, а любой опыт можно повторить
в тех же условиях. Локализация — по истинной позе Gazebo (`gt_localizer`),
что исключает разброс, связанный с AMCL.
