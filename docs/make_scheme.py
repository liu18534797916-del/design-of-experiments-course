#!/usr/bin/env python3
"""Схема полигона для отчёта и презентации (вид сверху).

Геометрия берётся из worlds/arena.world: прямоугольник 11.0 x 7.5 м,
толщина стен 0.2 м, внутренняя стена 0.2 x 3.0 м в точке (5.0; 1.5),
старт (1.0; 1.2), цель (9.6; 5.6), две полосы расстановки препятствий.
"""
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

matplotlib.rcParams.update({'font.family': 'DejaVu Serif', 'font.size': 11})
OUT = Path('/home/shuai/桌面/hw5_ws/docs/figures')
OUT.mkdir(parents=True, exist_ok=True)

W, H, T = 11.0, 7.5, 0.2          # размеры и толщина стен, м
START = (1.0, 1.2)
GOAL = (9.6, 5.6)
BANDS = [(2.2, 3.9, 0.70, 2.60), (6.1, 8.6, 3.70, 4.70)]
OBST = [(3.415, 1.896), (6.946, 4.064)]   # пример расстановки (блок 1)

fig, ax = plt.subplots(figsize=(9.6, 6.6))

# --- стены ------------------------------------------------------------------
walls = [
    Rectangle((0, 0), W, T, fc='#4a4a4a', ec='none'),                    # низ
    Rectangle((0, H - T), W, T, fc='#4a4a4a', ec='none'),                # верх
    Rectangle((0, 0), T, H, fc='#4a4a4a', ec='none'),                    # лево
    Rectangle((W - T, 0), T, H, fc='#4a4a4a', ec='none'),                # право
    Rectangle((5.0 - T / 2, 1.5 - 1.5), T, 3.0, fc='#4a4a4a', ec='none'),  # внутри
]
for w in walls:
    ax.add_patch(w)

# --- полосы расстановки препятствий -----------------------------------------
for i, (x0, x1, y0, y1) in enumerate(BANDS, start=1):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc='#f2c14e', alpha=0.30,
                           ec='#c8952b', ls='--', lw=1.2,
                           label='Полоса препятствий' if i == 1 else None))
    ax.text((x0 + x1) / 2, y0 - 0.22, f'полоса {i}', ha='center', va='top',
            fontsize=9, color='#8a6512')

# --- примеры препятствий ----------------------------------------------------
for i, (ox, oy) in enumerate(OBST, start=1):
    ax.add_patch(Rectangle((ox - 0.225, oy - 0.225), 0.45, 0.45,
                           fc='#c0392b', ec='#7b241c', lw=1.0,
                           label='Неизвестное препятствие' if i == 1 else None))
    ax.plot([ox], [oy], marker='+', ms=8, color='w', mew=1.4)

# --- старт и цель -----------------------------------------------------------
ax.plot(*START, marker='o', ms=13, mfc='#2e86de', mec='#154360', mew=1.6, zorder=5,
        label='Старт')
ax.text(START[0], START[1] + 0.42, 'СТАРТ', ha='center', fontsize=9,
        color='#154360', fontweight='bold')
ax.plot(*GOAL, marker='*', ms=20, mfc='#27ae60', mec='#145a32', mew=1.2, zorder=5,
        label='Цель')
ax.text(GOAL[0] - 0.62, GOAL[1] + 0.42, 'ЦЕЛЬ', ha='center', fontsize=9,
        color='#145a32', fontweight='bold')

# --- маршрут (пунктир, иллюстративный) --------------------------------------
ax.add_patch(FancyArrowPatch(START, GOAL, connectionstyle='arc3,rad=0.25',
                             arrowstyle='->', mutation_scale=16,
                             color='#2e86de', lw=1.3, ls=(0, (5, 4)), alpha=0.85))

# --- размеры ----------------------------------------------------------------
ax.annotate('', xy=(0, H + 0.30), xytext=(W, H + 0.30),
            arrowprops=dict(arrowstyle='<->', color='#555'))
ax.text(W / 2, H + 0.42, '11,0 м', ha='center', fontsize=9, color='#555')
ax.annotate('', xy=(W + 0.30, 0), xytext=(W + 0.30, H),
            arrowprops=dict(arrowstyle='<->', color='#555'))
ax.text(W + 0.44, H / 2, '7,5 м', va='center', rotation=90, fontsize=9, color='#555')

ax.set_xlim(-0.5, W + 0.8)
ax.set_ylim(-0.6, H + 0.7)
ax.set_aspect('equal')
ax.set_xlabel('x, м')
ax.set_ylabel('y, м')
ax.set_title('Схема полигона: стены 0,2 × 1,0 м, препятствия 0,45 × 0,45 × 0,60 м',
             fontsize=11)
ax.legend(loc='lower right', fontsize=8.5, framealpha=0.95)
ax.grid(alpha=0.25, ls=':')

fig.tight_layout()
fig.savefig(OUT / 'fig0_arena.png', bbox_inches='tight')
print('сохранено:', OUT / 'fig0_arena.png')
