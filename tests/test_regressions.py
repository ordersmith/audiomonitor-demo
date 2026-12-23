"""Повторные прогоны, неполные данные и сохранность выпуска."""

import json
import os
import shutil
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from am.core.errors import ПонятнаяОшибка
from am.core.period import разобрать
from am.core.stage import Контекст
from am.core.storage import перед_прогоном
from am.delivery import handover
from am.final.control import _проверить_нарезку
from am.sources.stage import источники
from conftest import выполнить_этапы

МЕСЯЦ = разобрать("2026-10")
ОКНО = ["2026-08", "2026-09", "2026-10"]
ЭТАПЫ = [
    "am.sources.stage.источники", "am.checklists.base.чек_листы",
    "am.checklists.base.дамп_crm", "am.checklists.base.база_выгрузки",
    "am.sources.stage.охват", "am.checklists.calc.расчёт_чек_листов",
    "am.checklists.control.контроль_расчёта",
]


@pytest.fixture
def вход(корень, настройки):
    shutil.copytree(Path(__file__).resolve().parents[1] / "data", корень / "data")
    return Контекст(МЕСЯЦ, ОКНО, настройки, корень, корень / "прогон", "источники")


def test_изменение_порога(вход):
    assert not источники(вход)
    assert источники(вход)
    вход.настройки.значения["контроль"]["битые_записи_доля_стоп"] = 0.01
    assert not источники(вход)
    assert источники(вход)


def test_содержимое_источника_и_снимка(вход):
    assert not источники(вход)
    путь = вход.корень / "data/input/звонки/2026-10/звонки.parquet"
    снимок = вход.путь("снимки/звонки_2026-10/звонки.parquet")
    время = путь.stat()
    данные = bytearray(путь.read_bytes())
    данные[100] ^= 1
    путь.write_bytes(данные)
    os.utime(путь, ns=(время.st_atime_ns, время.st_mtime_ns))
    assert not источники(вход)
    assert снимок.read_bytes() == данные
    снимок.write_bytes(b"bad")
    assert not источники(вход)
    assert снимок.read_bytes() == данные


def test_отсутствие_отчётного_месяца(вход):
    (вход.корень / "data/input/звонки/2026-10/звонки.parquet").unlink()
    with pytest.raises(ПонятнаяОшибка, match="Собирать нельзя"):
        источники(вход)


def test_неполная_история(вход):
    (вход.корень / "data/input/звонки/2026-09/звонки.parquet").unlink()
    папка = выполнить_этапы(вход.корень, МЕСЯЦ, ОКНО, ЭТАПЫ)
    отчёт = (папка / "таблицы/контроль/контроль_расчёта.md").read_text(encoding="utf-8")
    assert "нет данных прошлого месяца" in отчёт and "4250" in отчёт
    assert "!! стоп" not in отчёт
    база = pd.read_parquet(папка / "таблицы/база_выгрузки.parquet")
    assert база["оператор_id"].notna().all()


def test_доступность_и_исходные_флаги(вход):
    for чинить, число in [(False, 4911), (True, 4936)]:
        вход.настройки.значения["расчёт"]["чинить_is_available"] = чинить
        папка = выполнить_этапы(вход.корень, МЕСЯЦ, ОКНО, ЭТАПЫ[:-1], вход.настройки)
        путь = папка / "таблицы/расчёт"
        охват = pd.read_parquet(путь / "охват_операторов.parquet")
        assert охват["доступно_записей"].sum() == число
        записи = pd.read_parquet(путь / "обработка_записей.parquet")
        месяц = записи[записи["месяц"] == "2026-10"]
        assert месяц["битых"].sum() == 25
        assert месяц["исправлено"].sum() == (25 if чинить else 0)
        assert месяц.loc[месяц["филиал_id"] == 8, "доступных"].item() == (267 if чинить else 256)


@pytest.mark.parametrize("лист,номер", [("Детализация", 201), ("Детализация", 574), ("Операторы", 4)])
def test_чужой_филиал(корень, настройки, лист, номер):
    контекст = Контекст(МЕСЯЦ, ОКНО, настройки, корень, корень, "контроль")
    имя = "Нарезка_Филиал_01_2026-10.xlsx"
    (корень / "таблицы").mkdir()
    контекст.путь("таблицы/нарезка.json").write_text(json.dumps({"файлы": [имя]}))
    книга = openpyxl.Workbook()
    книга.remove(книга.active)
    for название, шапка in [("Операторы", 3), ("Детализация", 2)]:
        таблица = книга.create_sheet(название)
        таблица.cell(шапка, 5, "филиал")
        таблица.cell(шапка + 1, 5, "Филиал №01")
    книга.save(корень / имя)
    assert not _проверить_нарезку(контекст)
    книга[лист].cell(номер, 5, "Филиал №02")
    книга.save(корень / имя)
    assert _проверить_нарезку(контекст) == [f"{имя} ({лист})"]


def test_срок_хранения(корень, настройки):
    база = корень / "этапы/месячный"
    for месяц in ("2025-09", "2025-10", "2026-10", "2027-11"):
        (база / месяц / "снимки").mkdir(parents=True)
    перед_прогоном(корень, "месячный", "2026-10", настройки)
    assert not (база / "2025-09/снимки").exists()
    assert all((база / м / "снимки").exists() for м in ("2025-10", "2026-10", "2027-11"))


def test_откат_выдачи(корень, monkeypatch):
    цель = корень / "выпуск"
    цель.mkdir()
    план = []
    for имя in ("a", "b"):
        (цель / имя).write_bytes(b"old")
        (корень / имя).write_bytes(b"new")
        план.append((корень / имя, имя))
    копировать = shutil.copyfile

    def ошибка(источник, путь, **kwargs):
        if Path(источник) == корень / "b":
            raise OSError("copy failed")
        return копировать(источник, путь, **kwargs)

    monkeypatch.setattr(shutil, "copyfile", ошибка)
    with pytest.raises(OSError, match="copy failed"):
        handover.выполнить_выдачу(план, цель, {})
    assert {п.name: п.read_bytes() for п in цель.iterdir()} == {"a": b"old", "b": b"old"}


def test_занятая_побочная_папка(корень, monkeypatch):
    папка = корень / "2026-10"
    папка.mkdir()
    (папка / "заметки").touch()
    monkeypatch.setattr(handover, "побочная_папка", lambda _: "от_программы 1234")
    первая = handover.выбрать_корень(корень, "2026-10", {})
    (первая / "заметки").touch()
    вторая = handover.выбрать_корень(корень, "2026-10", {})
    assert вторая != первая and not list(вторая.iterdir())
