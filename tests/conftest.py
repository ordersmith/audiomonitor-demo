"""Фикстуры pytest: временный корень программы через AM_ROOT."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Тесты импортируют пакет из корня репозитория.
КОРЕНЬ_РЕПОЗИТОРИЯ = Path(__file__).resolve().parents[1]
if str(КОРЕНЬ_РЕПОЗИТОРИЯ) not in sys.path:
    sys.path.insert(0, str(КОРЕНЬ_РЕПОЗИТОРИЯ))


@pytest.fixture()
def корень(tmp_path: Path, monkeypatch) -> Path:
    """Чистый временный корень программы; AM_ROOT указывает на него."""
    monkeypatch.setenv("AM_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture()
def настройки(корень):
    from am.core.settings import загрузить

    return загрузить(корень)


def выполнить_этапы(корень, период, окно, этапы, настройки=None):
    """Выполнить функции этапов последовательно в процессе теста.

    этапы — список пар «модуль.функция» в порядке выполнения.
    """
    import importlib

    from am.core.settings import загрузить as _загрузить
    from am.core.stage import Контекст

    настройки = настройки or _загрузить(корень)
    папка = корень / "этапы" / "тест" / период.метка
    для_пар = этапы
    for модуль_функция in для_пар:
        имя_модуля, имя_функции = модуль_функция.rsplit(".", 1)
        контекст = Контекст(
            период=период,
            окно=окно,
            настройки=настройки,
            корень=корень,
            папка_прогона=папка,
            имя_этапа=имя_функции,
            очередь=None,
        )
        функция = getattr(importlib.import_module(имя_модуля), имя_функции)
        функция(контекст)
    return папка
