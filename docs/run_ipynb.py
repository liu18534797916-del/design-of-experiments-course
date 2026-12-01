#!/usr/bin/env python3
"""Выполнить ноутбук без nbconvert (его в системе нет).

nbclient запускает ядро python3 и пишет результаты обратно в тот же файл,
поэтому ноутбук после прогона содержит и код, и вывод, и графики.

    /usr/bin/python3 docs/run_ipynb.py [--in-place]
"""
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

NB = Path('/home/shuai/桌面/hw5_ws/HW5.M2.2026.2.ipynb')


def main():
    nb = nbformat.read(str(NB), as_version=4)
    client = NotebookClient(nb, timeout=1800, kernel_name='python3',
                            allow_errors=True,
                            resources={'metadata': {'path': str(NB.parent)}})
    client.execute()
    nbformat.write(nb, str(NB))

    errors = []
    for i, cell in enumerate(nb.cells):
        if cell.cell_type != 'code':
            continue
        for out in cell.get('outputs', []):
            if out.get('output_type') == 'error':
                errors.append((i, out.get('ename'), out.get('evalue')))
    print(f'ячеек: {len(nb.cells)}, ошибок: {len(errors)}')
    for i, ename, evalue in errors:
        print(f'  cell {i}: {ename}: {evalue}')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
