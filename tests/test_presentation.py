"""Тесты презентации: 7 слайдов, титул с периодом, антирейтинг 5 строк."""

from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="module")
def pptx(tmp_path_factory):
    """Малый набор + цепочка до презентации."""
    корень = tmp_path_factory.mktemp("презентация")
    прежний = os.environ.get("AM_ROOT")
    os.environ["AM_ROOT"] = str(корень)
    try:
        from gen.writer import записать_набор, собер_набор
        from tests.conftest import выполнить_этапы
        from am.core.period import разобрать, окно_тренда

        набор = собер_набор(seed=42, метка="2026-10", месяцы=3, число_звонков=60)
        записать_набор(набор, корень / "data")
        период = разобрать("2026-10")
        цепочка = [
            "am.sources.stage.источники",
            "am.checklists.base.чек_листы",
            "am.checklists.base.дамп_crm",
            "am.checklists.base.база_выгрузки",
            "am.sources.stage.охват",
            "am.checklists.calc.расчёт_чек_листов",
            "am.microphones.data.записи",
            "am.microphones.report.отчёт_записей",
            "am.checklists.detail.детализация",
            "am.checklists.control.контроль_расчёта",
            "am.ratings_stage.рейтинги",
            "am.presentations.data.данные_презентаций",
            "am.presentations.decks.презентации",
        ]
        папка = выполнить_этапы(корень, период, окно_тренда(период, 3), цепочка)
        return корень, папка
    finally:
        if прежний is None:
            os.environ.pop("AM_ROOT", None)
        else:
            os.environ["AM_ROOT"] = прежний


def test_файл_открывается_7_слайдов(pptx):
    from pptx import Presentation

    _корень, папка = pptx
    файлы = list((папка / "таблицы/презентации").glob("*.pptx"))
    assert len(файлы) == 1
    презентация = Presentation(str(файлы[0]))
    assert len(презентация.slides) == 7


def test_титул_содержит_период(pptx):
    from pptx import Presentation

    _корень, папка = pptx
    файл = next((папка / "таблицы/презентации").glob("*.pptx"))
    презентация = Presentation(str(файл))
    первый = презентация.slides[0]
    тексты = []
    для_фигур = первый.shapes
    for фигура in для_фигур:
        если_текст = фигура.has_text_frame
        if фигура.has_text_frame:
            тексты.append(фигура.text_frame.text)
    весь_текст = "\n".join(тексты)
    assert "2026" in весь_текст


def test_антирейтинг_таблица_строк(pptx):
    from pptx import Presentation

    _корень, папка = pptx
    файл = next((папка / "таблицы/презентации").glob("*.pptx"))
    презентация = Presentation(str(файл))
    слайд_5 = презентация.slides[4]
    таблиц = [фигура for фигура in слайд_5.shapes if фигура.has_table]
    таблиц and None
    if таблиц:
        строк = len(таблиц[0].table.rows)
        assert строк <= 6  # шапка + до 5 строк антирейтинга
    else:
        # на малом наборе антирейтинг может быть пуст — тогда текст-прочерк
        тексты = [фигура.text_frame.text for фигура in слайд_5.shapes
                  if фигура.has_text_frame]
        assert any("—" in текст or "Антирейтинг" in текст for текст in тексты)
