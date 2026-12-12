# -*- coding: utf-8 -*-
"""Собирает stamp_studio_private.py — версию Stamp Studio Private для одного менеджера.

Private строится из основной версии (stamp_studio.py) и получает все её обновления.
Что должно быть только в Private, пишется в stamp_studio.py под условием
    if EDITION == "private":
— у основной версии и у Canon это не срабатывает.
Файл stamp_studio_private.py не хранится в репозитории: его делает конвейер сборки (и тесты)."""
import os
import sys

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(here, "stamp_studio.py"), encoding="utf-8").read()
head = 'EDITION = "main"'
if src.count("\n" + head + " ") != 1:
    sys.exit("make_private: в stamp_studio.py не найдена строка EDITION = \"main\"")
out = src.replace("\n" + head + " ", '\nEDITION = "private"', 1)
out = out.replace("Stamp Studio — конвертер", "Stamp Studio Private — конвертер", 1)
with open(os.path.join(here, "stamp_studio_private.py"), "w", encoding="utf-8") as f:
    f.write(out)
print("stamp_studio_private.py OK")
