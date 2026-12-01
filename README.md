
# HW5.M2.2026.2 — влияние скорости робота на время навигации

Домашняя работа № 5 по дисциплине «Планирование, проведение и анализ
экспериментов». Тема 2: влияние скорости робота на время навигации в
средах с неизвестными препятствиями.

Эксперимент поставлен на роботе SCOUT в ROS 2 Jazzy / Gazebo Harmonic с
навигационным стеком Nav2: полный факторный план 5 × 5, десять
повторностей, 250 опытов.

## Материалы

| Путь | Что внутри |
|---|---|
| [design.md](design.md) | планирование: цель, факторы, отклик, число опытов |
| [programming.md](programming.md) | программная реализация стенда |
| [analysis.md](analysis.md) | корреляционный и регрессионный анализ |
| `experiment_package/` | пакет ROS 2 с постановкой опытов |
| `results/` | протокол 250 опытов и сводные таблицы |
| `docs/` | скрипты сборки отчётов, рисунки, видеозапись |
| `deliverables/` | готовые DOCX, PPTX и IPYNB |

## План и результаты

Факторы: `max_vel_x` 0,30…1,00 м/с с шагом 0,175 и `max_vel_theta`
0,50…2,00 рад/с с шагом 0,375. Отклик — время движения до цели T, с.

- Принято 246 опытов из 250 (три `ABORTED`, один `TIMEOUT`).
- Модель: T = 16,66 − 7,99·x₁ − 0,41·x₂ + 10,24·x₁² − 0,89·x₁·x₂ + 1,25·x₂²,
  R² = 0,757, s_ост = 4,12 с, F = 1,02 < 1,63 — модель адекватна.
- Оптимум внутри области: X₁ = 0,79 м/с, X₂ = 1,48 рад/с, T* = 14,98 с.
- Лучшая точка сетки (0,825 м/с; 0,875 рад/с) — 14,99 с.

## Воспроизведение

Пакеты робота SCOUT (`scout_description`, `scout_gazebo`, `scout_control`,
`scout_navigation`) собирались отдельно в курсе Navigation2 и в этот
репозиторий не входят — их нужно добавить в `AMENT_PREFIX_PATH`.

```bash
source /opt/ros/jazzy/setup.bash
source <путь к nav_ws>/install/setup.bash
colcon build --packages-select experiment_package
source install/setup.bash

ros2 launch experiment_package experiment.launch.py
ros2 run experiment_package run_experiment --reps 10 \
    --out results/experiment.csv
```

Один опыт вне плана (для видеозаписи):

```bash
ros2 run experiment_package run_experiment --only-combo 12 --reps 1 \
    --out /tmp/demo.csv
```

Сборка отчётов: `docs/build_docx.py`, `docs/build_pptx.py`,
`docs/build_ipynb.py`; нужны `python-docx`, `python-pptx`, `nbformat`.
Проверка геометрии слайдов — `docs/check_pptx.py`.

## Видеозапись

`docs/video/experiment_30s.mp4` — один опыт на центральной комбинации
(X₁ = 0,65 м/с, X₂ = 1,25 рад/с): робот стартует из левого нижнего угла
арены, обнаруживает два неизвестных препятствия лидаром и доходит до цели.
Слева — Gazebo, справа — RViz с картой затрат и планируемой траекторией.
Съёмка ведётся с полного экрана 1920 × 1080, 25 кадров/с; в кадр попадает
команда запуска опыта, то есть ролик подтверждает, что результат получен
на стенде, а не смонтирован.

Стенд для записи поднимается скриптом `docs/gui_demo.sh`, автоматическая
съёмка — `docs/record_video.py run 30` (окна Gazebo и RViz расставляются
через EWMH-запросы `_NET_MOVERESIZE_WINDOW`).