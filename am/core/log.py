"""Журнал прогона: один файл на прогон; пишет только главный процесс."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

УРОВНИ = ("инфо", "предупреждение", "ошибка", "замер")


class Журнал:
    """Строки «время | этап | уровень | сообщение» в файл папки прогона.

    Персональные данные в журнал не пишутся.
    """

    def __init__(self, путь: Path):
        self.путь = Path(путь)
        self.путь.parent.mkdir(parents=True, exist_ok=True)

    def строка(self, этап: str, уровень: str, сообщение: str) -> None:
        уровень = уровень if уровень in УРОВНИ else "инфо"
        сообщение = " ".join(str(сообщение).split())
        now = dt.datetime.now().isoformat(timespec="seconds")
        with self.путь.open("a", encoding="utf-8") as файл:
            файл.write(f"{now} | {этап} | {уровень} | {сообщение}\n")

    def инфо(self, этап: str, сообщение: str) -> None:
        self.строка(этап, "инфо", сообщение)

    def предупреждение(self, этап: str, сообщение: str) -> None:
        self.строка(этап, "предупреждение", сообщение)

    def ошибка(self, этап: str, сообщение: str) -> None:
        self.строка(этап, "ошибка", сообщение)

    def замер(self, этап: str, сообщение: str) -> None:
        self.строка(этап, "замер", сообщение)
