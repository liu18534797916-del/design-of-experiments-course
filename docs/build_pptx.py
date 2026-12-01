#!/usr/bin/env python3
"""Сборка презентации HW5.M2.2026.2.pptx.

Запускать интерпретатором .venv_pptx (там python-pptx и Pillow, но нет numpy):
    /home/shuai/桌面/.venv_pptx/bin/python docs/build_pptx.py

Числа берутся из results/analysis_summary.json, который создаёт ноутбук,
и из results/summary_by_combo.csv. Рисунки — из docs/figures/.
Если видео ещё не записано, слайд получает рамку-заглушку.
"""
import csv
import json
import math
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path('/home/shuai/桌面/hw5_ws')
RES = ROOT / 'results'
FIG = ROOT / 'docs' / 'figures'
VID = ROOT / 'docs' / 'video' / 'experiment_30s.mp4'
POSTER = ROOT / 'docs' / 'video' / 'poster.png'
# Запись идёт с полного экрана 1920 × 1080; рамка на слайде повторяет эту
# пропорцию, иначе PowerPoint вписывает ролик с чёрными полями.
VIDEO_ASPECT = 1920 / 1080
OUT = ROOT / 'HW5.M2.2026.2.pptx'

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x86, 0xDE)
GREY = RGBColor(0x59, 0x59, 0x59)
LIGHT = RGBColor(0xEE, 0xF3, 0xFA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x84, 0x49)
RED = RGBColor(0xB0, 0x30, 0x24)

FONT = 'Times New Roman'
W = Inches(13.333)
H = Inches(7.5)

# --- данные -----------------------------------------------------------------
summary = {}
sp = RES / 'analysis_summary.json'
if sp.exists():
    summary = json.loads(sp.read_text(encoding='utf-8'))
else:
    print('ВНИМАНИЕ: нет analysis_summary.json — презентация будет с заглушками')

combos = []
cp = RES / 'summary_by_combo.csv'
if cp.exists():
    with open(cp, newline='', encoding='utf-8') as fh:
        combos = list(csv.DictReader(fh))


def num(key, fmt='{:.2f}', default='—'):
    v = summary.get(key)
    # nan означает «не посчитано» (например, Fisher при K < p), а не значение.
    if v is None or (isinstance(v, float) and v != v):
        return default
    return fmt.format(v)


def ru(x, nd=2):
    """Число с запятой в качестве десятичного разделителя.

    Остальной текст набран с запятыми (0,65 м/с), поэтому
    автоматически отформатированные числа тоже должны быть с запятой.
    """
    return f'{x:.{nd}f}'.replace('.', ',')


def ru_num(key, nd=2):
    """Число из summary_json в русской записи; nan → прочерк."""
    v = summary.get(key)
    if v is None or (isinstance(v, float) and v != v):
        return '—'
    return ru(v, nd)


def cochran_txt():
    """Решение по Кохрену; при непосчитанной статистике — прочерк."""
    g = summary.get('cochran_G')
    if g is None or (isinstance(g, float) and g != g):
        return '—'
    return 'однородны' if summary.get('cochran_ok') else 'неоднородны'


def series_stats():
    """Разброс и размах по выполненным комбинациям.

    Нужны для слайдов 2 и 5: длительность одного опыта и оценка σ
    должны совпадать с фактической серией, а не с проектной оценкой.
    """
    var, mins, maxs = [], [], []
    for c in combos:
        try:
            n = int(c['n'])
            s = float(c['std_s'])
        except (KeyError, ValueError):
            continue
        if n < 2 or s != s:
            continue
        var.append(s * s)
        mins.append(float(c['min_s']))
        maxs.append(float(c['max_s']))
    if not var:
        return None
    return {'s_pool': math.sqrt(sum(var) / len(var)),
            'K': len(var), 't_min': min(mins), 't_max': max(maxs)}


SER = series_stats()
T_LO = SER['t_min'] if SER else 12.0
T_HI = SER['t_max'] if SER else 37.0
# n_min — величина этапа планирования, поэтому σ берётся ожидаемая
# (≈ 1,0 с по предварительным запускам), а не фактическая по всей серии:
# фактический разброс неоднороден и разбирается в п. 5.3.
SIGMA_PLAN = 1.0
N_MIN_CALC = (2.26 * SIGMA_PLAN / 1.0) ** 2
N_MIN = max(2, math.ceil(N_MIN_CALC))


def cell_value(vx, wt):
    """Среднее время по комбинации из summary_by_combo.csv (или None)."""
    for c in combos:
        try:
            if (abs(float(c['max_vel_x']) - vx) < 1e-9
                    and abs(float(c['max_vel_theta']) - wt) < 1e-9):
                v = float(c['mean_s'])
                # nan — комбинация ещё не выполнена; nan truthy, поэтому
                # проверять надо именно на nan, а не на истинность.
                return None if v != v else v
        except (KeyError, ValueError):
            return None
    return None


def verdict(F_key, ok_key):
    """Вывод по критерию Фишера; nan означает «не посчитано».

    Кубическая модель и модель ln T считаются только при неадекватной
    квадратичной. Если квадратичная адекватна, прочерк в таблице читался
    бы как пропуск в анализе, поэтому такой случай подписан явно.
    """
    F = summary.get(F_key)
    if F is None or (isinstance(F, float) and F != F):
        if F_key != 'fisher_F' and summary.get('adequate'):
            return 'не требуется'
        return '—'
    return 'адекватна' if summary.get(ok_key) else 'неадекватна'


def star_sides():
    """Какие координаты стационарной точки вышли за отрезок [−1; +1].

    Флаг inside относится к паре целиком, но для вывода важно, по какому
    именно фактору точка вне области: по x₁ — значит минимума внутри
    диапазона нет, по x₂ — обычно лишь слабая зависимость от ω.
    """
    xs = summary.get('x_star_coded') or []
    out = []
    try:
        if len(xs) > 0 and not -1.0 <= float(xs[0]) <= 1.0:
            out.append('x₁')
        if len(xs) > 1 and not -1.0 <= float(xs[1]) <= 1.0:
            out.append('x₂')
    except (TypeError, ValueError):
        return []
    return out


OUT_SIDES = star_sides()


def inside_note():
    """Короткая оговорка о положении стационарной точки."""
    if not opt:
        return ''
    if not OUT_SIDES:
        return 'Точка лежит внутри области плана.'
    return f'Точка вне области варьирования по {" и ".join(OUT_SIDES)}.'


def optimum_line():
    """Строка про стационарную точку с оговоркой про границу области."""
    if not opt:
        return 'Оптимум по модели не определён.'
    return (f'Оптимум по модели: X₁* = {ru(opt.get("max_vel_x", 0), 2)} м/с, '
            f'X₂* = {ru(opt.get("max_vel_theta", 0), 2)} рад/с, '
            f'T* = {ru(opt.get("T_s", 0), 1)} с. ' + inside_note())


def hypothesis_line():
    """Вывод о гипотезе — по знаку и значимости b₁₁ и положению минимума.

    Одного положительного b₁₁ недостаточно: если стационарная точка
    лежит вне области, внутри диапазона отклик монотонен и говорить
    об обнаруженном минимуме нельзя.
    """
    b11 = coef.get('b11')
    p11 = pval.get('b11')
    if b11 is None or p11 is None:
        return 'Гипотеза о немонотонности: данных недостаточно для проверки.'
    if p11 < 0.05 and b11 > 0:
        vx = opt.get('max_vel_x')
        at = f' при X₁ ≈ {ru(vx, 2)} м/с' if vx else ''
        if not OUT_SIDES:
            return ('Гипотеза подтверждена: зависимость T(v) немонотонна, '
                    f'квадратичный член b₁₁ = {ru(b11, 2)} с значим и '
                    f'положителен, минимум лежит внутри области{at}.')
        if 'x₁' not in OUT_SIDES:
            return ('Гипотеза подтверждена в направлении линейной скорости: '
                    f'b₁₁ = {ru(b11, 2)} с значим и положителен, минимум '
                    f'по x₁ лежит внутри области{at}; по x₂ стационарная '
                    'точка выходит за границу, а значимого влияния ω '
                    'на время не обнаружено.')
        trend = 'убывает' if (coef.get('b1') or 0) < 0 else 'возрастает'
        return ('Гипотеза подтверждена частично: квадратичный член '
                f'b₁₁ = {ru(b11, 2)} с значим и положителен, но минимум '
                'по x₁ лежит вне области варьирования — в изученном '
                f'диапазоне T монотонно {trend} с ростом v.')
    if p11 < 0.05:
        return ('Гипотеза не подтверждена: b₁₁ значим, но отрицателен '
                '— минимума внутри области нет.')
    return ('Гипотеза не подтверждена: b₁₁ незначим '
            f'(p = {ru(p11, 2)}).')


def model_line():
    """Вывод об адекватности квадратичной модели."""
    F = summary.get('fisher_F')
    if F is None or (isinstance(F, float) and F != F):
        return 'Методический результат: адекватность квадратичной модели не проверена.'
    if summary.get('adequate'):
        return ('Методический результат: квадратичная модель адекватна '
                f'(F = {ru(F, 2)}), повторный эксперимент не требуется.')
    return ('Методический результат: квадратичная модель неадекватна из-за '
            'гиперболической формы T ≈ L/v; для описания нужны члены '
            'третьего порядка или модель ln T.')


def omega_note():
    """Строка про кривизну отклика по ω.

    b₂₂ может быть значим при незначимом b₂: это означает внутренний
    минимум по угловой скорости, и тогда молчать о нём нельзя — иначе
    таблица коэффициентов и выводы расходятся.
    """
    b22 = coef.get('b22')
    b2 = coef.get('b2')
    p22 = pval.get('b22')
    if b22 is None or p22 is None:
        return ''
    if isinstance(b22, float) and b22 != b22:
        return ''
    if isinstance(p22, float) and p22 != p22:
        return ''
    if p22 >= 0.05:
        return ''
    if b22 > 0:
        s = (f' Квадратичный эффект ω значим (b₂₂ = +{ru(b22, 2)} с, '
             f'p = {ru(p22, 3)}): при малом ω время растёт.')
        if b2 is not None:
            x2s = -b2 / (2.0 * b22)
            if -1.0 <= x2s <= 1.0:
                s += (f' Минимум по ω — около '
                      f'{ru(1.25 + 0.75 * x2s, 2)} рад/с.')
        return s
    return (f' Квадратичный эффект ω значим (b₂₂ = −{ru(abs(b22), 2)} с, '
            f'p = {ru(p22, 3)}) — рост ω сокращает время.')


def interaction_line():
    """Вывод о взаимодействии — по значимости b₁₂ и величине эффекта.

    Значимость берётся из t-критерия, а не из порога по отношению
    времён: иначе вывод расходится с таблицей коэффициентов.
    """
    p12 = pval.get('b12')
    hi = cell_value(1.0, 0.5)
    lo = cell_value(1.0, 2.0)
    span = ''
    if hi and lo:
        span = (f' При v = 1,0 м/с разница между ω = 0,5 и ω = 2,0 рад/с '
                f'составляет {ru(hi - lo, 1)} с ({ru(hi, 1)} и {ru(lo, 1)} с).')
    if p12 is None or (isinstance(p12, float) and p12 != p12):
        return ('Взаимодействие «скорость × скорость поворота»: '
                'коэффициент b₁₂ не оценён.')
    if p12 >= 0.05:
        return ('Взаимодействие x₁·x₂ незначимо (p = ' + ru(p12, 2) + '): '
                'влияние скорости на время можно рассматривать отдельно '
                'от допустимой скорости поворота.' + span + omega_note())
    if hi and lo and hi > lo:
        return ('Взаимодействие «скорость × скорость поворота» значимо: '
                'при v = 1,0 м/с и ω = 0,5 рад/с робот тратит '
                f'в {ru(hi / lo, 1)} раза больше времени, чем при '
                f'ω = 2,0 рад/с ({ru(hi, 1)} с против {ru(lo, 1)} с).')
    if hi and lo:
        return ('Взаимодействие значимо, но обратное: при v = 1,0 м/с '
                'большое ω даёт большее время '
                f'({ru(lo, 1)} с против {ru(hi, 1)} с) — сказывается '
                'перерегулирование на поворотах.')
    return ('Взаимодействие «скорость × скорость поворота» значимо: '
            'оптимум по v зависит от ω.' + omega_note())


def effect_note():
    """Пояснение к рис. 1 — только про видимое расхождение кривых.

    Здесь нет слова «значимо»: статистический вывод делается по b₁₂
    на слайде 12, а подпись к рисунку описывает то, что видно.
    """
    lo_w = cell_value(1.0, 0.5)
    hi_w = cell_value(1.0, 2.0)
    if not lo_w or not hi_w:
        return ''
    rel = lo_w / hi_w - 1.0
    if rel > 0.2:
        return ('Кривые для ω = 0,5 и ω = 2,0 расходятся при большой v: '
                'малому ω не хватает скорости доворота.')
    if rel < -0.2:
        return ('При v = 1,0 м/с малое ω даёт меньшее время: сказывается '
                'перерегулирование на поворотах.')
    return 'При v = 1,0 м/с кривые для разных ω идут близко.'


def recommendation_line():
    """Практическая рекомендация — из значимости взаимодействия.

    Совет «повышать скорости только вместе» верен только при
    значимом b₁₂; иначе он противоречит таблице коэффициентов.
    """
    p12 = pval.get('b12')
    b1 = coef.get('b1')
    b22 = coef.get('b22')
    p22 = pval.get('b22')
    if p12 is None or (isinstance(p12, float) and p12 != p12):
        return ('Практическая рекомендация: пара (max_vel_x, '
                'max_vel_theta) требует дополнительных данных.')
    if p12 < 0.05:
        return ('Практическая рекомендация: повышать max_vel_x только '
                'вместе с max_vel_theta; увеличение одной скорости без '
                'другой даёт обратный эффект.')
    # При значимой кривизне по ω совет «не трогать max_vel_theta» неверен:
    # у времени есть внутренний минимум по угловой скорости.
    if (b22 is not None and b22 > 0 and p22 is not None
            and not (isinstance(p22, float) and p22 != p22)
            and p22 < 0.05 and opt.get('inside')):
        return ('Практическая рекомендация: держать max_vel_x ≈ '
                f'{ru(opt.get("max_vel_x", 0), 2)} м/с и max_vel_theta ≈ '
                f'{ru(opt.get("max_vel_theta", 0), 2)} рад/с; слишком '
                'малое ω заметно увеличивает время.')
    if b1 is not None and b1 < 0:
        return ('Практическая рекомендация: время убывает с ростом '
                'max_vel_x (b₁ < 0), а взаимодействие незначимо — можно '
                'увеличивать линейную скорость, не поднимая отдельно '
                'max_vel_theta.')
    return ('Практическая рекомендация: значимого выигрыша от роста '
            'max_vel_x в изученном диапазоне нет.')


opt = summary.get('optimum') or {}
best = summary.get('best_combo') or {}
coef = summary.get('coefficients') or {}
pval = summary.get('p_values') or {}
corr = summary.get('correlation') or {}

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]


# --- помощники --------------------------------------------------------------
def textbox(slide, text, left, top, width, height, size=16, bold=False,
            color=None, align=PP_ALIGN.LEFT, italic=False, anchor=None,
            space_after=4):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    if anchor is not None:
        tf.vertical_anchor = anchor
    lines = text.split('\n')
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = line
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = color or NAVY
    return tb


def header(slide, title, subtitle=None, num_=None):
    bar = slide.shapes.add_shape(1, 0, 0, W, Inches(1.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()
    bar.shadow.inherit = False
    t = slide.shapes.add_textbox(Inches(0.55), Inches(0.14), W - Inches(1.1),
                                 Inches(0.78))
    tf = t.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.name = FONT
    r.font.size = Pt(27)
    r.font.bold = True
    r.font.color.rgb = WHITE
    if subtitle:
        textbox(slide, subtitle, Inches(0.55), Inches(1.12),
                W - Inches(1.1), Inches(0.38), size=13, italic=True, color=GREY)
    if num_ is not None:
        textbox(slide, str(num_), W - Inches(1.05), H - Inches(0.5),
                Inches(0.6), Inches(0.3), size=11, color=GREY,
                align=PP_ALIGN.RIGHT)


def bullets(slide, items, left, top, width, height, size=15, gap=8,
            bullet_color=None):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        r = p.add_run()
        r.text = '•  ' + item
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.color.rgb = bullet_color or RGBColor(0x20, 0x20, 0x20)
    return tb


def table(slide, rows, left, top, width, height, col_ratios=None, size=11,
          header_fill=NAVY, align_center=True):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), left, top, width, height)
    tbl = shape.table
    if col_ratios:
        total = sum(col_ratios)
        for i, rt in enumerate(col_ratios):
            tbl.columns[i].width = Emu(int(width * rt / total))
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.text = ''
            cell.margin_left = Inches(0.06)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if align_center else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT
            r.font.size = Pt(size)
            if ri == 0:
                r.font.bold = True
                r.font.color.rgb = WHITE
                cell.fill.solid()
                cell.fill.fore_color.rgb = header_fill
            else:
                r.font.color.rgb = RGBColor(0x20, 0x20, 0x20)
                cell.fill.solid()
                cell.fill.fore_color.rgb = LIGHT if ri % 2 else WHITE
    return tbl


def picture(slide, path, left, top, max_w, max_h):
    if not Path(path).exists():
        textbox(slide, f'[нет файла {Path(path).name}]', left, top, max_w,
                Inches(0.4), size=12, color=RED)
        return
    iw, ih = Image.open(path).size
    k = min(max_w / iw, max_h / ih)
    w, h = int(iw * k), int(ih * k)
    slide.shapes.add_picture(str(path), int(left + (max_w - w) / 2),
                             int(top + (max_h - h) / 2), w, h)


def slide_new():
    return prs.slides.add_slide(BLANK)


# ===========================================================================
# 1. Титул
s = slide_new()
bg = s.shapes.add_shape(1, 0, 0, W, H)
bg.fill.solid()
bg.fill.fore_color.rgb = NAVY
bg.line.fill.background()
bg.shadow.inherit = False
accent = s.shapes.add_shape(1, 0, Inches(4.62), W, Inches(0.09))
accent.fill.solid()
accent.fill.fore_color.rgb = BLUE
accent.line.fill.background()
accent.shadow.inherit = False

textbox(s, 'Казанский (Приволжский) федеральный университет\n'
           'Институт информационных технологий и интеллектуальных систем',
        Inches(0.9), Inches(0.6), Inches(11.5), Inches(0.9), size=13,
        color=RGBColor(0xC9, 0xD6, 0xEA))
textbox(s, 'Влияние предельной скорости робота\nна время навигации '
           'в среде с неизвестными препятствиями',
        Inches(0.9), Inches(1.9), Inches(11.6), Inches(1.8), size=34,
        bold=True, color=WHITE)
textbox(s, 'Домашнее задание № 5  ·  тема 2  ·  шифр HW5.M2.2026.2',
        Inches(0.9), Inches(4.0), Inches(11.6), Inches(0.5), size=16,
        color=RGBColor(0x9E, 0xC5, 0xF0))
textbox(s, 'Лю Шуайшуай, группа М2, 2026\n'
           'Дисциплина «Планирование, проведение и анализ экспериментов»',
        Inches(0.9), Inches(5.0), Inches(11.6), Inches(0.9), size=14,
        color=WHITE)
textbox(s, 'Симулятор Gazebo Harmonic 8  ·  ROS 2 Jazzy  ·  Nav2 (SMAC 2D + DWB)',
        Inches(0.9), Inches(6.5), Inches(11.6), Inches(0.4), size=12,
        color=RGBColor(0x9E, 0xC5, 0xF0))

# ===========================================================================
# 2. Цель и гипотеза
s = slide_new()
header(s, 'Цель эксперимента и научная гипотеза', num_=2)

textbox(s, 'Цель', Inches(0.55), Inches(1.35), Inches(5.9), Inches(0.4),
        size=17, bold=True, color=BLUE)
textbox(s, 'Установить, как предельная линейная скорость робота и предельная '
           'скорость поворота влияют на время прохождения маршрута в полигоне '
           'с неизвестными препятствиями, и найти область значений этих '
           'параметров, где время навигации минимально при сохранении '
           'успешности прохождения.',
        Inches(0.55), Inches(1.8), Inches(5.9), Inches(2.2), size=14)

textbox(s, 'Научная гипотеза', Inches(6.85), Inches(1.35), Inches(5.9), Inches(0.4),
        size=17, bold=True, color=BLUE)
textbox(s, 'Время навигации T не убывает монотонно с ростом скорости v, '
           'а имеет минимум. При малых v время определяется временем '
           'перемещения (T ≈ L/v). При больших v радиус поворота R = v/ω '
           'превышает половину свободной ширины коридора, возникают '
           'перерегулирование и повторные заходы — T снова растёт.',
        Inches(6.85), Inches(1.8), Inches(5.9), Inches(2.2), size=14)

table(s, [
    ['Свойство', 'Как выполняется'],
    ['Проверяемость', 'Измеряется T, проверяется значимость b₁, b₁₁, b₁₂'],
    ['Экономичность', f'Один опыт {ru(T_LO, 0)}–{ru(T_HI, 0)} с модельного '
                      'времени, весь план — 250 опытов'],
    ['Применимость', 'Даёт обоснованный выбор max_vel_x и max_vel_theta для DWB'],
    ['Расширяемость', 'Можно добавить факторы, не меняя программу'],
    ['Консервативность', 'Опровержение не разрушает постановку'],
], Inches(0.55), Inches(4.25), Inches(12.2), Inches(2.3),
    col_ratios=[2.4, 9.6], size=12, align_center=False)
textbox(s, 'Тип гипотезы: исследовательская (exploratory); эксперимент активный, '
           'управляемый — факторы задаёт исследователь.',
        Inches(0.55), Inches(6.65), Inches(12.2), Inches(0.4), size=12,
        italic=True, color=GREY)

# ===========================================================================
# 3. Чёрный ящик
s = slide_new()
header(s, 'Чёрный ящик эксперимента', 'Входы, управляемые и случайные факторы, отклик', 3)

table(s, [
    ['Группа', 'Фактор', 'Значения / область'],
    ['Входной X₁', 'max_vel_x, м/с', '0,30  0,475  0,65  0,825  1,00'],
    ['Входной X₂', 'max_vel_theta, рад/с', '0,50  0,875  1,25  1,625  2,00'],
    ['Управляемый', 'Геометрия полигона', '11,0 × 7,5 м; внутренняя стена 0,2 × 3,0 м'],
    ['Управляемый', 'Препятствия', '2 шт., 0,45 × 0,45 × 0,60 м, фиксированные полосы'],
    ['Управляемый', 'Планировщики', 'SMAC 2D (allow_unknown) + DWB, 7 критиков'],
    ['Управляемый', 'Кинематика', 'min_vel_x = 0, acc_x = 2,5 м/с², acc_θ = 3,2 рад/с²'],
    ['Случайный', 'Положение препятствий', 'равномерно в полосах, зерно 10 000 + блок'],
    ['Случайный', 'Шум лидара, дискретность карты', '±0,02 м; 0,05 м'],
    ['Случайный', 'Задержки DDS, проскальзывание', 'не контролируются'],
    ['Отклик Y', 'Время навигации T', 'модельное время Gazebo, с'],
], Inches(0.55), Inches(1.7), Inches(12.2), Inches(4.9),
    col_ratios=[2.3, 3.6, 6.3], size=12, align_center=False)

textbox(s, 'Рандомизированный блочный план: номер повторности = блок, '
           'внутри блока расстановка препятствий одинакова для всех 25 комбинаций.',
        Inches(0.55), Inches(6.75), Inches(12.2), Inches(0.4), size=12,
        italic=True, color=GREY)

# ===========================================================================
# 4. Установка
s = slide_new()
header(s, 'Экспериментальная установка', 'Полигон, робот и программный стек', 4)

picture(s, FIG / 'fig0_arena.png', Inches(0.45), Inches(1.55), Inches(7.5),
        Inches(5.3))

bullets(s, [
    'Робот SCOUT: дифференциальный привод, контур 0,925 × 0,38 м',
    'Симулятор Gazebo Harmonic 8, мир 11,0 × 7,5 м',
    'ROS 2 Jazzy: nav2_bringup, map_server, bt_navigator',
    'Планирование: SMAC 2D + DWB, как в проекте «Nav2 + DWB»',
    'Локализация: истинная поза Gazebo (gt_localizer)',
    'Датчик: 2D-лидар 360°, 4,0 м, ±0,02 м',
    'Препятствия появляются в рантайме через SpawnEntity',
], Inches(8.15), Inches(1.65), Inches(4.8), Inches(5.2), size=13, gap=10)

# ===========================================================================
# 5. Ход эксперимента
s = slide_new()
header(s, 'Ход одного опыта',
       f'Полностью автоматический цикл, {ru(T_LO, 0)}–{ru(T_HI, 0)} с '
       'модельного времени', 5)

steps = [
    'Сброс стека навигации, перевод робота в стартовую позу (1,0; 1,2)',
    'Удаление старых препятствий и спавн новых по зерну блока',
    'Установка max_vel_x и max_vel_theta через сервис параметров',
    'Запуск навигации и карты затрат, прогрев 1,5 с',
    'Проверка локализации (иначе NO_LOC и повтор)',
    'Отправка цели NavigateToPose (9,6; 5,6)',
    'Ожидание статуса SUCCEEDED, замер T по модельным часам',
    'Проверка, что робот действительно достиг цели (по истинной позе)',
    'Запись строки в CSV: факторы, блок, T, статус, попытки',
    'Переход к следующей комбинации плана',
]
for i, st in enumerate(steps):
    col = 0 if i < 5 else 1
    row = i % 5
    x = Inches(0.55 + col * 6.3)
    y = Inches(1.75 + row * 0.95)
    circ = s.shapes.add_shape(9, x, y, Inches(0.42), Inches(0.42))
    circ.fill.solid()
    circ.fill.fore_color.rgb = BLUE
    circ.line.fill.background()
    circ.shadow.inherit = False
    tf = circ.text_frame
    tf.margin_left = tf.margin_right = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(i + 1)
    r.font.name = FONT
    r.font.size = Pt(13)
    r.font.bold = True
    r.font.color.rgb = WHITE
    textbox(s, st, x + Inches(0.55), y - Inches(0.02), Inches(5.4),
            Inches(0.8), size=12.5)

textbox(s, 'Опыт считается принятым только при статусе SUCCEEDED и '
           'подтверждённом достижении цели; иначе — повтор с меткой attempts.',
        Inches(0.55), Inches(6.7), Inches(12.2), Inches(0.4), size=12,
        italic=True, color=GREY)

# ===========================================================================
# 6. План
s = slide_new()
header(s, 'План эксперимента: полный факторный 5 × 5', num_=6)

table(s, [
    ['i', 'x₁, x₂ (код)', 'X₁ = max_vel_x, м/с', 'X₂ = max_vel_theta, рад/с'],
    ['1', '−1,0', '0,300', '0,500'],
    ['2', '−0,5', '0,475', '0,875'],
    ['3', '0,0', '0,650', '1,250'],
    ['4', '+0,5', '0,825', '1,625'],
    ['5', '+1,0', '1,000', '2,000'],
], Inches(0.55), Inches(1.6), Inches(6.4), Inches(2.7),
    col_ratios=[1.0, 2.0, 3.2, 3.2], size=12)

bullets(s, [
    'Кодирование: xᵢ = (Xᵢ − Xᵢ₀) / ΔXᵢ,  ΔX₁ = 0,35 м/с, ΔX₂ = 0,75 рад/с',
    'Полный факторный план: 25 комбинаций',
    'Повторностей: 10 (рандомизированные блоки)',
    'Всего опытов: N = 5 · 5 · 10 = 250',
    'n_min = (t·σ/ΔT̄)² = (2,26 · %s / 1,0)² ≈ %s → %d' % (
        ru(SIGMA_PLAN, 2), ru(N_MIN_CALC, 1), N_MIN),
    'Принято 10 повторностей: проверка однородности по Кохрену',
], Inches(7.25), Inches(1.65), Inches(5.6), Inches(3.2), size=13, gap=10)

table(s, [
    ['Критерий', 'Значение'],
    ['Факторов', '2'],
    ['Уровней на фактор', '5'],
    ['Комбинаций', '25'],
    ['Повторов', '10'],
    ['Всего опытов', '250'],
    ['Отклик', 'T, с (модельное время)'],
], Inches(0.55), Inches(4.55), Inches(6.4), Inches(2.4),
    col_ratios=[3.2, 3.2], size=12, align_center=False)

# ===========================================================================
# 7. Видео
s = slide_new()
header(s, 'Видеозапись эксперимента', 'Один опыт: X₁ = 0,65 м/с, X₂ = 1,25 рад/с', 7)

if VID.exists():
    poster = str(POSTER) if POSTER.exists() else None
    vh = Inches(4.5)
    vw = int(vh * VIDEO_ASPECT)
    s.shapes.add_movie(str(VID), int((W - vw) / 2), Inches(1.72), vw, vh,
                       poster_frame_image=poster, mime_type='video/mp4')
else:
    box = s.shapes.add_shape(1, Inches(1.1), Inches(1.75), Inches(11.1), Inches(4.4))
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor(0xE8, 0xEE, 0xF6)
    box.line.color.rgb = BLUE
    box.shadow.inherit = False
    textbox(s, 'Видео будет вставлено при сборке\n'
               'docs/video/experiment_30s.mp4',
            Inches(1.1), Inches(3.5), Inches(11.1), Inches(0.9), size=16,
            align=PP_ALIGN.CENTER, color=GREY)

textbox(s, 'На видео: робот стартует из левого нижнего угла арены, обнаруживает '
           'неизвестные препятствия лидаром, перестраивает глобальный маршрут '
           'и достигает цели. Справа — карта затрат и планируемая траектория.',
        Inches(1.1), Inches(6.35), Inches(11.1), Inches(0.7), size=12.5,
        italic=True, color=GREY)

# ===========================================================================
# 8. Главные эффекты
s = slide_new()
header(s, 'Результаты: главные эффекты',
       f'Принято опытов: {num("n_valid", "{:.0f}")} '
       f'из {num("n_planned", "{:.0f}")}', 8)
picture(s, FIG / 'fig1_main_effects.png', Inches(0.5), Inches(1.5), Inches(12.3),
        Inches(4.9))
textbox(s, f'Лучшая комбинация: X₁ = {ru(best.get("max_vel_x", 0), 3)} м/с, '
           f'X₂ = {ru(best.get("max_vel_theta", 0), 3)} рад/с, '
           f'T̄ = {ru(best.get("T_mean_s", 0), 2)} с.  ' + effect_note(),
        Inches(0.5), Inches(6.45), Inches(12.3), Inches(0.7), size=12,
        color=GREY)

# ===========================================================================
# 9. Поверхность и взаимодействие
s = slide_new()
header(s, 'Поверхность отклика и взаимодействие факторов', num_=9)
picture(s, FIG / 'fig2_response_surface.png', Inches(0.35), Inches(1.45),
        Inches(6.3), Inches(4.9))
picture(s, FIG / 'fig3_interaction.png', Inches(6.75), Inches(1.45),
        Inches(6.3), Inches(4.9))
textbox(s, f'Стационарная точка квадратичной модели: X₁* = '
           f'{ru(opt.get("max_vel_x", 0), 3)} м/с, X₂* = '
           f'{ru(opt.get("max_vel_theta", 0), 3)} рад/с, T* = '
           f'{ru(opt.get("T_s", 0), 2)} с ({opt.get("kind", "—")}). '
           + inside_note(),
        Inches(0.45), Inches(6.5), Inches(12.4), Inches(0.6), size=12,
        color=GREY)

# ===========================================================================
# 10. Статистический анализ
s = slide_new()
header(s, 'Статистический анализ', 'Кохрен → МНК → Стьюдент → Фишер', 10)

table(s, [
    ['Проверка', 'Статистика', 'Критическое', 'Вывод'],
    ['Кохрен (однородность дисперсий)',
     f'G = {ru_num("cochran_G", 4)}',
     f'{ru_num("cochran_G_crit", 4)}',
     cochran_txt()],
    ['Фишер, квадратичная модель',
     f'F = {ru_num("fisher_F", 2)}',
     f'{ru_num("fisher_F_crit", 2)}',
     verdict('fisher_F', 'adequate')],
    ['Фишер, кубическая модель',
     f'F = {ru_num("fisher_F_cubic", 2)}',
     f'{ru_num("fisher_F_cubic_crit", 2)}',
     verdict('fisher_F_cubic', 'cubic_adequate')],
    ['Фишер, модель ln T',
     f'F = {ru_num("fisher_F_ln", 2)}',
     f'{ru_num("fisher_F_ln_crit", 2)}',
     verdict('fisher_F_ln', 'ln_adequate')],
], Inches(0.55), Inches(1.6), Inches(12.2), Inches(2.5),
    col_ratios=[4.2, 2.6, 2.6, 2.8], size=12, align_center=False)

names = [('b₀', 'b0'), ('b₁ (x₁)', 'b1'), ('b₂ (x₂)', 'b2'),
         ('b₁₁ (x₁²)', 'b11'), ('b₁₂ (x₁·x₂)', 'b12'), ('b₂₂ (x₂²)', 'b22')]
rows = [['Коэффициент', 'Оценка b, с', 'p-значение', 'Значим при α = 0,05']]
for label, key in names:
    pv = pval.get(key)
    b = coef.get(key)
    if b is not None and isinstance(b, float) and b != b:
        b = None
    rows.append([label,
                 '—' if b is None else ('+' if b >= 0 else '−') + ru(abs(b), 4),
                 ('—' if pv is None else f'{pv:.3g}'.replace('.', ',')),
                 '—' if pv is None else ('да' if pv < 0.05 else 'нет')])
table(s, rows, Inches(0.55), Inches(4.3), Inches(12.2), Inches(2.5),
      col_ratios=[3.2, 3.0, 3.0, 3.0], size=12)
textbox(s, f'R² = {ru_num("R2", 4)},  R²_adj = {ru_num("R2_adj", 4)},  '
           f'остаточное СКО s = {ru_num("s_residual_s", 2)} с',
        Inches(0.55), Inches(6.85), Inches(12.2), Inches(0.35), size=12,
        color=GREY)

# ===========================================================================
# 11. Корреляция
s = slide_new()
header(s, 'Корреляционный анализ',
       'Пирсон и Кендалл по средним значениям '
       f'({SER["K"] if SER else 0} комбинаций)', 11)

rows = [['Пара', 'r (Пирсон)', 'p', 'τ (Кендалл)', 'p_τ']]
for label, d in corr.items():
    # Минус — типографский (U+2212), как в остальном тексте; в p-значениях
    # он же встречается в показателе степени, поэтому там замена не нужна.
    rows.append([label, f'{d["r"]:+.3f}'.replace('.', ',').replace('-', '−'),
                 f'{d["p"]:.3g}'.replace('.', ','),
                 f'{d["tau"]:+.3f}'.replace('.', ',').replace('-', '−'),
                 f'{d["p_tau"]:.3g}'.replace('.', ',')])
table(s, rows, Inches(0.55), Inches(1.7), Inches(7.4), Inches(3.6),
      col_ratios=[4.0, 2.0, 2.0, 2.0, 2.0], size=11, align_center=False)

r_orth = (corr.get('x₁ — x₂ (ортогональность плана)') or {}).get('r', 0.0)
r_x1sq = (corr.get('x₁² — T̄') or {})
r_x12 = (corr.get('x₁·x₂ — T̄') or {})
if abs(r_orth) < 1e-6:
    orth_txt = 'r(x₁, x₂) = 0 — план ортогонален, эффекты оцениваются независимо'
else:
    orth_txt = f'r(x₁, x₂) = {ru(r_orth, 3)} — есть корреляция факторов'
bullets(s, [
    orth_txt,
    'Кендалл устойчивее Пирсона при нелинейном отклике',
    ('Значимая корреляция с x₁² подтверждает квадратичный эффект'
     if (r_x1sq.get('p') or 1) < 0.05 else
     'Корреляция с x₁² незначима'),
    ('Взаимодействие x₁·x₂ значимо → оптимум по v зависит от ω'
     if (r_x12.get('p') or 1) < 0.05 else
     'Взаимодействие x₁·x₂ незначимо'),
], Inches(8.25), Inches(1.75), Inches(4.6), Inches(3.4), size=12.5, gap=9)

textbox(s, 'Нормировка: кодированные переменные — это MinMax-преобразование '
           'области варьирования в отрезок [−1; +1], отдельная нормировка '
           'данных не требуется.',
        Inches(0.55), Inches(5.5), Inches(12.2), Inches(0.6), size=12,
        italic=True, color=GREY)

# ===========================================================================
# 12. Выводы
s = slide_new()
header(s, 'Выводы', num_=12)

concl = [
    hypothesis_line(),
    optimum_line(),
    interaction_line(),
    recommendation_line(),
    model_line(),
]
bullets(s, concl, Inches(0.55), Inches(1.5), Inches(12.2), Inches(4.4),
        size=14, gap=14)

# ===========================================================================
# 13. Репозиторий и распределение работ
s = slide_new()
header(s, 'Репозиторий и распределение работ', num_=13)

textbox(s, 'Ссылка на репозиторий', Inches(0.55), Inches(1.5), Inches(6.0),
        Inches(0.4), size=16, bold=True, color=BLUE)
textbox(s, 'github.com/liu18534797916-del/design-of-experiments-course\n'
           'ветка: hw5_liu_shuaishuai  (fork)',
        Inches(0.55), Inches(2.0), Inches(6.2), Inches(0.9), size=12.5)
textbox(s, 'Содержимое ветки:\n'
           'experiment_package/ — ROS 2 пакет\n'
           'results/ — сводные CSV серии\n'
           'deliverables/ — HW5.M2.2026.2.docx / .ipynb / .pptx\n'
           'docs/ — скрипты сборки, рисунки, видео',
        Inches(0.55), Inches(3.1), Inches(6.0), Inches(2.0), size=12.5,
        color=RGBColor(0x20, 0x20, 0x20))

table(s, [
    ['Этап', 'Исполнитель'],
    ['Планирование эксперимента', 'Лю Шуайшуай'],
    ['Разработка ROS 2 пакета', 'Лю Шуайшуай'],
    ['Проведение %s опытов' % num('n_planned', '{:.0f}'), 'Лю Шуайшуай'],
    ['Анализ данных и ноутбук', 'Лю Шуайшуай'],
    ['Отчёт и презентация', 'Лю Шуайшуай'],
], Inches(6.9), Inches(1.55), Inches(5.9), Inches(2.9),
    col_ratios=[4.4, 3.0], size=12, align_center=False)

textbox(s, 'Работа выполнена индивидуально: все этапы — от планирования до '
           'анализа — выполнены одним автором.',
        Inches(6.9), Inches(4.7), Inches(5.9), Inches(0.7), size=12,
        italic=True, color=GREY)

textbox(s, 'Воспроизведение: source /opt/ros/jazzy/setup.bash  →  '
           'colcon build --packages-select experiment_package  →  '
           'ros2 launch experiment_package experiment.launch.py',
        Inches(0.55), Inches(6.4), Inches(12.2), Inches(0.6), size=11,
        color=GREY)

prs.save(str(OUT))
print('сохранено:', OUT)
print('слайдов:', len(prs.slides._sldIdLst))
