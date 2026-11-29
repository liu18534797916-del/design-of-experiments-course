"""Вспомогательные функции: CSV и мелкие утилиты."""
import csv
import os


def init_csv(path, fieldnames):
    """Создать CSV с заголовком, если файла ещё нет."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if not os.path.exists(path):
        with open(path, 'w', newline='', encoding='utf-8') as f:
            csv.DictWriter(f, fieldnames=fieldnames).writeheader()


def append_csv(path, row, fieldnames):
    """Дописать одну строку результата."""
    with open(path, 'a', newline='', encoding='utf-8') as f:
        csv.DictWriter(f, fieldnames=fieldnames).writerow(row)


def read_csv(path):
    """Прочитать CSV в список словарей (пустой список, если файла нет)."""
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def done_keys(path, key_fields):
    """Множество ключей уже выполненных опытов (для докатки после сбоя)."""
    return {tuple(row[k] for k in key_fields) for row in read_csv(path)}
