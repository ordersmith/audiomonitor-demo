"""Пути: корень программы, папка прогона, короткие пути этапов."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

ПОБОЧНАЯ_ПАПКА = "от_программы %d.%m %H-%M"
ДОПУСТИМЫЕ_ПРИСТАВКИ = ("таблицы/", "снимки/", "выдача/")


def корень_программы() -> Path:
    """Корень программы: папка с pyproject.toml; переменная AM_ROOT переопределяет."""
    если_нет = os.environ.get("AM_ROOT")
    if если_нет:
        return Path(если_нет).resolve()
    return Path(__file__).resolve().parents[2]


def путь_настроек() -> Path:
    return корень_программы() / "settings.toml"


def папка_прогона(корень: Path, сценарий: str, метка: str) -> Path:
    return корень / "этапы" / сценарий / метка


def проверить_короткий(короткий: str) -> str:
    """Короткий путь обязан начинаться с разрешённой приставки."""
    if not any(короткий.startswith(приставка) for приставка in ДОПУСТИМЫЕ_ПРИСТАВКИ):
        raise ValueError(
            f"Путь «{короткий}» должен начинаться с одной из приставок: "
            + ", ".join(ДОПУСТИМЫЕ_ПРИСТАВКИ)
        )
    return короткий


def побочная_папка(сейчас: dt.datetime | None = None) -> str:
    """Имя побочной папки выдачи с меткой времени."""
    если_нет = сейчас or dt.datetime.now()
    return если_нет.strftime(ПОБОЧНАЯ_ПАПКА)


def показать(путь, корень: Path | None = None) -> str:
    """Путь для экрана и публичных текстов: от корня программы, если внутри него."""
    путь = Path(путь)
    база = Path(корень) if корень is not None else корень_программы()
    try:
        return путь.resolve().relative_to(база.resolve()).as_posix()
    except (ValueError, OSError):
        return str(путь)
