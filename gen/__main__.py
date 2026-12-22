"""CLI генератора: python -m gen [--период ГГГГ-ММ] [--месяцы N] [--seed N]
[--выход ПАПКА] [--сводка].

Умолчания: период — прошлый календарный месяц, месяцы 3, seed 42, выход data.
"""

from __future__ import annotations

import argparse
import sys

from am.core.period import найти_существующие, по_умолчанию, разобрать


def _парсер() -> argparse.ArgumentParser:
    парсер = argparse.ArgumentParser(
        prog="gen", description="Генератор демонстрационного набора данных"
    )
    парсер.add_argument("--период", help="последний месяц набора, ГГГГ-ММ")
    парсер.add_argument("--месяцы", type=int, default=3, help="сколько месяцев в наборе")
    парсер.add_argument("--seed", type=int, default=42)
    парсер.add_argument("--выход", default="data", help="папка набора")
    парсер.add_argument("--сводка", action="store_true", help="печатать таблицу файлов")
    парсер.add_argument("--число-звонков", type=int, default=None,
                        help=argparse.SUPPRESS)
    return парсер


def _на_utf8() -> None:
    """Русский вывод генератора работает без PYTHONIOENCODING."""
    для_потоков = (sys.stdout, sys.stderr)
    for поток in для_потоков:
        if getattr(поток, "reconfigure", None):
            try:
                поток.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass


def main(аргументы: list[str] | None = None) -> int:
    from pathlib import Path

    import pandas  # noqa: F401 — прокладка загрузки до heavy-импортов

    from .writer import записать_набор, сводка, собер_набор

    _на_utf8()
    parsed = _парсер().parse_args(аргументы)
    if parsed.период:
        try:
            период = разобрать(parsed.период)
        except ValueError as ошибка:
            print(str(ошибка), file=sys.stderr)
            return 1
    else:
        период = по_умолчанию()
    if parsed.месяцы < 1:
        print("--месяцы: должно быть не меньше 1", file=sys.stderr)
        return 1
    выход = Path(parsed.выход)
    если_сводка_без_генерации = parsed.сводка and parsed.период is None
    if parsed.сводка and parsed.период is None:
        # сводка по уже лежащему набору
        if not выход.exists():
            print(f"Папки «{выход}» нет — сначала сгенерируйте набор", file=sys.stderr)
            return 1
        print(сводка(выход))
        return 0
    набор = собер_набор(
        seed=parsed.seed,
        метка=период.метка,
        месяцы=parsed.месяцы,
        число_звонков=parsed.число_звонков,
    )
    итог = записать_набор(набор, выход)
    print(f"Набор записан: {выход} ({период.метка}, месяцев: {parsed.месяцы}, seed: {parsed.seed})")
    if parsed.сводка:
        print(сводка(выход, итог))
    return 0


if __name__ == "__main__":
    sys.exit(main())
