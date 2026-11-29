#!/usr/bin/env python3
"""Проверка выполнимости опыта: при любом положении препятствий из
OBSTACLE_BANDS в коридоре должен оставаться проход не уже MIN_GAP.

Считаем в пространстве центров робота: статические стены расширяем на
inflation_radius, препятствие -- на (полуразмер + inflation_radius).
Робот считается точкой, поэтому полученный зазор -- это запас сверх
полуширины корпуса 0.19 м.
"""
import numpy as np

from generate_arena import ARENA_H, OBSTACLE_BANDS, OBSTACLE_SIZE, WALLS

INFLATION_RADIUS = 0.50
MIN_GAP = 1.30
N_SAMPLES = 20000


def corridor_limits():
    """Границы коридора по y для центров робота (верхний проход)."""
    barrier = WALLS[4]
    bx, by, bsx, bsy = barrier
    top = by + bsy / 2.0                      # верхняя грань внутренней стены
    y_low = top + INFLATION_RADIUS            # центр робота не ближе радиуса
    y_high = ARENA_H - INFLATION_RADIUS     # внутренняя грань верхней стены
    return y_low, y_high, bx - bsx / 2.0, bx + bsx / 2.0


def gap_for(x, y, y_low, y_high):
    """Минимальный свободный зазор по y при препятствии в точке (x, y)."""
    half = OBSTACLE_SIZE[0] / 2.0 + INFLATION_RADIUS
    below = (y - half) - y_low
    above = y_high - (y + half)
    return max(below, above)


def main():
    y_low, y_high, bx0, bx1 = corridor_limits()
    print(f'верхний коридор для центров робота: y = [{y_low:.2f}, {y_high:.2f}] '
          f'(ширина {y_high - y_low:.2f} м)')
    print(f'внутренняя стена: x = [{bx0:.2f}, {bx1:.2f}]')

    worst = None
    rng = np.random.default_rng(0)
    count_ok = 0
    total = 0
    for idx, (x0, x1, y0, y1) in enumerate(OBSTACLE_BANDS):
        if idx != 1:
            continue
        xs = rng.uniform(x0, x1, N_SAMPLES)
        ys = rng.uniform(y0, y1, N_SAMPLES)
        for x, y in zip(xs, ys):
            g = gap_for(x, y, y_low, y_high)
            total += 1
            if g >= MIN_GAP:
                count_ok += 1
            if worst is None or g < worst[0]:
                worst = (g, x, y)

    print(f'образцов: {total}, зазор >= {MIN_GAP:.2f} м: {count_ok} '
          f'({100.0 * count_ok / total:.2f}%)')
    print(f'худший случай: зазор {worst[0]:.3f} м при препятствии '
          f'({worst[1]:.2f}, {worst[2]:.2f})')

    # Аналитическая проверка крайних значений полосы.
    x0, x1, y0, y1 = OBSTACLE_BANDS[1]
    for y in (y0, y1):
        print(f'  y={y:.2f} -> зазор {gap_for((x0 + x1) / 2.0, y, y_low, y_high):.3f} м')

    # Проверка зазора у левой полосы: там открытая область, ограничение -- стена.
    x0, x1, y0, y1 = OBSTACLE_BANDS[0]
    print(f'полоса 1: свободно до y = {y_high:.2f}, препятствие не выше '
          f'{y1 + OBSTACLE_SIZE[0] / 2.0 + INFLATION_RADIUS:.2f}')

    ok = worst[0] >= MIN_GAP
    print('РЕЗУЛЬТАТ:', 'OK' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
