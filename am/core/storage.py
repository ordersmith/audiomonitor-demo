"""Хранение: чистка временного, снимков и таблиц старых прогонов."""

from __future__ import annotations

import shutil
from pathlib import Path

from .errors import ПонятнаяОшибка
from .period import Период, разобрать


def _папки_прогонов(корень: Path, сценарий: str) -> list[tuple[Период, Path]]:
    база = Path(корень) / "этапы" / сценарий
    результат = []
    if not база.is_dir():
        return результат
    for папка in база.iterdir():
        if not папка.is_dir() or папка.name == "блокировка.lock":
            continue
        try:
            результат.append((разобрать(папка.name), папка))
        except ValueError:
            continue
    return результат


def _убрать_временное(папка: Path) -> None:
    if not папка.is_dir():
        return
    for файл in папка.rglob("*"):
        if файл.name.endswith(".tmp") or файл.name.startswith("~$"):
            if файл.is_file():
                файл.unlink(missing_ok=True)
            elif файл.is_dir():
                shutil.rmtree(файл, ignore_errors=True)


def перед_прогоном(корень: Path, сценарий: str, метка: str, настройки) -> None:
    """Чистка временного и старых снимков в начале прогона.

    Журналы, сводные, манифесты и реестры выдачи не удаляются никогда.
    """
    предел = int(настройки.получить("хранение.снимки_месяцев"))
    текущий = разобрать(метка)
    for период, папка in _папки_прогонов(корень, сценарий):
        _убрать_временное(папка)
        if папка.name == метка:
            continue
        if текущий.разница_месяцев(период) > предел:
            снимки = папка / "снимки"
            if снимки.is_dir():
                shutil.rmtree(снимки, ignore_errors=True)


def после_успеха(корень: Path, сценарий: str, настройки) -> None:
    """Промежуточные таблицы остаются только у последних N прогонов.

    Манифесты снимков и реестры выдачи не удаляются никогда.
    """
    предел = int(настройки.получить("хранение.этапы_прогонов"))
    прогоны = sorted(_папки_прогонов(корень, сценарий), key=lambda пара: пара[1].name)
    старые = прогоны[:-предел] if предел > 0 else прогоны
    несгораемое = {"снимки.json", "выдача_реестр.json"}
    for _период, папка in старые:
        таблицы = папка / "таблицы"
        if not таблицы.is_dir():
            continue
        for файл in sorted(таблицы.rglob("*"), reverse=True):
            if файл.is_file() and файл.name not in несгораемое:
                файл.unlink(missing_ok=True)
        for папка_вниз in sorted(
            (п for п in таблицы.rglob("*") if п.is_dir()), reverse=True
        ):
            try:
                папка_вниз.rmdir()
            except OSError:
                pass
