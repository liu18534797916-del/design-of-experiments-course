#!/usr/bin/env python3
"""Сборка ноутбука HW5.M2.2026.2.ipynb — план и анализ эксперимента.

Ноутбук состоит из двух логических частей:
    1) план: матрица 5x5, полный список 250 опытов (сохраняется в CSV);
    2) анализ: описательная статистика, критерий Кохрена, регрессия,
       t-критерий, критерий Фишера, корреляционный анализ, графики.

Окружение: системный python3 (numpy, scipy, matplotlib, nbformat).
pandas и statsmodels не используются — их в окружении нет; все таблицы
печатаются как HTML, регрессия решается через numpy.linalg.lstsq.
"""
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path('/home/shuai/桌面/hw5_ws')
OUT = ROOT / 'HW5.M2.2026.2.ipynb'

cells = []
md = lambda s: cells.append(new_markdown_cell(s))          # noqa: E731
code = lambda s: cells.append(new_code_cell(s.strip('\n')))  # noqa: E731


# ===========================================================================
md(r"""# HW5.M2.2026.2 — Влияние скорости робота на время навигации

**Дисциплина:** проектирование и проведение эксперимента (DoE)
**Тема № 2:** *Влияние скорости робота на время навигации в средах с неизвестными препятствиями*
**Шифр работы:** HW5.M2.2026.2
**Исполнитель:** Лю Шуайшуай, группа М2, 2026

Ноутбук содержит две части:

| Часть | Содержание |
|---|---|
| I. План | полный факторный план 5×5, кодирование факторов, 250 опытов |
| II. Анализ | описательная статистика, критерий Кохрена, регрессия, t-критерий, критерий Фишера, корреляция |

Данные получены в симуляторе Gazebo Harmonic 8 с роботом SCOUT и стеком
навигации Nav2 (SmacPlanner2D + DWB). Отклик — время навигации в модельном
времени, с.
""")

# ===========================================================================
md(r"""## 1. Импорт и настройки

`pandas` и `statsmodels` в окружении отсутствуют, поэтому таблицы выводятся
как HTML, а метод наименьших квадратов реализован напрямую через
`numpy.linalg.lstsq`. Это же позволяет явно показать все шаги обработки.
""")

code(r"""
import csv
import math
import os
from pathlib import Path

import numpy as np
from scipy import stats

import matplotlib
import matplotlib.pyplot as plt

from IPython.display import HTML, Markdown, display

# Корень рабочего пространства: ноутбук лежит рядом с папками src/ и results/
ROOT = Path.cwd()
while not (ROOT / 'src' / 'experiment_package').exists() and ROOT != ROOT.parent:
    ROOT = ROOT.parent

RES = ROOT / 'results'
FIG = ROOT / 'docs' / 'figures'
FIG.mkdir(parents=True, exist_ok=True)

# Путь к данным можно переопределить переменной окружения (для отладки).
DATA = Path(os.environ.get('HW5_DATA', RES / 'experiment.csv'))

plt.rcParams.update({
    'font.family': 'DejaVu Serif',
    'font.size': 10,
    'figure.dpi': 110,
    'savefig.dpi': 200,
    'axes.grid': True,
    'grid.alpha': 0.3,
})
np.set_printoptions(precision=4, suppress=True)

print('корень проекта :', ROOT)
print('файл данных    :', DATA, '(существует)' if DATA.exists() else '(НЕТ ФАЙЛА)')
""")

code(r"""
def show_table(headers, rows, caption=None):
    # Показать таблицу как HTML: pandas в окружении нет.
    cap = (f'<div style="font-style:italic;margin:10px 0 4px">{caption}</div>'
           if caption else '')
    head = ''.join(f'<th style="padding:4px 9px;background:#e8eef6">{h}</th>'
                   for h in headers)
    body = ''
    for r in rows:
        body += '<tr>' + ''.join(f'<td style="padding:3px 9px">{c}</td>'
                                 for c in r) + '</tr>'
    display(HTML(f'{cap}<table border="1" cellspacing="0" '
                 f'style="border-collapse:collapse;font-size:12px">'
                 f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'))


def write_csv(path, headers, rows):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)
    print('сохранено:', path)


def read_csv(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))
""")

# ===========================================================================
md(r"""## 2. План эксперимента

### 2.1. Факторы, уровни и кодирование

Управляемые факторы — два параметра локального планировщика DWB:

* \(X_1\) — `max_vel_x`, предельная линейная скорость, м/с;
* \(X_2\) — `max_vel_theta`, предельная угловая скорость, рад/с.

Кодирование линейное, с равномерным шагом:

\[
x_i = \frac{X_i - X_{i0}}{\Delta X_i}, \qquad
X_{10} = 0{,}65\ \text{м/с},\ \Delta X_1 = 0{,}35\ \text{м/с};\qquad
X_{20} = 1{,}25\ \text{рад/с},\ \Delta X_2 = 0{,}75\ \text{рад/с}.
\]

Пять уровней на фактор дают кодированные значения \(-1;\ -0{,}5;\ 0;\ +0{,}5;\ +1\),
что позволяет оценить квадратичные эффекты и найти точку минимума отклика.
""")

code(r"""
LEVELS = {
    'max_vel_x':     [0.30, 0.475, 0.65, 0.825, 1.00],   # м/с
    'max_vel_theta': [0.50, 0.875, 1.25, 1.625, 2.00],   # рад/с
}
CODED = [-1.0, -0.5, 0.0, 0.5, 1.0]
REPS = 10          # повторностей (блоков)
RESPONSE = 'T, с'  # время навигации в модельном времени

combos = []
cid = 0
for i, vx in enumerate(LEVELS['max_vel_x']):
    for j, wt in enumerate(LEVELS['max_vel_theta']):
        combos.append({'k': cid, 'i1': i + 1, 'i2': j + 1,
                       'vx': vx, 'wt': wt, 'x1': CODED[i], 'x2': CODED[j]})
        cid += 1

n_combos = len(combos)
n_total = n_combos * REPS
print(f'план {len(LEVELS["max_vel_x"])}×{len(LEVELS["max_vel_theta"])}, '
      f'повторов {REPS}, всего опытов {n_total}')

show_table(
    ['k', 'i₁', 'i₂', 'X₁ = max_vel_x, м/с', 'X₂ = max_vel_theta, рад/с', 'x₁', 'x₂'],
    [[c['k'], c['i1'], c['i2'], f"{c['vx']:.3f}", f"{c['wt']:.3f}",
      f"{c['x1']:+.1f}", f"{c['x2']:+.1f}"] for c in combos],
    'Таблица 1. Матрица плана 5×5 в натуральных и кодированных переменных')

write_csv(
    RES / 'design_matrix.csv',
    ['combo_id', 'level_x', 'level_theta', 'max_vel_x', 'max_vel_theta',
     'x1_coded', 'x2_coded'],
    [[c['k'], c['i1'] - 1, c['i2'] - 1, c['vx'], c['wt'], c['x1'], c['x2']]
     for c in combos])
""")

md(r"""### 2.2. Полный план и рандомизация

Схема — **рандомизированный блочный план**: номер повторности является блоком.
Расстановка неизвестных препятствий зависит только от номера повторности
(зерно генератора \(10\,000 + r\)), поэтому внутри блока все 25 комбинаций
встречают одинаковую обстановку. Это снимает с сравнения комбинаций
дисперсию, связанную с геометрией лабиринта: в пробном прогоне разные
раскладки давали от 17 до 44 с при одной и той же скорости.

Номер опыта в плане: \(k = 5\,(i_1 - 1) + i_2\), полный план — \(N = 5 \cdot 5 \cdot 10 = 250\).
""")

code(r"""
plan_rows = []
for c in combos:
    for r in range(1, REPS + 1):
        plan_rows.append([len(plan_rows) + 1, c['k'], c['i1'], c['i2'],
                          f"{c['vx']:.3f}", f"{c['wt']:.3f}",
                          f"{c['x1']:+.1f}", f"{c['x2']:+.1f}", r])

print(f'строк в плане: {len(plan_rows)}')
show_table(['№', 'k', 'i₁', 'i₂', 'X₁, м/с', 'X₂, рад/с', 'x₁', 'x₂', 'блок'],
           plan_rows[:10] + [['…'] * 9] + plan_rows[-2:],
           'Таблица 2. Фрагмент плана (полностью — results/plan_full.csv)')

write_csv(RES / 'plan_full.csv',
          ['run', 'combo_id', 'level_x', 'level_theta', 'max_vel_x',
           'max_vel_theta', 'x1_coded', 'x2_coded', 'repetition'],
          plan_rows)
""")

# ===========================================================================
md(r"""## 3. Загрузка и очистка результатов

Отклик — время от принятия цели действием `NavigateToPose` до статуса
`SUCCEEDED`, в **модельном** времени Gazebo (не зависит от загрузки машины
и коэффициента ускорения симуляции).

Опыты со статусом, отличным от `SUCCEEDED` (`ABORTED`, `TIMEOUT`, `NO_LOC`),
в анализ отклика не включаются и учитываются отдельно как показатель
надёжности.
""")

code(r"""
raw = read_csv(DATA)
print('всего строк в файле:', len(raw))

valid = [r for r in raw if r['status'] == 'SUCCEEDED']
reject = [r for r in raw if r['status'] != 'SUCCEEDED']
print('принято (SUCCEEDED):', len(valid))
print('отклонено          :', len(reject))

if reject:
    show_table(['k', 'блок', 'статус', 'время, с'],
               [[r['combo_id'], r['repetition'], r['status'], r['time_sim']]
                for r in reject],
               'Отклонённые опыты')
else:
    print('отклонённых опытов нет — план выполнен полностью')

y = np.array([float(r['time_sim']) for r in valid])
x1 = np.array([float(r['x1_coded']) for r in valid])
x2 = np.array([float(r['x2_coded']) for r in valid])
kk = np.array([int(r['combo_id']) for r in valid])
blk = np.array([int(r['repetition']) for r in valid])
vx = np.array([float(r['max_vel_x']) for r in valid])
wt = np.array([float(r['max_vel_theta']) for r in valid])

if y.size:
    print(f'отклик: min {y.min():.2f} с, max {y.max():.2f} с, '
          f'среднее {y.mean():.2f} с, размах {y.max() - y.min():.2f} с')
""")

code(r"""
GROUPS = []
for c in combos:
    g = y[kk == c['k']]
    n = int(g.size)
    m = float(g.mean()) if n else float('nan')
    s = float(g.std(ddof=1)) if n > 1 else float('nan')
    GROUPS.append({'k': c['k'], 'vx': c['vx'], 'wt': c['wt'],
                   'x1': c['x1'], 'x2': c['x2'], 'n': n, 'mean': m, 'std': s,
                   'cv': (s / m * 100.0) if (n > 1 and m) else float('nan'),
                   'mn': float(g.min()) if n else float('nan'),
                   'mx': float(g.max()) if n else float('nan')})

# Комбинации без единого успешного опыта исключаются из дисперсионного
# анализа: дисперсию по ним оценить нечем.
ACTIVE = [g for g in GROUPS if g['n'] > 0]
MISSING = [g['k'] for g in GROUPS if g['n'] == 0]
K = len(ACTIVE)

# Средние по комбинациям — только по тем, где есть данные. Если брать все
# 25 групп, в массивах останутся nan и Пирсон вернёт nan.
m1 = np.array([g['x1'] for g in ACTIVE])
m2 = np.array([g['x2'] for g in ACTIVE])
my = np.array([g['mean'] for g in ACTIVE])

if MISSING:
    print(f'ВНИМАНИЕ: нет данных по комбинациям {MISSING} — '
          f'они исключены, K = {K}')
else:
    print(f'данные есть по всем {K} комбинациям')

show_table(
    ['k', 'X₁, м/с', 'X₂, рад/с', 'n', 'T̄, с', 's, с', 'CV, %', 'min, с', 'max, с'],
    [[g['k'], f"{g['vx']:.3f}", f"{g['wt']:.3f}", g['n'], f"{g['mean']:.2f}",
      f"{g['std']:.2f}", f"{g['cv']:.2f}", f"{g['mn']:.2f}", f"{g['mx']:.2f}"]
     for g in GROUPS],
    'Таблица 3. Описательная статистика по комбинациям факторов (отклик — время навигации)')

write_csv(
    RES / 'summary_by_combo.csv',
    ['combo_id', 'max_vel_x', 'max_vel_theta', 'x1_coded', 'x2_coded', 'n',
     'mean_s', 'std_s', 'cv_percent', 'min_s', 'max_s'],
    [[g['k'], g['vx'], g['wt'], g['x1'], g['x2'], g['n'], f"{g['mean']:.4f}",
      f"{g['std']:.4f}", f"{g['cv']:.3f}", f"{g['mn']:.4f}", f"{g['mx']:.4f}"]
     for g in GROUPS])
""")

# ===========================================================================
md(r"""## 4. Проверка однородности дисперсий: критерий Кохрена

Перед объединением повторов в одну оценку нужно убедиться, что дисперсии
воспроизводимости однородны. Критерий Кохрена:

\[
G = \frac{s^2_{\max}}{\sum_{k=1}^{K} s^2_k}, \qquad K = 25,\ \nu = n - 1.
\]

Критическое значение \(G_{крит}(\alpha; K; \nu)\) получено моделированием
Монте-Карло (200 000 реализаций). При справедливой нулевой гипотезе
отношения \(s^2_k/\sigma^2\) независимы и распределены как \(\chi^2_\nu/\nu\),
поэтому распределение \(G\) не зависит от неизвестной дисперсии и
воспроизводится численно. Это снимает необходимость интерполировать
таблицы: для \(K = 5, \nu = 9\) моделирование даёт 0,424, для
\(K = 4, \nu = 4\) — 0,629, что совпадает с таблицами до третьего знака.
""")

code(r"""
n_min = int(min(g['n'] for g in ACTIVE))
nu = n_min - 1
print(f'минимальное число повторов: n = {n_min}, ν = {nu}, K = {K}')

# Берём по n_min первым повторам каждой комбинации, чтобы дисперсии были
# оценены по одинаковому числу степеней свободы.
s2_eq = np.array([np.var(y[kk == g['k']][:n_min], ddof=1) for g in ACTIVE])
G = float(s2_eq.max() / s2_eq.sum())


def cochran_critical(K, nu, alpha=0.05, n_mc=200000, seed=7):
    # s²_k / σ² ~ χ²_ν / ν, статистики независимы; ν — число степеней
    # свободы каждой дисперсии (ν = n − 1), а не число наблюдений.
    rng = np.random.default_rng(seed)
    v = rng.chisquare(nu, size=(n_mc, K)) / nu
    gmc = v.max(axis=1) / v.sum(axis=1)
    return float(np.quantile(gmc, 1.0 - alpha))


G_crit = cochran_critical(K, nu)
ok_c = G < G_crit
print(f'G = {G:.4f}    G_крит(α=0.05; K={K}; ν={nu}) = {G_crit:.4f}')
if ok_c:
    print('Вывод: дисперсии однородны — повторы можно объединять.')
else:
    # Диагностика: важно знать, за счёт какой комбинации нарушена
    # однородность — одиночный выброс лечится иначе, чем физический
    # рост разброса с повышением скорости.
    j = int(np.argmax(s2_eq))
    gmax = ACTIVE[j]
    print('Вывод: однородность отвергается (G > G_крит).')
    print(f'  наибольшая дисперсия: k = {gmax["k"]} '
          f'(X1 = {gmax["vx"]:.3f} м/с, X2 = {gmax["wt"]:.3f} рад/с), '
          f's² = {s2_eq.max():.3f} с² (s = {math.sqrt(s2_eq.max()):.2f} с);')
    print(f'  наименьшая дисперсия: s² = {s2_eq.min():.4f} с²')
    if s2_eq.min() > 1e-6:
        print(f'  отношение дисперсий: {s2_eq.max() / s2_eq.min():.1f}×')
    # Направление связи «скорость — разброс» подсказывает, чем объяснять
    # неоднородность: свойством поверхности отклика или случайным
    # отклонением одной серии. Готовую фразу брать нельзя — максимум
    # дисперсии может оказаться на любом уровне.
    vxs = np.array([g['vx'] for g in ACTIVE])
    if gmax['vx'] >= vxs.max() - 1e-9:
        print('  Наибольший разброс — на максимальной скорости: на большой')
        print('  скорости время сильнее зависит от того, с какой стороны')
        print('  робот объезжает препятствие.')
    elif gmax['vx'] <= vxs.min() + 1e-9:
        print('  Наибольший разброс — на минимальной скорости: у препятствия')
        print('  робот проводит больше времени, и его реакция на положение')
        print('  препятствия успевает сильнее сказаться на итоговом времени.')
    else:
        print('  Максимум дисперсии не привязан к крайнему уровню скорости,')
        print('  поэтому похож на случайное отклонение одной серии.')
    print('  Наблюдения не отбрасываются: различие дисперсий учитывается')
    print('  двумя способами — s²_воспр для критерия Фишера считается как')
    print('  объединённая (pooled) оценка по всем комбинациям, а в п. 6')
    print('  наряду с квадратичной проверяется модель для ln T,')
    print('  стабилизирующая дисперсию.')

show_table(['K', 'ν', 'G', 'G_крит (α = 0,05)', 's²_max, с²', 'Σs², с²', 'решение'],
           [[K, nu, f'{G:.4f}', f'{G_crit:.4f}', f'{s2_eq.max():.4f}',
             f'{s2_eq.sum():.4f}',
             'однородны' if ok_c else 'неоднородны']],
           'Таблица 4. Критерий Кохрена')
""")

# ===========================================================================
md(r"""## 5. Регрессионная модель (МНК)

Строится квадратичная модель в кодированных переменных:

\[
T = b_0 + b_1 x_1 + b_2 x_2 + b_{11} x_1^2 + b_{12} x_1 x_2 + b_{22} x_2^2
\]

Матрица плана \(X\) имеет размерность \(N \times 6\). Оценки
\(b = (X^\top X)^{-1} X^\top T\), ковариация
\(\operatorname{cov}(b) = s^2 (X^\top X)^{-1}\), где
\(s^2 = SS_{ост} / (N - p)\).
""")

code(r"""
def x_row(a, b):
    return [1.0, a, b, a * a, a * b, b * b]


X = np.array([x_row(a, b) for a, b in zip(x1, x2)])
NAMES = ['b₀ (свободный)', 'b₁ (x₁)', 'b₂ (x₂)',
         'b₁₁ (x₁²)', 'b₁₂ (x₁·x₂)', 'b₂₂ (x₂²)']
N, p = X.shape

b, *_ = np.linalg.lstsq(X, y, rcond=None)
rank = int(np.linalg.matrix_rank(X))
if rank < p:
    print(f'ВНИМАНИЕ: ранг матрицы плана {rank} < {p} — модель '
          f'неидентифицируема (мало разных комбинаций), оценки ниже '
          f'носят формальный характер. Запустите ноутбук на полном плане.')
yhat = X @ b
resid = y - yhat
ss_res = float(resid @ resid)
f_res = N - p
s2_res = ss_res / f_res
cov = s2_res * np.linalg.pinv(X.T @ X)
se = np.sqrt(np.diag(cov))
tstat = b / se
pval = 2.0 * stats.t.sf(np.abs(tstat), f_res)
tcrit = float(stats.t.ppf(0.975, f_res))

ss_tot = float(((y - y.mean()) ** 2).sum())
R2 = 1.0 - ss_res / ss_tot
R2_adj = 1.0 - (1.0 - R2) * (N - 1) / f_res

print(f'N = {N}, p = {p}, R² = {R2:.4f}, R²_adj = {R2_adj:.4f}, '
      f's = {math.sqrt(s2_res):.3f} с')

show_table(
    ['коэффициент', 'оценка b', 's.e.', 't', 'p', '95 % ДИ'],
    [[NAMES[i], f'{b[i]:+.4f}', f'{se[i]:.4f}', f'{tstat[i]:+.2f}',
      f'{pval[i]:.3g}', f'[{b[i] - tcrit * se[i]:+.3f}; {b[i] + tcrit * se[i]:+.3f}]']
     for i in range(p)],
    f'Таблица 5. Коэффициенты регрессии; t-критерий Стьюдента, f = {f_res}')

write_csv(RES / 'regression_coefficients.csv',
          ['term', 'b', 'se', 't', 'p_value', 'ci_low', 'ci_high'],
          [[NAMES[i], f'{b[i]:.6f}', f'{se[i]:.6f}', f'{tstat[i]:.4f}',
            f'{pval[i]:.6g}', f'{b[i] - tcrit * se[i]:.6f}',
            f'{b[i] + tcrit * se[i]:.6f}'] for i in range(p)])
""")

md(r"""### 5.1. Стационарная точка поверхности отклика

Квадратичная форма \(T(x) = b_0 + c^\top x + x^\top B x\), где
\(c = (b_1, b_2)^\top\), \(B = \begin{pmatrix} b_{11} & b_{12}/2 \\ b_{12}/2 & b_{22} \end{pmatrix}\).
Стационарная точка \(x^* = -\tfrac12 B^{-1} c\). Если матрица \(B\)
положительно определена, точка является минимумом.
""")

code(r"""
B = np.array([[b[3], b[4] / 2.0], [b[4] / 2.0, b[5]]])
cc = np.array([b[1], b[2]])
eig = np.linalg.eigvalsh(B)

try:
    xs = -0.5 * np.linalg.solve(B, cc)
    Tx = float(b[0] + cc @ xs + xs @ B @ xs)
    vx_star = LEVELS['max_vel_x'][2] + xs[0] * 0.35
    wt_star = LEVELS['max_vel_theta'][2] + xs[1] * 0.75
    inside = abs(xs[0]) <= 1.0 and abs(xs[1]) <= 1.0
    # Положение важно по каждому фактору отдельно: выход по x₂ означает
    # лишь слабую зависимость от ω, выход по x₁ — отсутствие минимума
    # внутри изученного диапазона скоростей.
    out_sides = ([] if abs(xs[0]) <= 1.0 else ['x₁']) + \
                ([] if abs(xs[1]) <= 1.0 else ['x₂'])
    kind = 'минимум' if eig.min() > 0 else ('максимум' if eig.max() < 0 else 'седловая точка')
    print(f'собственные числа B: {eig[0]:+.4f}, {eig[1]:+.4f} → {kind}')
    print(f'x* = ({xs[0]:+.3f}; {xs[1]:+.3f})  →  '
          f'X1* = {vx_star:.3f} м/с, X2* = {wt_star:.3f} рад/с')
    print(f'T(x*) = {Tx:.2f} с')
    print('положение: ' + ('внутри области эксперимента' if not out_sides
                           else 'вне области по ' + ' и '.join(out_sides)))
except np.linalg.LinAlgError:
    out_sides = []
    print('матрица B вырождена: стационарной точки нет, поверхность линейна по части факторов')
""")

# ===========================================================================
md(r"""## 6. Проверка адекватности: критерий Фишера

\[
s^2_{воспр} = \frac{SS_{воспр}}{N - K}, \qquad
SS_{воспр} = \sum_{k=1}^{K}\sum_{i=1}^{n}(T_{ki} - \bar T_k)^2,
\]

\[
SS_{ад} = SS_{ост} - SS_{воспр}, \quad f_{ад} = (N - p) - (N - K) = K - p,
\qquad
F = \frac{SS_{ад}/f_{ад}}{s^2_{воспр}}.
\]

Если \(F < F_{крит}\), модель признаётся адекватной: остаточная дисперсия
объясняется только ошибкой воспроизводимости.
""")

code(r"""
ss_pe = 0.0
for g in ACTIVE:
    gy = y[kk == g['k']]
    if gy.size > 1:
        ss_pe += float(((gy - gy.mean()) ** 2).sum())
f_pe = N - K
s2_pe = ss_pe / f_pe

ss_lof = max(ss_res - ss_pe, 0.0)
f_lof = f_res - f_pe
F_lof = (ss_lof / f_lof) / s2_pe if f_lof > 0 else float('nan')
p_lof = float(stats.f.sf(F_lof, f_lof, f_pe)) if f_lof > 0 else float('nan')
F_crit = float(stats.f.ppf(0.95, f_lof, f_pe)) if f_lof > 0 else float('nan')
ok_f = F_lof < F_crit if f_lof > 0 else False

show_table(['источник', 'SS', 'f', 's²', 'F', 'F_крит', 'p'],
           [['регрессия (модель)', f'{ss_tot - ss_res:.1f}', p - 1,
             f'{(ss_tot - ss_res) / (p - 1):.4f}', '—', '—', '—'],
            ['адекватность (невязка)', f'{ss_lof:.1f}', f_lof,
             f'{ss_lof / f_lof:.4f}' if f_lof > 0 else '—',
             f'{F_lof:.3f}', f'{F_crit:.3f}', f'{p_lof:.3g}'],
            ['воспроизводимость', f'{ss_pe:.1f}', f_pe, f'{s2_pe:.4f}', '—', '—', '—'],
            ['остаток (всего)', f'{ss_res:.1f}', f_res, f'{s2_res:.4f}', '—', '—', '—']],
           'Таблица 6. Дисперсионный анализ адекватности модели')

print('Вывод:', 'модель адекватна (F < F_крит).' if ok_f
      else 'модель неадекватна: остаточная дисперсия значимо больше ошибки опыта.')
""")

# ===========================================================================
md(r"""### 6.1. Уточнение порядка модели

Если квадратичная модель оказалась неадекватной, остаток содержит
структуру, которую квадратичная форма описать не может. В этом случае
модель дополняется кубическими членами
\(x_1^3,\ x_1^2 x_2,\ x_1 x_2^2,\ x_2^3\), и критерий Фишера повторяется.
Отклик \(T(v)\) при малых скоростях ведёт себя как \(L/v\), то есть
как гипербола; разложение гиперболы в ряд Тейлора требует членов
высокого порядка, поэтому значимая неадекватность квадратичной модели
физически ожидаема.
""")

code(r"""
TERMS3 = ['b₁₁₁ (x₁³)', 'b₁₁₂ (x₁²x₂)', 'b₁₂₂ (x₁x₂²)', 'b₂₂₂ (x₂³)']
cubic_ok = None


def x_row3(a, bb):
    return x_row(a, bb) + [a ** 3, a * a * bb, a * bb * bb, bb ** 3]


if ok_f:
    print('Квадратичная модель адекватна — уточнение не требуется.')
else:
    X3 = np.array([x_row3(a, bb) for a, bb in zip(x1, x2)])
    b3, *_ = np.linalg.lstsq(X3, y, rcond=None)
    yhat3 = X3 @ b3
    res3 = y - yhat3
    ss_res3 = float(res3 @ res3)
    f_res3 = N - X3.shape[1]
    s2_res3 = ss_res3 / f_res3
    se3 = np.sqrt(np.diag(s2_res3 * np.linalg.pinv(X3.T @ X3)))
    t3 = b3 / se3
    p3 = 2.0 * stats.t.sf(np.abs(t3), f_res3)

    ss_lof3 = max(ss_res3 - ss_pe, 0.0)
    f_lof3 = f_res3 - f_pe
    F3 = (ss_lof3 / f_lof3) / s2_pe if f_lof3 > 0 else float('nan')
    F3_crit = float(stats.f.ppf(0.95, f_lof3, f_pe)) if f_lof3 > 0 else float('nan')
    p3_lof = float(stats.f.sf(F3, f_lof3, f_pe)) if f_lof3 > 0 else float('nan')
    cubic_ok = bool(F3 < F3_crit)

    R2_3 = 1.0 - ss_res3 / ss_tot
    R2_3_adj = 1.0 - (1.0 - R2_3) * (N - 1) / f_res3

    print(f'кубическая модель: p = {X3.shape[1]}, R² = {R2_3:.4f}, '
          f'R²_adj = {R2_3_adj:.4f}, s = {math.sqrt(s2_res3):.3f} с')
    print(f'F = {F3:.3f}, F_крит(0.05; {f_lof3}; {f_pe}) = {F3_crit:.3f}, '
          f'p = {p3_lof:.3g}')
    print('Вывод:', 'кубическая модель адекватна.' if cubic_ok
          else 'и кубическая модель неадекватна: остаток имеет структуру, '
               'требуется другая форма зависимости (например, по ln T).')

    show_table(['дополнительный член', 'оценка b', 's.e.', 't', 'p'],
               [[TERMS3[i - 6], f'{b3[i]:+.4f}', f'{se3[i]:.4f}',
                 f'{t3[i]:+.2f}', f'{p3[i]:.3g}']
                for i in range(6, X3.shape[1])],
               'Таблица 6а. Дополнительные (кубические) члены модели')
""")

# ===========================================================================
md(r"""### 6.2. Логарифмическая модель

Если и кубическая модель неадекватна, причина в форме связи: при малых
скоростях \(T \approx L/v\), то есть отклик — гипербола. Полином любого
фиксированного порядка описывает её плохо. Логарифмирование превращает
степенную зависимость в линейную:

\[
\ln T = c_0 + c_1 x_1 + c_2 x_2 + c_{11}x_1^2 + c_{12}x_1x_2 + c_{22}x_2^2 .
\]

Критерий Фишера применяется к остаткам в логарифмическом масштабе:
дисперсия воспроизводимости пересчитывается по \(\ln T\) внутри
комбинаций.
""")

code(r"""
ln_ok = None
if cubic_ok is not True:
    yn = np.log(y)
    bn, *_ = np.linalg.lstsq(X, yn, rcond=None)
    resn = yn - X @ bn
    ss_resn = float(resn @ resn)
    f_resn = N - p
    s2_resn = ss_resn / f_resn

    ss_pe_n = 0.0
    for g in ACTIVE:
        gl = np.log(y[kk == g['k']])
        if gl.size > 1:
            ss_pe_n += float(((gl - gl.mean()) ** 2).sum())
    f_pe_n = N - K
    s2_pe_n = ss_pe_n / f_pe_n

    ss_lofn = max(ss_resn - ss_pe_n, 0.0)
    f_lofn = f_resn - f_pe_n
    Fn = (ss_lofn / f_lofn) / s2_pe_n if f_lofn > 0 else float('nan')
    Fn_crit = float(stats.f.ppf(0.95, f_lofn, f_pe_n)) if f_lofn > 0 else float('nan')
    pn = float(stats.f.sf(Fn, f_lofn, f_pe_n)) if f_lofn > 0 else float('nan')
    ln_ok = bool(Fn < Fn_crit)
    R2n = 1.0 - ss_resn / float(((yn - yn.mean()) ** 2).sum())
    se_n = np.sqrt(np.diag(s2_resn * np.linalg.pinv(X.T @ X)))
    tn = bn / se_n
    pt_n = 2.0 * stats.t.sf(np.abs(tn), f_resn)

    print(f'модель ln T: R² = {R2n:.4f}, s = {math.sqrt(s2_resn):.3f} (в лог. масштабе)')
    print(f'F = {Fn:.3f}, F_крит(0.05; {f_lofn}; {f_pe_n}) = {Fn_crit:.3f}, '
          f'p = {pn:.3g}')
    print('Вывод:', 'логарифмическая модель адекватна.' if ln_ok
          else 'логарифмическая модель также неадекватна.')
    show_table(['коэффициент', 'оценка c', 's.e.', 't', 'p'],
               [[NAMES[i], f'{bn[i]:+.4f}', f'{se_n[i]:.4f}',
                 f'{tn[i]:+.2f}', f'{pt_n[i]:.3g}'] for i in range(p)],
               'Таблица 6б. Коэффициенты модели ln T')
else:
    print('Кубическая модель адекватна — логарифмическая не требуется.')
""")

# ===========================================================================
md(r"""## 7. Корреляционный анализ

Нормировка факторов уже выполнена на этапе планирования: переход к
кодированным переменным \(x_i = (X_i − X_{i0})/\Delta X_i\) — это
линейное (MinMax) преобразование области варьирования в отрезок
\([-1; +1]\), поэтому отдельная нормировка данных не требуется.

Рассчитываются два коэффициента:

* **Пирсон** \(r\) — теснота линейной связи;
* **Кендалл** \(\tau\) — теснота монотонной связи, устойчивая к
  нелинейности и выбросам. Для отклика с выраженным нелинейным
  характером (T ≈ L/v) ранговая корреляция информативнее.

Коэффициенты проверяют три вещи:

1. **ортогональность плана** — \(r(x_1, x_2) = 0\): факторы не связаны,
   эффекты можно оценивать независимо;
2. **тесноту связи** каждого фактора с откликом;
3. корреляцию факторов с квадратичным членом — она объясняет, почему
   квадратичные эффекты значимы при слабой линейной связи.

Расчёт ведётся по средним значениям (25 точек). Корреляция по всем 250
точкам дала бы завышенную значимость: повторы внутри комбинации — не
независимые наблюдения, они отражают ошибку воспроизводимости.
""")

code(r"""
def corr_row(a, bb, label):
    # Пирсон — линейная связь, Кендалл — монотонная (ранговая).
    # Для нелинейного отклика Кендалл устойчивее и лучше отражает
    # направление связи.
    r, pv = stats.pearsonr(a, bb)
    tau, ptau = stats.kendalltau(a, bb)
    return {'label': label, 'r': float(r), 'p': float(pv),
            'tau': float(tau), 'p_tau': float(ptau), 'n': int(len(a))}


cor_rows = [
    # Ортогональность — свойство плана, а не данных: считаем по полной
    # матрице 25 комбинаций. Если брать только выполненные комбинации,
    # неполный набор теряет баланс и r уходит от нуля, хотя план
    # ортогонален по построению.
    corr_row(np.array([g['x1'] for g in GROUPS]),
             np.array([g['x2'] for g in GROUPS]),
             'x₁ — x₂ (ортогональность плана)'),
    corr_row(m1, my, 'x₁ — T̄'),
    corr_row(m2, my, 'x₂ — T̄'),
    corr_row(m1 * m1, my, 'x₁² — T̄'),
    corr_row(m2 * m2, my, 'x₂² — T̄'),
    corr_row(m1 * m2, my, 'x₁·x₂ — T̄'),
]

show_table(['пара', 'r (Пирсон)', 'p', 'τ (Кендалл)', 'p_τ', 'n', 'значимость'],
           [[c['label'], f"{c['r']:+.4f}", f"{c['p']:.3g}",
             f"{c['tau']:+.4f}", f"{c['p_tau']:.3g}", c['n'],
             'значимо' if c['p'] < 0.05 else 'незначимо'] for c in cor_rows],
           'Таблица 7. Коэффициенты корреляции Пирсона и Кендалла '
           '(по средним значениям комбинаций)')

write_csv(RES / 'correlation.csv',
          ['pair', 'pearson_r', 'pearson_p', 'kendall_tau', 'kendall_p', 'n'],
          [[c['label'], f"{c['r']:.6f}", f"{c['p']:.6g}",
            f"{c['tau']:.6f}", f"{c['p_tau']:.6g}", c['n']] for c in cor_rows])

r_orth = cor_rows[0]['r']
print(f'ортогональность: r(x₁, x₂) = {r_orth:+.4f} — '
      + ('план ортогонален.' if abs(r_orth) < 1e-9 else 'есть корреляция факторов.'))
""")

# ===========================================================================
md(r"""## 8. Графики

Все рисунки сохраняются в `docs/figures/` в разрешении 200 dpi и
используются в отчёте и презентации.
""")

code(r"""
# --- Рис. 1. Главные эффекты ------------------------------------------------
fig, ax = plt.subplots(1, 2, figsize=(10.4, 4.0))

for j, wtv in enumerate(LEVELS['max_vel_theta']):
    gs = [g for g in ACTIVE if abs(g['wt'] - wtv) < 1e-9]
    xs_ = [g['vx'] for g in gs]
    ys_ = [g['mean'] for g in gs]
    es_ = [g['std'] / math.sqrt(max(g['n'], 1)) for g in gs]
    ax[0].errorbar(xs_, ys_, yerr=es_, marker='o', ms=4, capsize=2.5,
                   lw=1.2, label=f'ω = {wtv:.3f} рад/с')
ax[0].set_xlabel('X₁ = max_vel_x, м/с')
ax[0].set_ylabel('T, с')
ax[0].set_title('Влияние линейной скорости')
ax[0].legend(fontsize=7, title='X₂', title_fontsize=7)

for i, vxv in enumerate(LEVELS['max_vel_x']):
    gs = [g for g in ACTIVE if abs(g['vx'] - vxv) < 1e-9]
    xs_ = [g['wt'] for g in gs]
    ys_ = [g['mean'] for g in gs]
    ax[1].plot(xs_, ys_, marker='s', ms=4, lw=1.2, label=f'v = {vxv:.3f} м/с')
ax[1].set_xlabel('X₂ = max_vel_theta, рад/с')
ax[1].set_ylabel('T, с')
ax[1].set_title('Влияние угловой скорости')
ax[1].legend(fontsize=7, title='X₁', title_fontsize=7)

fig.suptitle('Рис. 1. Главные эффекты факторов (среднее ± стандартная ошибка)', y=1.02)
fig.tight_layout()
fig.savefig(FIG / 'fig1_main_effects.png', bbox_inches='tight')
plt.show()
""")

code(r"""
# --- Рис. 2. Поверхность отклика --------------------------------------------
gi = np.linspace(-1.15, 1.15, 161)
GA, GB = np.meshgrid(gi, gi)
Z = (b[0] + b[1] * GA + b[2] * GB + b[3] * GA ** 2
     + b[4] * GA * GB + b[5] * GB ** 2)

fig, ax = plt.subplots(figsize=(6.6, 5.0))
cf = ax.contourf(GA, GB, Z, levels=20, cmap='viridis')
ax.contour(GA, GB, Z, levels=10, colors='w', linewidths=0.6, alpha=0.7)
sc = ax.scatter(m1, m2, c=my, cmap='viridis', s=42,
                edgecolor='k', linewidth=0.5, zorder=3)
ax.scatter([0], [0], marker='+', s=140, c='r', zorder=4, label='центр плана')
ax.set_xlabel('x₁ (max_vel_x)')
ax.set_ylabel('x₂ (max_vel_theta)')
quad_note = ('квадратичная модель' if ok_f
             else 'квадратичная аппроксимация (модель неадекватна)')
ax.set_title('Рис. 2. Поверхность отклика T(x₁, x₂), с\n'
             f'точки — эксперимент, фон — {quad_note}')
ax.legend(loc='upper right', fontsize=8)
fig.colorbar(cf, ax=ax, label='T, с')
fig.tight_layout()
fig.savefig(FIG / 'fig2_response_surface.png', bbox_inches='tight')
plt.show()
""")

code(r"""
# --- Рис. 3. Диаграмма взаимодействия ---------------------------------------
fig, ax = plt.subplots(figsize=(6.4, 4.2))
for vxv in LEVELS['max_vel_x']:
    gs = [g for g in ACTIVE if abs(g['vx'] - vxv) < 1e-9]
    ax.plot([g['x2'] for g in gs], [g['mean'] for g in gs],
            marker='o', ms=4.5, lw=1.4, label=f'X₁ = {vxv:.3f} м/с')
ax.set_xlabel('x₂ (кодированная max_vel_theta)')
ax.set_ylabel('T, с')
ax.set_title('Рис. 3. Взаимодействие X₁ × X₂:\nнаклон линий зависит от скорости')
ax.set_xticks(CODED)
ax.legend(fontsize=8, title='X₁', title_fontsize=8)
fig.tight_layout()
fig.savefig(FIG / 'fig3_interaction.png', bbox_inches='tight')
plt.show()
""")

code(r"""
# --- Рис. 4. Остатки --------------------------------------------------------
fig, ax = plt.subplots(1, 2, figsize=(10.0, 4.0))

ax[0].scatter(yhat, resid, s=16, alpha=0.75, edgecolor='k', linewidth=0.3)
ax[0].axhline(0.0, color='r', lw=1.0)
ax[0].set_xlabel('предсказание модели, с')
ax[0].set_ylabel('остаток, с')
ax[0].set_title('Остатки против предсказания')

stats.probplot(resid, dist='norm', plot=ax[1])
ax[1].set_title('Нормальный вероятностный график остатков')
ax[1].set_xlabel('теоретические квантили')
ax[1].set_ylabel('остатки, с')

fig.suptitle('Рис. 4. Диагностика остатков', y=1.02)
fig.tight_layout()
fig.savefig(FIG / 'fig4_residuals.png', bbox_inches='tight')
plt.show()

sw = stats.shapiro(resid) if resid.size <= 5000 else None
if sw is not None:
    print(f'критерий Шапиро—Уилка: W = {sw.statistic:.4f}, p = {sw.pvalue:.3g} — '
          + ('остатки согласуются с нормальным законом.'
             if sw.pvalue > 0.05 else 'есть отклонение от нормальности.'))
""")

# ===========================================================================
md(r"""## 9. Выводы

Ниже выводы формируются автоматически по результатам расчётов: при
изменении данных ноутбук достаточно выполнить заново.
""")

code(r"""
sgn = lambda v: f'{v:+.3f}'  # noqa: E731
eff = {n: float(b[i]) for i, n in enumerate(
    ['b0', 'b1', 'b2', 'b11', 'b12', 'b22'])}

lines = []
lines.append(f'**1. План.** Полный факторный план 5×5 с {REPS} повторностями '
             f'выполнен: {len(valid)} из {len(raw)} опытов приняты '
             f'(доля успеха {100.0 * len(valid) / max(len(raw), 1):.1f} %).')

lines.append(f'**2. Однородность.** G = {G:.4f} при G_крит = {G_crit:.4f}: '
             + ('дисперсии однородны, повторы объединены.'
                if ok_c else 'дисперсии неоднородны.'))

lines.append(f'**3. Модель.** R² = {R2:.4f}, R²_adj = {R2_adj:.4f}, '
             f's = {math.sqrt(s2_res):.2f} с.')
if ok_f:
    lines.append(f'   Квадратичная модель адекватна: F = {F_lof:.2f} < '
                 f'F_крит = {F_crit:.2f} — остаточная дисперсия не превышает '
                 f'ошибку воспроизводимости.')
elif cubic_ok:
    lines.append(f'   Квадратичная модель неадекватна (F = {F_lof:.2f} > '
                 f'F_крит = {F_crit:.2f}), но кубическая адекватна '
                 f'(F = {F3:.2f} < F_крит = {F3_crit:.2f}). Для описания '
                 f'зависимости нужны члены третьего порядка: T(v) ведёт себя '
                 f'как L/v, и квадратичная форма недостаточна.')
else:
    lines.append(f'   Ни квадратичная (F = {F_lof:.2f}), ни кубическая '
                 f'(F = {F3:.2f}) модель неадекватны.')
    if ln_ok:
        lines.append(f'   Модель для ln T адекватна: F = {Fn:.2f} < '
                     f'F_крит = {Fn_crit:.2f}. Следовательно, отклик '
                     f'описывается степенной зависимостью: T растёт при '
                     f'уменьшении скорости примерно как 1/v, что '
                     f'согласуется с физической оценкой T ≈ L/v.')
    else:
        lines.append('   И логарифмическая модель неадекватна: остаток '
                     'сохраняет структуру, требуется иная форма связи.')

lines.append(f'   Стационарная точка ниже найдена по квадратичной модели; '
             + ('она адекватна, поэтому оценка оптимума корректна.'
                if ok_f else
                'при неадекватности она носит оценочный характер — как '
                'направление поиска, а не как точное значение.'))

lines.append(f'**4. Эффекты.** Линейный эффект скорости b₁ = {sgn(eff["b1"])} с '
             f'(p = {pval[1]:.3g}), квадратичный b₁₁ = {sgn(eff["b11"])} с '
             f'(p = {pval[3]:.3g}); эффект угловой скорости b₂ = {sgn(eff["b2"])} с '
             f'(p = {pval[2]:.3g}); взаимодействие b₁₂ = {sgn(eff["b12"])} с '
             f'(p = {pval[4]:.3g}).')

lines.append(f'**5. Оптимум.** Стационарная точка x* = ({xs[0]:+.3f}; {xs[1]:+.3f}) '
             f'соответствует X₁* = {vx_star:.3f} м/с и X₂* = {wt_star:.3f} рад/с, '
             f'T* = {Tx:.2f} с; тип точки — {kind}. '
             + ('Точка лежит внутри области эксперимента.'
                if not out_sides else
                'Точка вне области по ' + ' и '.join(out_sides)
                + ' — оптимум достигается на границе.'))

best = min(ACTIVE, key=lambda g: g['mean'])
worst = max(ACTIVE, key=lambda g: g['mean'])
lines.append(f'**6. Наблюдаемый диапазон.** Лучшая комбинация: '
             f'X₁ = {best["vx"]:.3f} м/с, X₂ = {best["wt"]:.3f} рад/с, '
             f'T̄ = {best["mean"]:.2f} с; худшая: X₁ = {worst["vx"]:.3f} м/с, '
             f'X₂ = {worst["wt"]:.3f} рад/с, T̄ = {worst["mean"]:.2f} с. '
             f'Отношение {worst["mean"] / best["mean"]:.2f}×.')

in1 = abs(xs[0]) <= 1.0
in2 = abs(xs[1]) <= 1.0
if pval[3] < 0.05 and eff['b11'] > 0:
    if in1:
        verdict = ('подтверждается в направлении линейной скорости: '
                   f'b₁₁ = {eff["b11"]:+.2f} с значим и положителен, '
                   f'минимум по x₁ лежит внутри области (X₁* = {vx_star:.2f} м/с)')
        if not in2:
            verdict += ('; по x₂ стационарная точка выходит за границу, '
                        'значимого влияния ω не обнаружено')
    else:
        verdict = ('подтверждается частично: b₁₁ значим и положителен, '
                   'но минимум по x₁ лежит вне области — внутри диапазона '
                   'отклик монотонен')
elif pval[3] < 0.05:
    verdict = ('не подтверждается: b₁₁ значим, но отрицателен — '
               'минимума внутри области нет')
else:
    verdict = f'не подтверждается: b₁₁ незначим (p = {pval[3]:.3g})'
lines.append('**7. Проверка гипотезы.** Гипотеза о немонотонной зависимости '
             'времени навигации от предельной скорости ' + verdict + '.')
lines.append('   ' + ('Взаимодействие значимо (p = %.3g) — положение оптимума '
                      'по скорости зависит от допустимой скорости поворота.'
                      % pval[4] if pval[4] < 0.05 else
                      'Взаимодействие незначимо (p = %.3g) — влияние скорости '
                      'можно рассматривать отдельно от ω.' % pval[4]))

display(Markdown('\n\n'.join(lines)))
""")

code(r"""
# --- Сводка для отчёта: сохраняем ключевые числа в JSON ---------------------
import json

summary = {
    'shifr': 'HW5.M2.2026.2',
    'n_planned': int(n_total),
    'n_valid': int(len(valid)),
    'n_rejected': int(len(reject)),
    'cochran_G': G,
    'cochran_G_crit': G_crit,
    'cochran_ok': bool(ok_c),
    'R2': float(R2),
    'R2_adj': float(R2_adj),
    's_residual_s': float(math.sqrt(s2_res)),
    'fisher_F': float(F_lof),
    'fisher_F_crit': float(F_crit),
    'fisher_p': float(p_lof),
    'adequate': bool(ok_f),
    'cubic_adequate': (None if cubic_ok is None else bool(cubic_ok)),
    'fisher_F_cubic': (float(F3) if cubic_ok is not None else None),
    'fisher_F_cubic_crit': (float(F3_crit) if cubic_ok is not None else None),
    'ln_adequate': (None if ln_ok is None else bool(ln_ok)),
    'fisher_F_ln': (float(Fn) if ln_ok is not None else None),
    'fisher_F_ln_crit': (float(Fn_crit) if ln_ok is not None else None),
    'coefficients': {k: float(v) for k, v in eff.items()},
    'p_values': {k: float(pval[i]) for i, k in enumerate(
        ['b0', 'b1', 'b2', 'b11', 'b12', 'b22'])},
    'x_star_coded': [float(xs[0]), float(xs[1])],
    'optimum': {'max_vel_x': float(vx_star), 'max_vel_theta': float(wt_star),
                'T_s': float(Tx), 'kind': kind, 'inside': bool(inside)},
    'correlation': {c['label']: {'r': c['r'], 'p': c['p'],
                                'tau': c['tau'], 'p_tau': c['p_tau']}
                    for c in cor_rows},
    'best_combo': {'max_vel_x': best['vx'], 'max_vel_theta': best['wt'],
                   'T_mean_s': best['mean']},
}

with open(RES / 'analysis_summary.json', 'w', encoding='utf-8') as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
print('сохранено:', RES / 'analysis_summary.json')
print(json.dumps({k: summary[k] for k in
                  ('n_valid', 'R2', 'fisher_F', 'adequate', 'optimum')},
                 ensure_ascii=False, indent=2))
""")

# ===========================================================================
nb = new_notebook(cells=cells)
nb.metadata.update({
    'kernelspec': {'display_name': 'Python 3', 'language': 'python',
                   'name': 'python3'},
    'language_info': {'name': 'python', 'version': '3'},
})
nb.metadata['title'] = 'HW5.M2.2026.2 — план и анализ эксперимента'

nbformat.write(nb, str(OUT))
print('сохранено:', OUT)
print('ячеек:', len(cells))
