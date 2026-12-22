"""Тесты CLI: команды, коды выхода, вывод, UTF-8 при перенаправлении."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from am.__main__ import main

КОРЕНЬ = Path(__file__).resolve().parents[1]


def test_без_команды_список_сценариев(capsys):
    код = main([])
    вывод = capsys.readouterr().out
    assert код == 0
    assert "месячный" in вывод
    assert "собрать" in вывод


def test_этапы_20(capsys):
    код = main(["этапы", "месячный"])
    вывод = capsys.readouterr().out
    assert код == 0
    assert "Всего этапов: 20" in вывод
    для_этапов = ("источники", "чек_листы", "дамп_crm", "база_выгрузки", "охват",
                  "расчёт_чек_листов", "детализация", "контроль_расчёта", "записи",
                  "отчёт_записей", "рейтинги", "книга_выгрузки", "готовые_файлы",
                  "книги_нарезки", "данные_презентаций", "презентации", "нарезка",
                  "контроль", "архивы", "выдача")
    for этап in для_этапов:
        assert этап in вывод, этап


def test_этапы_неизвестный_сценарий_код_1(capsys):
    код = main(["этапы", "несуществующий"])
    вывод = capsys.readouterr()
    assert код == 1
    assert "нет" in вывод.err or "нет" in вывод.out


def test_настройки_без_значения_секрета(capsys):
    код = main(["настройки"])
    вывод = capsys.readouterr().out
    assert код == 0
    assert "задан" in вывод or "не задан" in вывод
    assert "AM_ПАРОЛЬ_АРХИВОВ" in вывод


def test_источники_на_данных_репозитория(capsys, monkeypatch):
    monkeypatch.setenv("AM_ROOT", str(КОРЕНЬ))
    код = main(["источники", "--период", "2026-10"])
    вывод = capsys.readouterr().out
    assert код == 0
    assert "Все источники на месте" in вывод
    assert "sha256" in вывод


def test_собрать_неизвестный_сценарий_код_1(capsys):
    код = main(["собрать", "несуществующий", "--период", "2026-10"])
    assert код == 1


def test_собрать_этап_и_всё_несовместимы(capsys):
    """Несовместимые флаги — стандартный код argparse: 2."""
    with pytest.raises(SystemExit) as ошибка:
        main(["собрать", "месячный", "--период", "2026-10", "--всё", "--этап", "рейтинги"])
    assert ошибка.value.code == 2


def test_период_ошибка_с_примером(capsys):
    код = main(["собрать", "месячный", "--период", "октябрь"])
    вывод = capsys.readouterr()
    assert код == 1
    текст = вывод.out + вывод.err
    assert "2026-10" in текст


def test_подсказка_периоды_в_данных(корень, capsys, monkeypatch):
    """Умолчальный период без данных — перечень периодов из данных."""
    from am.core import period

    monkeypatch.setattr(
        period, "по_умолчанию", lambda сегодня=None: period.разобрать("2026-11")
    )
    for метка in ("2026-08", "2026-09", "2026-10"):
        папка = корень / "data" / "input" / "звонки" / метка
        папка.mkdir(parents=True)
        (папка / "звонки.parquet").touch()
    код = main(["собрать", "месячный"])
    вывод = capsys.readouterr().out
    assert код == 1
    assert (
        "Данных за 2026-11 нет; периоды в данных: 2026-08, 2026-09, 2026-10" in вывод
    )


def test_подсказки_нет_при_явном_периоде(корень, capsys):
    """Подсказка — только для умолчального периода."""
    for метка in ("2026-08", "2026-09", "2026-10"):
        папка = корень / "data" / "input" / "звонки" / метка
        папка.mkdir(parents=True)
        (папка / "звонки.parquet").touch()
    код = main(["собрать", "месячный", "--период", "2026-11"])
    вывод = capsys.readouterr().out
    assert код == 1
    assert "периоды в данных" not in вывод


def test_utf8_при_перенаправлении(tmp_path):
    """Запуск подпроцессом с выводом в файл: кириллица не ломается.

    Подпроцесс работает из временной папки и с переменной SYSTEMDRIVE в окружении:
    без неё служба кэша шрифтов Windows создаёт папку «%SystemDrive%» в текущем
    каталоге — так в репозиторий однажды попали чужие файлы кэша.
    """
    import os

    процесс = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "am", "этапы", "месячный"],
        capture_output=True, cwd=tmp_path,
        env={"PYTHONIOENCODING": "utf-8", "AM_ROOT": str(КОРЕНЬ),
             "PYTHONPATH": str(КОРЕНЬ),
             "PATH": os.environ["PATH"],
             "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
             "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE", "C:")},
    )
    assert процесс.returncode == 0
    текст = процесс.stdout.decode("utf-8")
    assert "месячный" in текст
    (tmp_path / "вывод.txt").write_bytes(процесс.stdout)
    прочитано = (tmp_path / "вывод.txt").read_text(encoding="utf-8")
    assert "этапы" in прочитано or "Всего этапов" in прочитано
