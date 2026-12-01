#!/usr/bin/env python3
"""Геометрическая проверка PPTX: выход фигур за кадр и переполнение текста.

LibreOffice Impress в этой системе не установлен, поэтому конвертировать
слайды в PNG нельзя. Вместо этого проверяем то, что видно и без рендера:
границы фигур, наложение таблиц на нижнюю границу, примерное число строк
текста в рамке при заданном кегле.

    /home/shuai/桌面/.venv_pptx/bin/python docs/check_pptx.py
"""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

PPTX = Path('/home/shuai/桌面/hw5_ws/HW5.M2.2026.2.pptx')
EMU_CM = 360000
# Средняя ширина знака Times New Roman ~0.48 em, высота строки ~1.22 em.
CHAR_W = 0.48
LINE_H = 1.22


def text_lines(tf, width_cm):
    """Оценка числа строк, которое займёт текст в рамке данной ширины."""
    total = 0
    for p in tf.paragraphs:
        text = ''.join(r.text for r in p.runs)
        if not text:
            total += 1
            continue
        size = None
        for r in p.runs:
            if r.font.size is not None:
                size = r.font.size.pt
                break
        size = size or 18.0
        # ширина одного знака в см
        cw = size * CHAR_W * 0.03528
        per_line = max(int(width_cm / cw), 1)
        total += max(1, -(-len(text) // per_line))
    return total


def main():
    prs = Presentation(str(PPTX))
    sw, sh = prs.slide_width, prs.slide_height
    print(f'слайдов: {len(prs.slides._sldIdLst)}, '
          f'кадр {sw / EMU_CM:.2f} x {sh / EMU_CM:.2f} см')
    bad = 0
    for i, slide in enumerate(prs.slides, start=1):
        for shp in slide.shapes:
            name = shp.shape_type
            if shp.left is None or shp.top is None:
                continue
            l, t = shp.left, shp.top
            w = shp.width or 0
            h = shp.height or 0
            if l < -1000 or t < -1000 or l + w > sw + 1000 or t + h > sh + 1000:
                print(f'  [!] слайд {i}: {name} выходит за кадр: '
                      f'L={l / EMU_CM:.1f} T={t / EMU_CM:.1f} '
                      f'R={(l + w) / EMU_CM:.1f} B={(t + h) / EMU_CM:.1f} см')
                bad += 1
            if not shp.has_text_frame:
                continue
            tf = shp.text_frame
            if not tf.text.strip():
                continue
            need = text_lines(tf, w / EMU_CM)
            size = 18.0
            for p in tf.paragraphs:
                for r in p.runs:
                    if r.font.size is not None:
                        size = r.font.size.pt
                        break
                break
            have_cm = h / EMU_CM
            need_cm = need * size * LINE_H * 0.03528
            if need_cm > have_cm + 0.25:
                print(f'  [?] слайд {i}: текст {need} стр. ~{need_cm:.1f} см '
                      f'в рамке {have_cm:.1f} см ({size:.0f} pt)')
                bad += 1
    print('OK' if not bad else f'предупреждений: {bad}')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
