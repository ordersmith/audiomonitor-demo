"""Атомарная запись файлов и папок, замена наборов, parquet/text/json-помощники."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from .errors import ФайлОткрыт, ПонятнаяОшибка

_РАСШИРЕНИЯ_ТЕКСТА = {".md", ".txt", ".csv", ".json"}


def _занят(ошибка: OSError) -> bool:
    код = getattr(ошибка, "errno", None)
    win = getattr(ошибка, "winerror", None)
    # 13 — доступ запрещён, 32 — файл используется другим процессом.
    return код == 13 or win in (5, 32)


def атомарно(цель: Path, писатель: Callable[[Path], None]) -> None:
    """Записать файл во временное имя рядом и переименовать в конце.

    Если писатель ничего не записал — ошибка. Временный файл удаляется всегда.
    Занятая целью программа даёт понятную ошибку.
    """
    цель = Path(цель)
    цель.parent.mkdir(parents=True, exist_ok=True)
    временный = None
    try:
        дескриптор, имя = tempfile.mkstemp(
            dir=цель.parent, prefix=цель.name + ".", suffix=".tmp"
        )
        os.close(дескриптор)
        временный = Path(имя)
        писатель(временный)
        if not временный.exists() or временный.stat().st_size == 0:
            raise ПонятнаяОшибка(
                f"Запись «{цель.name}» не создала файл",
                "проверьте функцию этапа; это внутренняя ошибка конвейера",
            )
        os.replace(временный, цель)
        временный = None
    except PermissionError as ошибка:
        if _занят(ошибка):
            raise ФайлОткрыт(цель) from None
        raise
    except OSError as ошибка:
        if _занят(ошибка):
            raise ФайлОткрыт(цель) from None
        raise
    finally:
        if временный is not None and временный.exists():
            with contextlib.suppress(OSError):
                временный.unlink()


@contextlib.contextmanager
def временная_папка_рядом(цель: Path):
    """Временная папка рядом с целью; удаляется при выходе, если ещё жива."""
    цель = Path(цель)
    цель.parent.mkdir(parents=True, exist_ok=True)
    временная = Path(tempfile.mkdtemp(dir=цель.parent, prefix=цель.name + ".", suffix=".tmp"))
    try:
        yield временная
    finally:
        with contextlib.suppress(OSError):
            shutil.rmtree(временная, ignore_errors=True)


def папка_атомарно(цель: Path, сборка: Callable[[Path], None]) -> None:
    """Собрать папку во временной и поставить целиком; прежняя остаётся при сбое."""
    цель = Path(цель)
    with временная_папка_рядом(цель) as временная:
        сборка(временная)
        прежняя = None
        держатель = None
        заменено = False
        try:
            if цель.exists():
                держатель = Path(
                    tempfile.mkdtemp(dir=цель.parent, prefix=цель.name + ".старая.", suffix=".tmp")
                )
                прежняя = держатель / "содержимое"
                os.rename(цель, прежняя)
            os.rename(временная, цель)
            заменено = True
        except OSError as ошибка:
            if прежняя is not None and прежняя.exists() and not цель.exists():
                os.rename(прежняя, цель)
            if _занят(ошибка):
                raise ФайлОткрыт(цель) from None
            raise
        finally:
            if держатель is not None and (заменено or not прежняя.exists()):
                shutil.rmtree(держатель, ignore_errors=True)


def заменить_файлы(папка: Path, новые: dict[str, Path], маски: tuple[str, ...] = ("*",)) -> None:
    """Заменить набор файлов: новые кладутся разом, старые по маскам убираются.

    Прочие файлы (не подходящие под маски) не трогаются.
    """
    папка = Path(папка)
    папка.mkdir(parents=True, exist_ok=True)
    for имя, источник in новые.items():
        shutil.copyfile(источник, папка / имя)
    import fnmatch

    имена_новых = set(новые)
    for маска in маски:
        for файл in папка.iterdir():
            if (
                файл.name not in имена_новых
                and файл.is_file()
                and fnmatch.fnmatch(файл.name, маска)
            ):
                файл.unlink()


def записать_parquet(таблица: pd.DataFrame, цель: Path) -> None:
    """Parquet со сжатием zstd и без индекса; кириллица в столбцах сохраняется."""

    def писать(временный: Path) -> None:
        таблица.to_parquet(временный, compression="zstd", index=False)

    атомарно(Path(цель), писать)


def читать_parquet(путь: Path) -> pd.DataFrame:
    return pd.read_parquet(Path(путь))


def записать_текст(текст: str, цель: Path) -> None:
    """Текст пишется как есть: переводы строк не переводятся."""
    атомарно(
        Path(цель),
        lambda временный: Path(временный).write_text(текст, encoding="utf-8", newline=""),
    )


def записать_json(данные, цель: Path) -> None:
    текст = json.dumps(данные, ensure_ascii=False, indent=2, default=str)

    def писать(временный: Path) -> None:
        Path(временный).write_text(текст + "\n", encoding="utf-8")

    атомарно(Path(цель), писать)


def читать_json(путь: Path):
    return json.loads(Path(путь).read_text(encoding="utf-8"))
