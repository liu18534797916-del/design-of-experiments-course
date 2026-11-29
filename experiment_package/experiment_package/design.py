"""План эксперимента HW5 (тема 2): полный факторный план 5x5.

Факторы (управляемые параметры планировщика DWB):
    X1 = max_vel_x      -- максимальная линейная скорость, м/с
    X2 = max_vel_theta  -- максимальная угловая скорость, рад/с

Отклик:
    Y  = время навигации от принятия цели до её достижения, с (модельное время Gazebo)

Параметры min_vel_x / min_vel_y / max_vel_y фиксированы: у SCOUT
дифференциальный привод, боковая скорость физически равна нулю.
Боковая скорость max_vel_y = 0. Движение назад запрещено (min_vel_x = 0):
если разрешить отрицательную скорость, DWB после срыва на повороте
выбирает движение назад и проходит весь коридор со скоростью
|min_vel_x| = 0.3 м/с, из-за чего отклик перестаёт зависеть от X1.

План: 5 уровней x 5 уровней x 10 повторов = 250 опытов.
Кодированные уровни: -1, -0.5, 0, +0.5, +1 (равномерный шаг).

Схема рандомизации -- рандомизированный блочный план (РБП):
повтор = блок, расстановка препятствий зависит только от номера повтора
и одинакова для всех 25 комбинаций. Это убирает из сравнения комбинаций
огромную дисперсию, связанную с геометрией лабиринта: пробный прогон
показал, что разные раскладки дают от 17 до 44 с при одной и той же
скорости, а один и тот же повтор воспроизводится с точностью 3-7 %.
"""
import numpy as np

# --- Факторы ---------------------------------------------------------------
FACTOR_NAMES = ['max_vel_x', 'max_vel_theta']

LEVELS = {
    'max_vel_x': [0.30, 0.475, 0.65, 0.825, 1.00],      # м/с
    'max_vel_theta': [0.50, 0.875, 1.25, 1.625, 2.00],  # рад/с
}

CODED = [-1.0, -0.5, 0.0, 0.5, 1.0]

REPETITIONS = 10

# --- Геометрия опыта (см. tools/generate_arena.py) --------------------------
START = (1.0, 1.2, 0.0)
GOAL = (9.6, 5.6)

# Полосы для неизвестных препятствий: (x_min, x_max, y_min, y_max).
# Полоса 2 прижата к внутренней стене: над препятствием всегда остаётся
# не менее 1.3 м свободного коридора -- опыт не должен становиться
# неразрешимым. Границы дублируют tools/generate_arena.py.
OBSTACLE_BANDS = [
    (2.2, 3.9, 0.70, 2.60),
    (6.1, 8.6, 3.70, 4.70),
]

OBSTACLE_PREFIX = 'hw5_obstacle'


def combinations():
    """Полный факторный план 5x5 (без повторов)."""
    combos = []
    combo_id = 0
    for i, vx in enumerate(LEVELS['max_vel_x']):
        for j, wz in enumerate(LEVELS['max_vel_theta']):
            combos.append({
                'combo_id': combo_id,
                'level_x': i,
                'level_theta': j,
                'max_vel_x': vx,
                'max_vel_theta': wz,
                'x1_coded': CODED[i],
                'x2_coded': CODED[j],
            })
            combo_id += 1
    return combos


def obstacle_layout(combo_id, repetition, n_obstacles=None):
    """Детерминированная расстановка неизвестных препятствий.

    Возвращает список словарей {'name', 'x', 'y'}. Seed зависит ТОЛЬКО от
    номера повтора: все комбинации внутри блока видят одинаковую обстановку,
    поэтому эффект раскладки не маскирует эффект факторов.
    """
    bands = OBSTACLE_BANDS if n_obstacles is None else OBSTACLE_BANDS[:n_obstacles]
    rng = np.random.default_rng(10_000 + repetition)
    layout = []
    for idx, (x0, x1, y0, y1) in enumerate(bands):
        x = float(rng.uniform(x0, x1))
        y = float(rng.uniform(y0, y1))
        layout.append({'name': f'{OBSTACLE_PREFIX}_{idx}', 'x': round(x, 3),
                       'y': round(y, 3)})
    return layout


def trials():
    """Итератор всех опытов плана: (combo, repetition, layout)."""
    for combo in combinations():
        for rep in range(1, REPETITIONS + 1):
            yield combo, rep, obstacle_layout(combo['combo_id'], rep)
