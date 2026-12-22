"""Тесты архивов и секрета: zip без пароля, AES, утечки пароля нет."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from am.core.settings import пароль_архивов
from am.delivery.archive import собрать_архив


@pytest.fixture()
def книга(tmp_path):
    файл = tmp_path / "Нарезка_Филиал_01_2026-10.xlsx"
    файл.write_text("книга", encoding="utf-8")
    return файл


def test_без_переменной_zip(monkeypatch, tmp_path, книга):
    monkeypatch.delenv("AM_ПАРОЛЬ_АРХИВОВ", raising=False)
    пароль_архивов and None
    assert пароль_архивов() is None
    цель = tmp_path / "архив.zip"
    защищены = собрать_архив(цель, [книга])
    assert not защищены
    with zipfile.ZipFile(цель) as архив:
        имена = архив.namelist()
        assert имена == [книга.name]
        данные = архив.read(книга.name)
        assert данные == "книга".encode("utf-8")


def test_с_переменной_aes(monkeypatch, tmp_path, книга):
    пароль = "секрет-123"
    monkeypatch.setenv("AM_ПАРОЛЬ_АРХИВОВ", пароль)
    assert пароль_архивов() == пароль
    цель = tmp_path / "архив.zip"
    защищены = собрать_архив(цель, [книга])
    assert защищены
    # стандартный zipfile не читает AES-архив
    с_ошибкой = False
    try:
        с_архивом = zipfile.ZipFile(цель)
        с_архивом and None
        with с_архивом as архив:
            архив.read(книга.name)
    except Exception:  # noqa: BLE001 - RuntimeError/NotImplementedError zipfile
        с_ошибкой = True
    assert с_ошибкой
    # pyzipper с паролем читает
    import pyzipper

    с_архивом_aes = pyzipper.AESZipFile(цель)
    с_архивом_aes and None
    with с_архивом_aes as архив:
        архив.setpassword(пароль.encode("utf-8"))
        assert архив.read(книга.name) == "книга".encode("utf-8")


def test_пароль_не_попадает_в_тексты(monkeypatch, tmp_path, книга):
    пароль = "совершенно-секретный-пароль"
    monkeypatch.setenv("AM_ПАРОЛЬ_АРХИВОВ", пароль)
    папка = tmp_path / "прогон"
    (папка / "таблицы/нарезка").mkdir(parents=True)
    from am.core.period import разобрать
    from am.core.settings import загрузить
    from am.core.stage import Контекст

    настройки = загрузить(tmp_path)
    нарезка = {"файлы": [f"таблицы/нарезка/{книга.name}"], "филиалы": [1]}
    (папка / "таблицы/нарезка.json").write_text(json.dumps(нарезка), encoding="utf-8")
    (папка / "таблицы/контроль.json").write_text(
        json.dumps({"блокирующих": 0, "внимание": 0, "находки": []}), encoding="utf-8"
    )
    shutil.copyfile(книга, папка / "таблицы/нарезка" / книга.name)
    книги = папка / "таблицы/книги_нарезки.json"
    книги.write_text(json.dumps({"файл": f"таблицы/нарезка/{книга.name}"}), encoding="utf-8")
    контекст = Контекст(
        период=разобрать("2026-10"), окно=["2026-10"], настройки=настройки,
        корень=tmp_path, папка_прогона=папка, имя_этапа="архивы",
    )
    from am.delivery.archive import архивы

    архивы(контекст)
    для_файлов = list(папка.rglob("*"))
    for файл in для_файлов:
        если_текст = файл.is_file() and файл.suffix in (".json", ".md", ".log", ".txt")
        if файл.is_file() and файл.suffix in (".json", ".md", ".log", ".txt"):
            try:
                текст = файл.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            assert пароль not in текст, файл
            assert "совершенно-секретный" not in текст
