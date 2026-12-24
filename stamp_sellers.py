# -*- coding: utf-8 -*-
"""Продавцы для ДКП: список, который ведёт пользователь. Первый в списке подставляется в новый ДКП сам.
Самих данных в программе нет — они лежат только в настройках пользователя («sellers»)."""
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QPushButton, QVBoxLayout)

FIELDS = (("name", "Имя и фамилия", "Vorname Nachname"), ("id", "Номер документа", "NRIC-Nr."),
          ("addr", "Адрес", "Deutschland, Stadt"), ("phone", "Телефон", "+49 …"),
          ("birth", "Дата рождения", "ДД.ММ.ГГГГ — есть не во всех ДКП"))

TITLES = dict({k: t for k, t, _h in FIELDS}, first="Имя", last="Фамилия")

_ROLES = ((r"\bvorname\b(?!.*name)", "first"), (r"\b(?:familien|nach)name\b", "last"), (r"^name\b|\bname\s*:?$", "name"),
          (r"nric|ausweis|\bpass", "id"), (r"adresse|anschrift|stra(?:ß|ss)e", "addr"),
          (r"kontakt|telefon|\btel\b", "phone"), (r"geb", "birth"))


def role(label) -> str:
    """Подпись постоянного поля в ДКП → что это у продавца ("" — не про продавца)."""
    low = re.sub(r"\s*·.*$", "", str(label or "")).strip().lower()
    return next((r for pat, r in _ROLES if re.search(pat, low)), "")


def clean(items) -> list:
    out = []
    for s in items or []:
        if isinstance(s, dict):
            s = {k: re.sub(r"\s+", " ", str(s.get(k) or "")).strip() for k, _t, _h in FIELDS}
            if s["name"]:
                out.append(s)
    return out


def value(seller, what) -> str:
    """Значение для поля; «first»/«last» — имя и фамилия врозь (фамилия — последнее слово)."""
    if what in ("first", "last"):
        words = str(seller.get("name") or "").split()
        if what == "last":
            return words[-1] if words else ""
        return " ".join(words[:-1])
    return str(seller.get(what) or "")


def parse(text) -> list:
    """Скопированный текст «Name: … NRIC-Nr.: … Adresse: … Kontakt-Nr. …» — один или несколько продавцов."""
    out = []
    for line in str(text or "").splitlines():
        m = re.match(r"\s*\(?\s*(Name|NRIC|Ausweis|Adresse|Anschrift|Kontakt|Telefon|Tel|Geb)[\w.\-]*(?:\s*(?:Nr|datum)\b\.?)?\s*:?\s*(.+)$", line, re.I)
        if not m:
            continue
        what, val = role(m.group(1)), re.sub(r"\)\s*$", "", m.group(2)) if "(" not in m.group(2) else m.group(2)
        if what == "name":
            out.append({"name": val.strip()})
        elif what and out:
            out[-1][what] = val.strip()
    return clean(out)


class SellersDialog(QDialog):
    """Список продавцов: добавить, вставить из буфера, исправить, удалить, выбрать первого."""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Продавцы для ДКП")
        self.setMinimumSize(680, 400)
        self.items = clean(items)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(10)
        cap = QLabel("ПРОДАВЦЫ ДЛЯ ДКП")
        cap.setObjectName("paneltitle")
        v.addWidget(cap)
        tip = QLabel("Первый в списке подставляется в новый ДКП сам, остальные выбираются в поле продавца.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        v.addWidget(tip)
        body = QHBoxLayout()
        body.setSpacing(16)
        self.lst = QListWidget()
        self.lst.setMinimumWidth(240)
        self.lst.currentRowChanged.connect(self._show)
        body.addWidget(self.lst, 2)
        form = QFormLayout()
        form.setSpacing(8)
        self.eds = {}
        for k, title, hint in FIELDS:
            e = QLineEdit()
            e.setMinimumHeight(34)
            e.setPlaceholderText(hint)
            e.textEdited.connect(lambda t, k=k: self._edit(k, t))
            form.addRow(title + ":", e)
            self.eds[k] = e
        body.addLayout(form, 3)
        v.addLayout(body, 1)
        row = QHBoxLayout()
        self.b_paste = QPushButton("Вставить из буфера")
        self.b_paste.setToolTip("Скопируйте строки «Name: … NRIC-Nr.: … Adresse: … Kontakt-Nr. …» — поля заполнятся сами.\n"
                                "Можно сразу нескольких продавцов.")
        self.b_paste.clicked.connect(self.paste)
        self.b_add = QPushButton("Добавить")
        self.b_add.clicked.connect(self.add)
        self.b_first = QPushButton("Сделать первым")
        self.b_first.clicked.connect(self.make_first)
        self.b_del = QPushButton("Удалить")
        self.b_del.clicked.connect(self.remove)
        for b in (self.b_paste, self.b_add, self.b_first, self.b_del):
            b.setAutoDefault(False)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.lbl = QLabel("")
        self.lbl.setObjectName("hint")
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Сохранить")
        bb.button(QDialogButtonBox.Cancel).setText("Отмена")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill(0)

    def _title(self, i):
        return (self.items[i].get("name") or "Новый продавец") + ("  — первый" if i == 0 else "")

    def _fill(self, cur):
        self.lst.blockSignals(True)
        self.lst.clear()
        self.lst.addItems([self._title(i) for i in range(len(self.items))])
        self.lst.setCurrentRow(min(cur, len(self.items) - 1))
        self.lst.blockSignals(False)
        self._show(self.lst.currentRow())

    def _show(self, i):
        ok = 0 <= i < len(self.items)
        for k, e in self.eds.items():
            e.setEnabled(ok)
            e.setText(self.items[i].get(k, "") if ok else "")
            e.setCursorPosition(0)
        self.b_first.setEnabled(ok and i > 0)
        self.b_del.setEnabled(ok)

    def _edit(self, k, text):
        i = self.lst.currentRow()
        if 0 <= i < len(self.items):
            self.items[i][k] = text
            if k == "name":
                self.lst.item(i).setText(self._title(i))

    def add(self):
        self.items.append({k: "" for k in self.eds})
        self._fill(len(self.items) - 1)
        self.eds["name"].setFocus()

    def paste(self):
        got = parse(QApplication.clipboard().text())
        if not got:
            self.lbl.setText("В буфере нет данных продавца. Скопируйте строки вида «Name: …», «NRIC-Nr.: …», "
                             "«Adresse: …», «Kontakt-Nr. …» и нажмите ещё раз.")
            return
        at = 0
        for s in got:
            at = next((i for i, x in enumerate(self.items) if x["name"].lower() == s["name"].lower()), -1)
            if at < 0:
                self.items.append(s)
                at = len(self.items) - 1
            else:
                self.items[at].update({k: v_ for k, v_ in s.items() if v_})
        self._fill(at)
        self.lbl.setText("Вставлено: " + ", ".join(s["name"] for s in got) + ". Проверьте поля и нажмите «Сохранить».")

    def make_first(self):
        i = self.lst.currentRow()
        if i > 0:
            self.items.insert(0, self.items.pop(i))
            self._fill(0)

    def remove(self):
        i = self.lst.currentRow()
        if 0 <= i < len(self.items):
            self.items.pop(i)
            self._fill(max(0, i - 1))

    def values(self):
        return clean(self.items)
