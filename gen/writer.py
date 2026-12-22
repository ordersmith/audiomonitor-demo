"""Детерминированная запись набора генератора и сводка по файлам."""

from __future__ import annotations

import datetime as dt
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from . import tables

_СВОЙСТВА = {
    "created": dt.datetime(1980, 1, 1),
    "modified": dt.datetime(1980, 1, 1),
}

# Метаданные записей архива xlsx (дата, система-создатель, атрибуты файла) и
# переводы строк текстовых частей фиксированы, чтобы файл не зависел от системы,
# на которой записан: текстовые части пишутся в текстовом режиме, и переводы
# строк в них зависят от системы записи.
_ДАТА_АРХИВА = (1980, 1, 31, 0, 0, 0)
_АТРИБУТЫ_ФАЙЛА = 0o100666 << 16  # обычный файл с правами 666


def _нормализовать_запись(имя: str, данные: bytes) -> bytes:
    """Переводы строк текстовой части архива привести к CRLF.

    XML-части xlsxwriter пишет в текстовом режиме: на Windows переводы строк
    расширяются до CRLF, на других системах остаются LF. Одинокие LF становятся
    CRLF, существующие CRLF не удваиваются; прочие части возвращаются
    без изменений. Функция идемпотентна.
    """
    if not имя.endswith((".xml", ".rels")):
        return данные
    return данные.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def _записать_xlsx(листы: dict[str, pd.DataFrame], цель: Path) -> None:
    """XlsxWriter с фиксированными свойствами документа и метаданными архива.

    Свойства документа (created/modified) — 1980-01-01. После записи у каждой
    записи архива фиксируются дата, система-создатель и атрибуты, а переводы
    строк текстовых частей приводятся к CRLF: без этого файлы выходят разными
    байт-в-байт в зависимости от системы записи. Порядок записей и сжатие
    deflate сохраняются прежними.
    """
    с_писателем = pd.ExcelWriter(цель, engine="xlsxwriter")
    for имя, таблица in листы.items():
        таблица.to_excel(с_писателем, sheet_name=имя, index=False)
    книга = с_писателем.book
    книга.set_properties(_СВОЙСТВА)
    с_писателем.close()
    _привести_метаданные(цель)


def _привести_метаданные(цель: Path) -> None:
    """Переписать архив xlsx с фиксированными метаданными и переводами строк."""
    with zipfile.ZipFile(цель) as источник:
        записи = [(инфо, источник.read(инфо)) for инфо in источник.infolist()]
    with zipfile.ZipFile(цель, "w", compression=zipfile.ZIP_DEFLATED) as архив:
        for инфо, данные in записи:
            инфо.date_time = _ДАТА_АРХИВА
            инфо.create_system = 0
            инфо.external_attr = _АТРИБУТЫ_ФАЙЛА
            инфо.compress_type = zipfile.ZIP_DEFLATED
            архив.writestr(инфо, _нормализовать_запись(инфо.filename, данные))


def записать_xlsx(листы: dict[str, pd.DataFrame], цель: Path) -> None:
    _записать_xlsx(листы, цель)


def записать_parquet(таблица: pd.DataFrame, цель: Path) -> None:
    таблица.to_parquet(цель, compression="zstd", index=False)


def собер_набор(
    seed: int = 42,
    метка: str = "2026-10",
    месяцы: int = 3,
    число_звонков: int | None = None,
) -> dict[str, object]:
    """Полный набор в памяти: путь относительно папки набора -> таблица/листы.

    Порядок фиксированный: справочники, звонки по месяцам от старого к новому,
    записи, чек-листы, охват.
    """
    from am.core.period import разобрать, окно_тренда

    период = разобрать(метка)
    окно = окно_тренда(период, месяцы)
    справочники_филиалов = tables.филиалы(seed)
    справочники_операторов = tables.операторы(seed)
    звонки_все = []
    стартовый_id = 1
    for месяц_метка in окно:
        таблица_звонков = tables.звонки(
            seed, месяц_метка, число=число_звонков,
            таблица_операторов=справочники_операторов,
            стартовый_id=стартовый_id,
        )
        if not таблица_звонков.empty:
            стартовый_id = int(таблица_звонков["id"].max()) + 1
        звонки_все.append(таблица_звонков)
    звонки_таблица = pd.concat(звонки_все, ignore_index=True)
    записи_таблица = tables.записи(seed, звонки_таблица)
    чек_v1, чек_v2 = tables.чек_листы(seed, звонки_таблица, окно)
    чек_все = pd.concat(
        [чек_v1.assign(версия="v1"), чек_v2.assign(версия="v2")], ignore_index=True
    )
    набор: dict[str, object] = {
        "справочники/филиалы.xlsx": {"Филиалы": справочники_филиалов},
        "справочники/операторы.xlsx": {"Операторы": справочники_операторов},
        "input/чек_листы/анкета_v1.parquet": чек_v1,
        "input/чек_листы/анкета_v2.parquet": чек_v2,
        "input/записи/записи.parquet": записи_таблица,
    }
    для_месяца = окно
    for месяц_метка in для_месяца:
        часть = звонки_таблица[
            звонки_таблица["datetime"].dt.to_period("M").astype(str) == месяц_метка
        ]
        набор[f"input/звонки/{месяц_метка}/звонки.parquet"] = часть
    для_метки = окно
    for месяц_метка in для_метки:
        для_файлов = tables.охват(seed, звонки_таблица, чек_все, месяц_метка)
        for имя, таблица_охвата, сводка in для_файлов:
            набор[f"input/охват/{имя}"] = {"Охват": таблица_охвата, "Сводка": сводка}
    return набор


def _записать_элемент(цель: Path, элемент) -> None:
    if isinstance(элемент, pd.DataFrame):
        записать_parquet(элемент, цель)
    else:
        записать_xlsx(элемент, цель)


def записать_набор(
    набор: dict[str, object],
    корень: Path,
) -> list[tuple[str, int, int]]:
    """Записать набор атомарно: сначала временная папка, затем замена целиком.

    При сбое прежний набор остаётся как был.
    """
    корень = Path(корень)
    корень.parent.mkdir(parents=True, exist_ok=True)
    временная = Path(tempfile.mkdtemp(dir=корень.parent, prefix=корень.name + ".", suffix=".tmp"))
    итог: list[tuple[str, int, int]] = []
    try:
        для_имён = sorted(набор)
        for имя in для_имён:
            цель = временная / имя
            цель.parent.mkdir(parents=True, exist_ok=True)
            _записать_элемент(цель, набор[имя])
            итог.append((имя, _число_строк(набор[имя]), цель.stat().st_size))
        прежняя = None
        если_есть = корень.exists()
        if если_есть:
            прежняя = Path(
                tempfile.mkdtemp(dir=корень.parent, prefix=корень.name + ".старая.", suffix=".tmp")
            )
            os.rename(корень, прежняя / "содержимое")
        try:
            os.rename(временная, корень)
            временная = None
        finally:
            if прежняя is not None:
                shutil.rmtree(прежняя, ignore_errors=True)
    finally:
        if временная is not None and временная.exists():
            shutil.rmtree(временная, ignore_errors=True)
    return итог


def _число_строк(элемент) -> int:
    если_фрейм = isinstance(элемент, pd.DataFrame)
    if если_фрейм:
        return len(элемент)
    return sum(len(таблица) for таблица in элемент.values())


def сводка(корень: Path, итог: list[tuple[str, int, int]] | None = None) -> str:
    """Таблица «файл, строк, байт» по свеже записанному или лежащему набору."""
    строки = []
    если_итог = итог
    if если_итог:
        для_элементов = итог
    else:
        для_элементов = []
        корень = Path(корень)
        for путь in sorted(корень.rglob("*")):
            if путь.is_file():
                строки_таблицы = 0
                если_parquet = путь.suffix == ".parquet"
                если_пар = если_parquet
                if если_пар:
                    import pandas as pd

                    строки_таблицы = len(pd.read_parquet(путь, columns=[]))
                elif путь.suffix == ".xlsx":
                    import openpyxl

                    книга = openpyxl.load_workbook(путь, read_only=True)
                    строки_таблицы = sum(лист.max_row - 1 for лист in книга.worksheets)
                    книга.close()
                для_элементов.append((путь.relative_to(корень).as_posix(), строки_таблицы, путь.stat().st_size))
    заголовок = f"{'файл':<55} {'строк':>8} {'байт':>9}"
    линии = [заголовок, "-" * len(заголовок)]
    для_строк = для_элементов
    for имя, строк, байт in для_строк:
        линии.append(f"{имя:<55} {строк:>8} {байт:>9}")
    return "\n".join(линии)


