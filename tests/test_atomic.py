"""Тесты атомарной записи файлов и папок."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from am.core.errors import ФайлОткрыт, ПонятнаяОшибка
from am.core.io import (
    атомарно,
    временная_папка_рядом,
    заменить_файлы,
    записать_json,
    записать_parquet,
    записать_текст,
    папка_атомарно,
    читать_json,
    читать_parquet,
)


def test_сбой_записи_не_оставляет_битый_файл(tmp_path):
    цель = tmp_path / "цель.txt"

    def плохой_писатель(временный):
        Path(временный).write_text("половина", encoding="utf-8")
        raise RuntimeError("сбой посреди записи")

    with pytest.raises(RuntimeError):
        атомарно(цель, плохой_писатель)
    assert not цель.exists()
    временные = list(tmp_path.glob("*.tmp"))
    assert временные == []


def test_пустая_запись_ошибка(tmp_path):
    with pytest.raises(ПонятнаяОшибка, match="не создала"):
        атомарно(tmp_path / "цель.txt", lambda _путь: None)


def test_успешная_запись_и_замена(tmp_path):
    цель = tmp_path / "цель.txt"
    записать_текст("первый", цель)
    записать_текст("второй", цель)
    assert цель.read_text(encoding="utf-8") == "второй"
    assert list(tmp_path.glob("*.tmp")) == []


def test_папка_при_сбое_прежняя(tmp_path):
    цель = tmp_path / "папка"
    папка_атомарно(цель, lambda папка: (папка / "старый.txt").write_text("старый", encoding="utf-8"))

    def плохая_сборка(папка):
        (папка / "новый.txt").write_text("новый", encoding="utf-8")
        raise RuntimeError("сбой сборки")

    with pytest.raises(RuntimeError):
        папка_атомарно(цель, плохая_сборка)
    assert sorted(p.name for p in цель.iterdir()) == ["старый.txt"]
    assert not list(tmp_path.glob("*.tmp"))


def test_папка_ставится_целиком(tmp_path):
    цель = tmp_path / "папка"
    папка_атомарно(цель, lambda папка: (папка / "а.txt").write_text("1", encoding="utf-8"))
    папка_атомарно(цель, lambda папка: (папка / "б.txt").write_text("2", encoding="utf-8"))
    имена = sorted(p.name for p in цель.iterdir())
    assert имена == ["б.txt"]


def test_замена_набора_чужие_не_тронуты(tmp_path):
    папка = tmp_path / "набор"
    папка.mkdir()
    (папка / "старый.csv").write_text("старый", encoding="utf-8")
    (папка / "чужой.txt").write_text("чужой", encoding="utf-8")
    новый = tmp_path / "новый.csv"
    новый.write_text("новый", encoding="utf-8")
    заменить_файлы(папка, {"новый.csv": новый}, маски=("*.csv",))
    имена = sorted(p.name for p in папка.iterdir())
    assert имена == ["новый.csv", "чужой.txt"]


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="замена открытого файла запрещена только на Windows; "
           "на POSIX os.replace проходит без ошибки",
)
def test_занятая_цель_понятная_ошибка(tmp_path):
    цель = tmp_path / "цель.txt"
    записать_текст("держим", цель)
    with цель.open("r+b"):
        with pytest.raises(ФайлОткрыт, match="открыт"):
            записать_текст("второй", цель)
    assert цель.read_text(encoding="utf-8") == "держим"


def test_занятая_цель_перевод_ошибки_на_любой_системе(tmp_path, monkeypatch):
    """На любой системе ошибка занятой цели при замене переводится
    в понятную «открыт»: временный файл убирается, цель не тронута."""
    цель = tmp_path / "цель.txt"
    записать_текст("держим", цель)

    def занятый_replace(источник, назначение):
        raise PermissionError(13, "Отказано в доступе")

    monkeypatch.setattr(os, "replace", занятый_replace)

    def писатель(временный):
        Path(временный).write_text("второй", encoding="utf-8")

    with pytest.raises(ФайлОткрыт, match="открыт"):
        атомарно(цель, писатель)
    assert цель.read_text(encoding="utf-8") == "держим"
    assert list(tmp_path.glob("*.tmp")) == []


def test_parquet_и_json(tmp_path):
    import pandas as pd

    таблица = pd.DataFrame({"имя": ["Анна"], "значение": [1]})
    записать_parquet(таблица, tmp_path / "т.parquet")
    прочитанная = читать_parquet(tmp_path / "т.parquet")
    assert list(прочитанная.columns) == ["имя", "значение"]
    записать_json({"ключ": "значение", "текст": "кириллица"}, tmp_path / "д.json")
    assert читать_json(tmp_path / "д.json")["ключ"] == "значение"
    сырой = (tmp_path / "д.json").read_text(encoding="utf-8")
    assert "кириллица" in сырой  # ensure_ascii=False
