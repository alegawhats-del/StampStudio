# -*- coding: utf-8 -*-
"""Акт осмотра автомобиля: заполнение немецкого оригинала и русского перевода из одних данных.

Без Qt. Бланки (.docx) мастерская загружает сама — в программе их нет.
Меняется только текст в известных местах бланка; оформление остаётся как в файле.
"""
import base64
import copy
import io
import math
import os
import random
import re

from stamp_act_assets import LKP, DIAGRAMS

KIT_FILES = {"de": "act_de.docx", "ru": "act_ru.docx"}
KIND_TITLES = [("car", "Легковой"), ("van", "Микроавтобус"), ("pickup", "Пикап")]
FIRST_NUMBER = 4245
GLYPHS_NEED = "0123456789%-/"          # без этих знаков замеры не написать
GLYPHS_MORE = "ABUXWGSC,."             # по желанию: буквы повреждений, запятая и точка
CELL_W = 0.8                            # ширина клетки для образца знака (высота = 1)

# словарь значений: (по-немецки, по-русски)
DICT = {
    "color": [("Schwarz", "Чёрный"), ("Weiß", "Белый"), ("Grau", "Серый"), ("Silber", "Серебристый"),
              ("Blau", "Синий"), ("Dunkelblau", "Тёмно-синий"), ("Rot", "Красный"), ("Grün", "Зелёный"),
              ("Braun", "Коричневый"), ("Beige", "Бежевый"), ("Gelb", "Жёлтый"), ("Orange", "Оранжевый"),
              ("Gold", "Золотистый"), ("Violett", "Фиолетовый"), ("Dunkelgrau", "Тёмно-серый"),
              ("Hellgrau", "Светло-серый"), ("Anthrazit", "Антрацит"), ("Bronze", "Бронзовый")],
    # первым стоит вариант, который подставляется сам; остальные — в списке на выбор
    "drive": [("Allradantrieb", "Полный"), ("Frontantrieb", "Передний"), ("Heckantrieb", "Задний"),
              ("Vorderradantrieb", "Передний"), ("Hinterradantrieb", "Задний"), ("Allrad", "Полный"),
              ("4x4", "Полный")],
    "gear": [("Automatik", "АКПП"), ("Schaltgetriebe", "МКПП"), ("Doppelkupplungsgetriebe", "Робот"),
             ("CVT", "Вариатор"), ("Automatikgetriebe", "АКПП"), ("Manuell", "МКПП"),
             ("Handschaltung", "МКПП"), ("DSG", "Робот")],
    "body": [("Crossover", "Кроссовер"), ("SUV", "Внедорожник"), ("Limousine", "Седан"), ("Kombi", "Универсал"),
             ("Schrägheck", "Хэтчбек"), ("Fließheck", "Лифтбек"), ("Coupé", "Купе"), ("Cabrio", "Кабриолет"), ("Van", "Минивэн"),
             ("Kleinbus", "Микроавтобус"), ("Pickup", "Пикап"), ("Transporter", "Фургон"),
             ("SUV", "Кроссовер"), ("Geländewagen", "Внедорожник")],
    "fuel": [("Benzin", "Бензин"), ("Diesel", "Дизель"), ("Benzin/Hybrid", "Бензин/Гибрид"),
             ("Diesel/Hybrid", "Дизель/Гибрид"), ("Plug-in-Hybrid", "Подключаемый гибрид"),
             ("Elektro", "Электро"), ("Gas (LPG)", "Газ")],
}
PAIR_FIELDS = ["color", "drive", "gear", "body", "fuel"]      # у этих полей два значения: _de и _ru
DEFAULT_COMMENT_DE = "Minimale Gebrauchsspuren, dem Alter und der Laufleistung entsprechend."


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower().replace("ё", "е")


EXTRA = {}          # пары, которые мастерская добавила сама: {поле: [[нем., рус.], …]}


def pairs(field):
    """Все пары поля: сначала словарь программы, потом добавленные мастерской."""
    out = list(DICT.get(field, []))
    for p in EXTRA.get(field) or []:
        try:
            pair = (str(p[0]).strip(), str(p[1]).strip())
        except Exception:
            continue
        if pair[0] and pair[1] and pair not in out:
            out.append(pair)
    return out


def variants(field, side):
    """Список значений для выбора: side = 0 (нем.) или 1 (рус.), без повторов."""
    seen, out = set(), []
    for p in pairs(field):
        if _norm(p[side]) not in seen:
            seen.add(_norm(p[side]))
            out.append(p[side])
    return out


def learn(field, de, ru):
    """Запомнить пару, которой ещё нет. True — добавлена."""
    de, ru = str(de or "").strip(), str(ru or "").strip()
    if not de or not ru:
        return False
    if any(_norm(a) == _norm(de) and _norm(b) == _norm(ru) for a, b in pairs(field)):
        return False
    EXTRA.setdefault(field, []).append([de, ru])
    return True


def translate(field, value, to):
    """Перевод значения по словарю: to = 'ru' или 'de'. None — в словаре нет."""
    v = _norm(value)
    if not v:
        return ""
    for de, ru in pairs(field):
        if to == "ru" and _norm(de) == v:
            return ru
        if to == "de" and _norm(ru) == v:
            return de
    return None


def group_digits(s):
    """«53997» → «53 997»; нецифровое остаётся как есть."""
    d = re.sub(r"\D", "", str(s or ""))
    if not d:
        return str(s or "").strip()
    return re.sub(r"(?<=\d)(?=(\d{3})+$)", " ", d)


def clean_vin(s):
    return re.sub(r"[^A-Za-z0-9]", "", str(s or "")).upper()[:17]


def vin_problem(s):
    """Почему VIN выглядит неверно ('' — всё в порядке)."""
    v = clean_vin(s)
    if not v:
        return "VIN не заполнен"
    if len(v) != 17:
        return f"в VIN {len(v)} знаков вместо 17"
    bad = sorted(set(ch for ch in v if ch in "IOQ"))
    if bad:
        return "в VIN не бывает букв " + ", ".join(bad)
    return ""


def volume_de(liters, ccm):
    l_ = str(liters or "").strip().replace(",", ".")
    c = group_digits(ccm) if re.sub(r"\D", "", str(ccm or "")) else ""
    if l_ and c:
        return f"{l_} ({c} cm³)"
    return l_ or (f"{c} cm³" if c else "")


def volume_ru(liters, ccm):
    l_ = str(liters or "").strip().replace(",", ".")
    if l_:
        return f"{l_} л"
    c = group_digits(ccm) if re.sub(r"\D", "", str(ccm or "")) else ""
    return f"{c} см³" if c else ""


# ---------------------------------------------------------------- работа с .docx

_WNS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _tc_text(tc):
    return "".join(t.text or "" for t in tc.iter(_WNS + "t")).strip()


def _drop_pair(table, label):
    """Убрать из строки таблицы пару ячеек «подпись — значение» вместе с их колонками. True, если убрали."""
    tbl = table._tbl
    for tr in tbl.iter(_WNS + "tr"):
        tcs = [x for x in tr if x.tag == _WNS + "tc"]
        idx = next((i for i, tc in enumerate(tcs) if _tc_text(tc).startswith(label)), None)
        if idx is None or idx + 1 >= len(tcs):
            continue
        if any(len([x for x in other if x.tag == _WNS + "tc"]) != len(tcs)
               for other in tbl.iter(_WNS + "tr") if other is not tr):
            return False                              # в других строках другое число ячеек — колонки не трогаем
        cut = 0
        grid = tbl.find(_WNS + "tblGrid")
        cols = [g for g in grid if g.tag == _WNS + "gridCol"] if grid is not None else []
        for i in (idx + 1, idx):
            tr.remove(tcs[i])
            if len(cols) == len(tcs):
                try:
                    cut += int(cols[i].get(_WNS + "w") or 0)
                except ValueError:
                    pass
                grid.remove(cols[i])
        pr = tbl.find(_WNS + "tblPr")
        tw = pr.find(_WNS + "tblW") if pr is not None else None
        if tw is not None and tw.get(_WNS + "type") == "dxa" and cut:
            try:
                tw.set(_WNS + "w", str(max(0, int(tw.get(_WNS + "w")) - cut)))
            except (TypeError, ValueError):
                pass
        return True
    return False


def _drop_row(table, label):
    """Убрать строку таблицы, которая начинается с подписи label. True, если убрали."""
    tbl = table._tbl
    for tr in list(tbl.iter(_WNS + "tr")):
        tcs = [x for x in tr if x.tag == _WNS + "tc"]
        if tcs and _tc_text(tcs[0]).startswith(label):
            tr.getparent().remove(tr)
            return True
    return False


def _docx():
    import docx
    return docx


def _runs(par):
    return [r for r in par._p if r.tag.endswith("}r")]


def _set_par(par, text, keep=0):
    """Текст абзаца: первые keep фрагментов не трогаем, в следующий пишем text, остальные убираем.
    Оформление берётся у того фрагмента, в который пишем."""
    runs = _runs(par)
    if len(runs) <= keep:
        par.add_run(text)
        return
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    tgt = runs[keep]
    for ch in list(tgt):
        if ch.tag != W + "rPr":
            tgt.remove(ch)
    t = tgt.makeelement(W + "t", {})
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    tgt.append(t)
    for r in runs[keep + 1:]:
        par._p.remove(r)


def _set_cell(cell, text, par=0):
    ps = cell.paragraphs
    while len(ps) <= par:
        cell.add_paragraph("")
        ps = cell.paragraphs
    _set_par(ps[par], text)


def _find_table(doc, first_cell_starts):
    for t in doc.tables:
        try:
            if _norm(t.cell(0, 0).text).startswith(_norm(first_cell_starts)):
                return t
        except Exception:
            continue
    return None


def _find_par(doc, starts):
    for p in doc.paragraphs:
        if _norm(p.text).startswith(_norm(starts)):
            return p
    return None


def _row_cells(row):
    out, seen = [], set()
    for c in row.cells:
        if id(c._tc) not in seen:
            seen.add(id(c._tc))
            out.append(c)
    return out


def _value_after(table, label):
    """Ячейка со значением: следующая после ячейки с подписью label."""
    for row in table.rows:
        cells = _row_cells(row)
        for i, c in enumerate(cells[:-1]):
            if _norm(c.text) == _norm(label):
                return cells[i + 1]
    return None


def check_templates(de_path, ru_path):
    """Подходят ли бланки: список того, что не найдено (пустой — всё на месте)."""
    docx = _docx()
    miss = []
    try:
        d = docx.Document(de_path)
        for what, ok in (("строка «INSPEKTIONSBERICHT №»", _find_par(d, "INSPEKTIONSBERICHT")),
                         ("таблица «Datum»", _find_table(d, "Datum")),
                         ("таблица «Name der Organisation»", _find_table(d, "Name der Organisation")),
                         ("таблица «Marke»", _find_table(d, "Marke")),
                         ("таблица «Kraftstoff»", _find_table(d, "Kraftstoff")),
                         ("таблица «Reifen»", _find_table(d, "Reifen")),
                         ("клетки VIN", _vin_table(d)),
                         ("схема автомобиля", _diagram_part(d))):
            if ok is None:
                miss.append("оригинал: " + what)
    except Exception as e:
        miss.append(f"оригинал не читается: {e}")
    try:
        r = docx.Document(ru_path)
        for what, ok in (("таблица «Номер документа»", _find_table(r, "Номер документа")),
                         ("таблица «Марка»", _find_table(r, "Марка"))):
            if ok is None:
                miss.append("перевод: " + what)
    except Exception as e:
        miss.append(f"перевод не читается: {e}")
    return miss


def _vin_table(doc):
    for t in doc.tables:
        try:
            if len(t.rows) == 1 and len(_row_cells(t.rows[0])) == 17:
                return t
        except Exception:
            continue
    return None


def _diagram_part(doc):
    """Картинка схемы в оригинале: самая широкая вставленная картинка."""
    best = None
    for el in doc.element.body.iter():
        if not el.tag.endswith("}inline") and not el.tag.endswith("}anchor"):
            continue
        ext = [x for x in el.iter() if x.tag.endswith("}extent")]
        blip = [x for x in el.iter() if x.tag.endswith("}blip")]
        if not ext or not blip:
            continue
        cx, cy = int(ext[0].get("cx", 0)), int(ext[0].get("cy", 0))
        rid = blip[0].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        if rid and cy and 1.6 < cx / cy < 2.4 and (best is None or cx > best[0]):
            best = (cx, rid)
    if best is None:
        return None
    try:
        return doc.part.related_parts[best[1]]
    except Exception:
        return None


def diagram_png(kind):
    return base64.b64decode(DIAGRAMS.get(kind) or DIAGRAMS["car"])


def _tire_runs(par_runs):
    """Образцы: обычный фрагмент текста и фрагмент с галочкой (картинкой)."""
    plain = draw = None
    for r in par_runs:
        has_draw = any(x.tag.endswith("}drawing") or x.tag.endswith("}pict") for x in r.iter())
        has_text = any(x.tag.endswith("}t") for x in r)
        if has_draw and draw is None:
            draw = r
        if has_text and not has_draw and plain is None:
            plain = r
    return plain, draw


def _fill_tires(cell, tires):
    """Резина: Sommer / Winter / Ganzjahresreifen — галочка и марка, либо «___»."""
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    pars = cell.paragraphs
    p_sw = next((p for p in pars if _norm(p.text).startswith("sommer")), None)
    p_all = next((p for p in pars if _norm(p.text).startswith("ganzjahres")), None)
    if p_sw is None:
        return
    plain, draw = _tire_runs(_runs(p_sw))
    if plain is None:
        return

    def text_run(text):
        r = copy.deepcopy(plain)
        for ch in list(r):
            if ch.tag != W + "rPr":
                r.remove(ch)
        t = r.makeelement(W + "t", {})
        t.text = text
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        r.append(t)
        return r

    def line(par, label, key):
        on = bool((tires.get(key) or {}).get("on"))
        brand = str((tires.get(key) or {}).get("brand") or "").strip()
        par.append(text_run(label + (f" ({brand})" if brand else "") + " "))
        if on and draw is not None:
            par.append(copy.deepcopy(draw))
        elif on:
            par.append(text_run("✓"))
        else:
            par.append(text_run("___"))

    for r in _runs(p_sw):
        p_sw._p.remove(r)
    line(p_sw._p, "Sommer", "summer")
    br = copy.deepcopy(plain)
    for ch in list(br):
        if ch.tag != W + "rPr":
            br.remove(ch)
    br.append(br.makeelement(W + "br", {}))
    p_sw._p.append(br)
    line(p_sw._p, "Winter", "winter")
    if p_all is not None:
        for r in _runs(p_all):
            p_all._p.remove(r)
        line(p_all._p, "Ganzjahresreifen", "all")


# ---------------------------------------------------------------- электромобили и гибриды

EV_TYPES = (("bev", "Elektro", "Электромобиль (BEV)"),
            ("phev", "Plug-in-Hybrid", "Подключаемый гибрид (PHEV)"),
            ("hev", "Vollhybrid", "Гибрид (HEV)"),
            ("mhev", "Mild-Hybrid", "Мягкий гибрид (MHEV)"))
# (ключ, подпись в оригинале, подпись в переводе, единица нем., единица рус.)
EV_FIELDS = (("capacity", "Batterie", "Ёмкость батареи (номинальная)", "kWh", "кВт·ч"),
             ("soh", "SOH", "Состояние батареи (SoH)", "%", "%"),
             ("capacity_now", "Restkapazität", "Остаточная ёмкость батареи", "kWh", "кВт·ч"),
             ("range", "Reichweite", "Запас хода при полном заряде", "km", "км"),
             ("kw", "E-Motor", "Мощность электродвигателя", "kW", "кВт"),
             ("cycles", "Ladezyklen", "Количество циклов заряда", "", ""),
             ("plug", "Ladeanschluss", "Разъём зарядки", "", ""))
# электромобиль: строки осмотра про ДВС называются по-своему (то же число строк — вёрстка бланка не едет)
EV_BEV_DE = (("Funktion des Motors", "Funktion des Elektromotors"),
             ("Funktion des Motors", "Funktion des Bordladegeräts"),
             ("Zustand der Antriebsriemen", "Zustand der Hochvoltleitungen"),
             ("Öllecks am Motor", "Dichtheit der Antriebseinheit"),
             ("Zustand des Kraftstoffsystems", "Zustand des Batteriegehäuses"),
             ("Zustand der Abgasanlage", "Zustand des Ladeanschlusses"),
             ("Funktion des Verbrennungsmotors", "Funktion des Hochvoltsystems"))
# электромобиль: тексты перевода, где в бланке речь о ДВС — (номер раздела, какой по счёту абзац в нём): текст
EV_BEV_RU = {
    (3, 0): "Проверены функции и состояние автомобиля в движении: работа электропривода, подвески, рулевого "
            "управления, электрооборудования, тормозной системы (включая рекуперацию), навигации и ключей. Все "
            "элементы управления функционируют исправно, посторонние шумы и отклонения в работе не выявлены. – В норме.",
    (7, 0): "Проведена проверка уровня технических жидкостей, состояния высоковольтных кабелей и разъёмов, системы "
            "охлаждения батареи и силовой электроники, наличия утечек. Отклонений не выявлено.",
    (7, 1): "Двигателя внутреннего сгорания в автомобиле нет: моторное масло, масляный, воздушный и топливный "
            "фильтры не применяются. – В норме.",
    (9, 0): "Проверены герметичность редуктора и привода, корпус и крепление высоковольтной батареи, тормозные "
            "магистрали, защитные элементы и днище. Следов повреждений и течей не обнаружено. – В норме.",
    (10, 0): "Проверена работа электропривода, высоковольтной батареи и основных электронных систем, включая ABS, "
             "ESP, подушки безопасности и климатическую систему. Выполнена сверка VIN-номера и показаний пробега "
             "с блоками управления. Несоответствий не выявлено. – В норме.",
}
EV_TITLE_RU = "Высоковольтная батарея и электропривод"


def ev_num(text):
    """Число из поля: «77,4» / «77.4 кВт» -> Decimal или None."""
    from decimal import Decimal, InvalidOperation
    m = re.search(r"\d+(?:[.,]\d+)?", str(text or "").replace("\u00a0", "").replace(" ", ""))
    if not m:
        return None
    try:
        return Decimal(m.group(0).replace(",", "."))
    except InvalidOperation:
        return None


def ev_show(text):
    """Число для документа: запятая, без хвостовых нулей; не число — как вписано."""
    n = ev_num(text)
    if n is None or not re.fullmatch(r"[\d\s.,\u00a0]+", str(text or "").strip()):
        return str(text or "").strip()
    return (f"{n:f}".rstrip("0").rstrip(".") if "." in f"{n:f}" else f"{n:f}").replace(".", ",")


def ev_rest(capacity, soh):
    """Остаточная ёмкость: номинальная × SoH. Пусто, если посчитать не из чего."""
    c, h = ev_num(capacity), ev_num(soh)
    if c is None or h is None or c <= 0 or not (0 < h <= 100):
        return ""
    from decimal import Decimal, ROUND_HALF_UP
    return ev_show(str((c * h / Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)))


def ev_on(data):
    ev = (data or {}).get("ev") or {}
    return ev if ev.get("on") else None


def ev_pairs(ev, lang):
    """Строки блока батареи: [(подпись, значение)] — только заполненное."""
    de = lang == "de"
    out = []
    typ = next((t for t in EV_TYPES if t[0] == ev.get("type")), None)
    if typ:
        out.append(("Antriebsart" if de else "Тип силовой установки", typ[1] if de else typ[2]))
    for key, lde, lru, ude, uru in EV_FIELDS:
        v = ev_show(ev.get(key))
        if v:
            unit = ude if de else uru
            out.append((lde if de else lru, f"{v} {unit}".strip() if re.fullmatch(r"[\d,]+", v) else v))
    if ev.get("no_faults"):
        out.append(("HV-Fehler", "keine") if de else ("Ошибки высоковольтной системы", "не выявлено"))
    return out


def ev_text_ru(ev):
    """Абзац перевода о батарее — только из того, что вписано."""
    hybrid = ev.get("type") in ("phev", "hev", "mhev")
    parts = ["Проведена диагностика высоковольтной батареи и " + ("гибридной силовой установки." if hybrid else "электропривода.")]
    facts = []
    for key, cap, unit in (("capacity", "номинальная ёмкость батареи", "кВт·ч"), ("soh", "состояние батареи (SoH)", "%"),
                           ("capacity_now", "остаточная ёмкость", "кВт·ч")):
        v = ev_show(ev.get(key))
        if v:
            facts.append(f"{cap} — {v} {unit}")
    if facts:
        parts.append(facts[0][0].upper() + facts[0][1:] + "".join(", " + f for f in facts[1:]) + ".")
    for key, cap, unit in (("range", "Запас хода при полном заряде", "км"), ("kw", "Мощность электродвигателя", "кВт"),
                           ("cycles", "Количество циклов заряда", ""), ("plug", "Разъём зарядки", "")):
        v = ev_show(ev.get(key))
        if v:
            parts.append(f"{cap} — {v} {unit}".strip() + ".")
    if ev.get("no_faults"):
        parts.append("Ошибок в высоковольтной системе не выявлено. – В норме.")
    return " ".join(parts)


def ev_ru_defaults(sections, bev):
    """Каким должен быть текст разделов перевода: {idx: текст} — для электромобиля вместо слов о ДВС."""
    out, seen = {}, {}
    for s in sections:
        m = re.match(r"^(\d+)\.", s["title"])
        if not m:
            continue
        n = int(m.group(1))
        k = seen.get(n, 0)
        seen[n] = k + 1
        if bev and (n, k) in EV_BEV_RU:
            out[s["idx"]] = EV_BEV_RU[(n, k)]
    return out


def _ev_table_de(d, base_tbl, sep_par, pairs):
    """Таблица батареи под таблицей двигателя: по три пары «подпись — значение» в строке, в том же оформлении."""
    import copy
    from docx.table import Table
    tbl = copy.deepcopy(base_tbl)
    trs = [x for x in tbl if x.tag == _WNS + "tr"]
    proto = trs[0]
    for tr in trs[1:]:
        tbl.remove(tr)
    widths = [1400, 1500] * 3
    grid = tbl.find(_WNS + "tblGrid")
    cols = [g for g in grid if g.tag == _WNS + "gridCol"] if grid is not None else []
    if len(cols) == 6:
        for g, w in zip(cols, widths):
            g.set(_WNS + "w", str(w))
    n_rows = (len(pairs) + 2) // 3
    rows = [proto] + [copy.deepcopy(proto) for _ in range(n_rows - 1)]
    for tr in rows[1:]:
        tbl.append(tr)
    for tr in rows:
        h = tr.find(_WNS + "trPr/" + _WNS + "trHeight")
        if h is not None:
            h.set(_WNS + "val", "340")
        tcs = [x for x in tr if x.tag == _WNS + "tc"]
        if len(tcs) == 6:
            for tc, w in zip(tcs, widths):
                tw = tc.find(_WNS + "tcPr/" + _WNS + "tcW")
                if tw is not None:
                    tw.set(_WNS + "w", str(w))
    if sep_par is not None:
        sep = copy.deepcopy(sep_par)
        for sz in sep.iter(_WNS + "sz", _WNS + "szCs"):
            sz.set(_WNS + "val", "6")                 # тонкая строка-разделитель: две таблицы подряд Word склеил бы
        base_tbl.addnext(sep)
        sep.addnext(tbl)
    else:
        base_tbl.addnext(tbl)
    t = Table(tbl, d)
    flat = [c for r in t.rows for c in _row_cells(r)]
    for i in range(len(flat) // 2):
        lab, val = pairs[i] if i < len(pairs) else ("", "")
        _set_cell(flat[2 * i], lab)
        _set_cell(flat[2 * i + 1], val)
    return t


def fill_de(template, data, out_path):
    """Немецкий оригинал. data — словарь из form_data(); возвращает out_path."""
    docx = _docx()
    d = docx.Document(template)
    ev = ev_on(data)
    p = _find_par(d, "INSPEKTIONSBERICHT")
    if p is not None:
        rs = _runs(p)
        _set_par(p, str(data.get("number", "")), keep=max(0, len(rs) - 1))
    t = _find_table(d, "Datum")
    if t is not None:
        _set_cell(_row_cells(t.rows[0])[-1], data.get("date", ""))
    t = _find_table(d, "Name der Organisation")
    if t is not None:
        _set_cell(_row_cells(t.rows[0])[-1], data.get("master", ""))
    t = _find_table(d, "Marke")
    if t is not None:
        for label, key in (("Marke", "brand"), ("Model", "model"), ("Baujahr des Fahrzeugs", "year"),
                           ("Farbe", "color_de"), ("Antrieb", "drive_de"), ("Getriebe", "gear_de"),
                           ("Karosserietyp", "body_de"), ("Anzahl der Sitzplätze", "seats"),
                           ("Anzahl der Türen", "doors")):
            c = _value_after(t, label)
            if c is not None:
                _set_cell(c, str(data.get(key, "")))
    p = _find_par(d, "Anzahl der Eigentümer")
    if p is not None:
        _set_par(p, str(data.get("owners", "") or "1"), keep=max(0, len(_runs(p)) - 1))
    p = _find_par(d, "Kilometerstand")
    if p is not None:
        rs = _runs(p)
        keep = 3 if len(rs) > 3 else max(0, len(rs) - 1)
        _set_par(p, (group_digits(data.get("mileage", "")) + " km").strip(), keep=keep)
    t = _vin_table(d)
    if t is not None:
        vin = clean_vin(data.get("vin", ""))
        for i, c in enumerate(_row_cells(t.rows[0])):
            _set_cell(c, vin[i] if i < len(vin) else "")
    t = _find_table(d, "Kraftstoff")
    if t is not None:
        if ev:                                        # блок батареи — отдельной таблицей сразу под двигателем
            pairs = ev_pairs(ev, "de")
            if pairs and len([x for x in t._tbl if x.tag == _WNS + "tr"]) == 1 and len(_row_cells(t.rows[0])) == 6:
                nxt = t._tbl.getnext()
                sep = nxt if nxt is not None and nxt.tag == _WNS + "p" and not _tc_text(nxt) else None
                try:
                    _ev_table_de(d, t._tbl, sep, pairs)
                    # место под новую таблицу: строка двигателя ниже, одна из двух пустых строк над ней убрана —
                    # первая страница бланка остаётся первой страницей
                    h = t._tbl.find(_WNS + "tr/" + _WNS + "trPr/" + _WNS + "trHeight")
                    if h is not None:
                        h.set(_WNS + "val", "430")
                    p1 = t._tbl.getprevious()
                    p2 = p1.getprevious() if p1 is not None else None
                    if all(x is not None and x.tag == _WNS + "p" and not _tc_text(x)
                           and x.find(".//" + _WNS + "drawing") is None for x in (p1, p2)):
                        p1.getparent().remove(p1)
                    # и до двух пустых строк перед разрывом страницы — иначе разрыв уезжает на пустую страницу
                    el, brk = t._tbl.getnext(), None
                    while el is not None and brk is None:
                        if el.tag == _WNS + "p" and any(b.get(_WNS + "type") == "page" for b in el.iter(_WNS + "br")):
                            brk = el
                        el = el.getnext()
                    for _ in range(2):
                        prev = brk.getprevious() if brk is not None else None
                        if (prev is not None and prev.tag == _WNS + "p" and not _tc_text(prev)
                                and prev.find(".//" + _WNS + "drawing") is None and prev.find(".//" + _WNS + "br") is None):
                            prev.getparent().remove(prev)
                except Exception:
                    pass
        hp = str(data.get("hp", "")).strip()
        vol = volume_de(data.get("liters"), data.get("ccm"))
        for label, val in (("Kraftstoff", data.get("fuel_de", "")),
                           ("Hubraum", vol),
                           ("Anzahl der PS.", hp)):
            c = _value_after(t, label)
            if c is not None:
                _set_cell(c, val)
        if not hp:                                    # мощность не указана — графы в акте нет вовсе
            _drop_pair(t, "Anzahl der PS")
        if ev and ev.get("type") == "bev" and not vol:
            _drop_pair(t, "Hubraum")                  # у электромобиля объёма двигателя нет — графы тоже нет
    if ev and ev.get("type") == "bev":                # строки осмотра про ДВС — по-электромобильному
        todo = list(EV_BEV_DE)
        for tb in d.tables:
            if len(tb.rows) < 20:
                continue
            for row in tb.rows:
                cells = _row_cells(row)
                for c in cells[:2]:
                    hit = next((k for k, (old, _new) in enumerate(todo) if c.text.strip() == old), None)
                    if hit is not None:
                        _set_cell(c, todo.pop(hit)[1])
                        break
    t = _find_table(d, "Reifen")
    if t is not None:
        _fill_tires(t.cell(0, 0), data.get("tires") or {})
        try:
            _set_cell(t.cell(0, 1), data.get("comment_de") or "-", par=1)
            _set_cell(t.cell(len(t.rows) - 1, 1), data.get("start_de") or "-", par=1)
        except Exception:
            pass
    part = _diagram_part(d)
    if part is not None:
        part._blob = diagram_png(data.get("kind", "car"))
    d.save(out_path)
    return out_path


def ru_sections(template):
    """Тексты русского акта, которые можно править: [{idx, title, text}] — абзацы после заголовков разделов."""
    docx = _docx()
    r = docx.Document(template)
    out, title, started = [], "", False
    for i, p in enumerate(r.paragraphs):
        t = p.text.strip()
        if not t:
            continue
        if re.match(r"^\d+\.\s", t) or _norm(t) == "заключение":
            n = int(re.match(r"^(\d+)", t).group(1)) if t[0].isdigit() else 99
            started = started or n >= 3
            title = t
            continue
        if started:
            out.append({"idx": i, "title": title, "text": t})
    return out


def fill_ru(template, data, out_path, texts=None):
    """Русский перевод: табличка первой страницы и (если правили) тексты разделов. texts: {idx: текст}."""
    import copy
    docx = _docx()
    r = docx.Document(template)
    ev = ev_on(data)
    t = _find_table(r, "Номер документа")
    if t is not None:
        for label, val in (("Номер документа", str(data.get("number", ""))), ("Дата", data.get("date", ""))):
            c = _value_after(t, label)
            if c is not None:
                _set_cell(c, val)
    t = _find_table(r, "Марка")
    if t is not None:
        km = group_digits(data.get("mileage", ""))
        hp = str(data.get("hp", "")).strip()
        for label, val in (("Марка", data.get("brand", "")), ("Модель", data.get("model", "")),
                           ("Год выпуска", str(data.get("year", ""))), ("Цвет", data.get("color_ru", "")),
                           ("Привод", data.get("drive_ru", "")), ("Коробка передач", data.get("gear_ru", "")),
                           ("Тип кузова", data.get("body_ru", "")), ("Количество сидений", str(data.get("seats", ""))),
                           ("Количество дверей", str(data.get("doors", ""))),
                           ("Количество владельцев", str(data.get("owners", "") or "1")),
                           ("Пробег", f"{km} км" if km else ""), ("VIN", clean_vin(data.get("vin", ""))),
                           ("Тип топлива", data.get("fuel_ru", "")),
                           ("Объём двигателя", volume_ru(data.get("liters"), data.get("ccm"))),
                           ("Мощность", f"{hp} л. с." if hp else "")):
            c = _value_after(t, label)
            if c is not None:
                _set_cell(c, str(val))
        proto = copy.deepcopy(t.rows[len(t.rows) - 1]._tr) if ev and len(t.rows) else None
        if not hp:                                    # мощность не указана — строки в переводе нет
            _drop_row(t, "Мощность")
        if ev and ev.get("type") == "bev" and not volume_ru(data.get("liters"), data.get("ccm")):
            _drop_row(t, "Объём двигателя")
        if proto is not None:                         # строки батареи — в конец таблицы автомобиля
            from docx.table import _Row
            for label, val in ev_pairs(ev, "ru"):
                tr = copy.deepcopy(proto)
                t._tbl.append(tr)
                cells = _row_cells(_Row(tr, t))
                if len(cells) >= 2:
                    _set_cell(cells[0], label)
                    _set_cell(cells[-1], val)
    pars = r.paragraphs
    for idx, text in (texts or {}).items():
        try:
            p = pars[int(idx)]
            if p.text.strip() != str(text).strip():
                _set_par(p, str(text).strip())
        except Exception:
            continue
    body_text = str((ev or {}).get("text_ru") or "").strip()
    if ev and body_text:                              # отдельный раздел о батарее — перед «Заключением»
        heads = [(i, p) for i, p in enumerate(pars) if re.match(r"^\d+\.\s", p.text.strip())]
        if heads and heads[-1][0] + 1 < len(pars):
            i, hp_ = heads[-1]
            num = int(re.match(r"^(\d+)", hp_.text.strip()).group(1)) + 1
            tp_ = next((p for p in pars[i + 1:] if p.text.strip()), None)
            end = next((p for p in pars[i + 1:] if _norm(p.text) == "заключение"), None)
            if tp_ is not None:
                h2, t2 = copy.deepcopy(hp_._p), copy.deepcopy(tp_._p)
                if end is not None:
                    end._p.addprevious(h2)
                else:
                    pars[-1]._p.addnext(h2)
                h2.addnext(t2)
                from docx.text.paragraph import Paragraph
                _set_par(Paragraph(h2, hp_._parent), f"{num}. {EV_TITLE_RU}")
                _set_par(Paragraph(t2, tp_._parent), body_text)
    r.save(out_path)
    return out_path


# ---------------------------------------------------------------- почерк мастера

def glyphs_missing(text, glyphs):
    """Каких знаков из text нет в почерке мастера."""
    return sorted(set(ch for ch in str(text) if ch != " " and not (glyphs or {}).get(ch)))


def hand_layout(text, glyphs, height, seed=0, pen=None):
    """Разложить строку почерком мастера. Возвращает (штрихи, ширина, высота):
    штрихи — [[(x, y, толщина), …], …] в пикселях. Каждый раз чуть иначе, как у живой руки."""
    rnd = random.Random(seed)
    pen_w = float(pen or max(1.0, height * 0.062))
    strokes, x = [], height * 0.12
    slant = rnd.uniform(-0.03, 0.03)
    for ch in str(text):
        if ch == " ":
            x += height * 0.32
            continue
        g = (glyphs or {}).get(ch)
        if not g:
            continue
        xs = [p[0] for st in g for p in st]
        ys = [p[1] for st in g for p in st]
        if not xs:
            continue
        gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
        sc = height * rnd.uniform(0.95, 1.05)
        ang = rnd.uniform(-0.035, 0.035) + slant
        ca, sa = math.cos(ang), math.sin(ang)
        cx, cy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
        dy = height * rnd.uniform(-0.035, 0.035)
        w = pen_w * rnd.uniform(0.92, 1.08)
        for st in g:
            pts = []
            for px, py in st:
                ux, uy = (px - cx) * sc, (py - cy) * sc
                rx, ry = ux * ca - uy * sa, ux * sa + uy * ca
                pts.append((x + (gx1 - gx0) * sc / 2 + rx, cy * height + dy + ry, w))
            if pts:
                strokes.append(pts)
        x += (gx1 - gx0) * sc + height * rnd.uniform(0.07, 0.13)
    return strokes, x + height * 0.05, height * 1.1


PERCENT_BOXES = ("b1", "b4", "b14", "b15")        # окошки у колёс: износ дисков/колодок в процентах


def percent_value(text):
    """«20» → «20%» для окошек с процентами; прочерк, код и уже готовое значение не трогаются."""
    t = " ".join(str(text or "").split())
    if re.fullmatch(r"\d{1,3}", t):
        return t + "%"
    m = re.fullmatch(r"(\d{1,3})\s*%", t)
    return m.group(1) + "%" if m else t


def lkp_places(page_rect_of_diagram, kind):
    """Окошки и колёса на странице PDF: [(имя, x0, y0, x1, y1)] по прямоугольнику схемы (x0, y0, x1, y1)."""
    X0, Y0, X1, Y1 = page_rect_of_diagram
    w, h = X1 - X0, Y1 - Y0
    m = LKP.get(kind) or LKP["car"]
    out = []
    for i, b in enumerate(m["boxes"]):
        out.append((f"b{i + 1}", X0 + b[0] * w, Y0 + b[1] * h, X0 + b[2] * w, Y0 + b[3] * h))
    for i, b in enumerate(m["wheels"]):
        out.append((f"w{i + 1}", X0 + b[0] * w, Y0 + b[1] * h, X0 + b[2] * w, Y0 + b[3] * h))
    return out


def find_diagram(pdf_doc):
    """Где в PDF лежит схема: (номер страницы, (x0, y0, x1, y1)) или None."""
    best = None
    for i in range(pdf_doc.page_count):
        try:
            infos = pdf_doc[i].get_image_info()
        except Exception:
            continue
        for im in infos:
            x0, y0, x1, y1 = im["bbox"]
            w, h = x1 - x0, y1 - y0
            if h > 0 and w > 250 and 1.6 < w / h < 2.4 and (best is None or w > best[2]):
                best = (i, (x0, y0, x1, y1), w)
    return (best[0], best[1]) if best else None


# ---------------------------------------------------------------- перевод через ИИ

AI_SYSTEM = ("Ты переводчик автомобильных актов осмотра. Переводи точно и коротко, термины — как принято "
             "в автосервисе. Ничего не добавляй от себя. Ответ — только JSON-массив строк той же длины, "
             "в том же порядке, без пояснений.")


def ai_translate(texts, to, chat, status=None, cancel=None):
    """Перевести список строк на to ('ru' / 'de') через ИИ. chat — функция stamp_ai.chat."""
    import json
    texts = [str(t) for t in texts]
    if not any(t.strip() for t in texts):
        return list(texts)
    lang = {"ru": "русский", "pl": "польский"}.get(to, "немецкий")
    ask = f"Переведи на {lang} каждую строку массива:\n" + json.dumps(texts, ensure_ascii=False)
    ans, _prov, _model = chat(AI_SYSTEM, ask, max_tokens=1500, status=status, cancel=cancel)
    m = re.search(r"\[.*\]", ans or "", re.S)
    if not m:
        raise ValueError("ИИ ответил не списком — попробуйте ещё раз")
    out = json.loads(m.group(0))
    if not isinstance(out, list) or len(out) != len(texts):
        raise ValueError("ИИ вернул другое число строк — попробуйте ещё раз")
    return [str(x).strip() for x in out]


# ---------------------------------------------------------------- самопроверка

def _selftest_ev():
    assert ev_show("77.40") == "77,4" and ev_show("92") == "92" and ev_show("CCS / Typ 2") == "CCS / Typ 2" and ev_show("") == ""
    assert ev_rest("77,4", "92") == "71,2" and ev_rest("", "92") == "" and ev_rest("77", "130") == "" and ev_rest("60", "100") == "60"
    ev = {"on": True, "type": "bev", "capacity": "77", "soh": "92", "capacity_now": "70.8", "range": "410", "no_faults": True}
    assert ev_pairs(ev, "de") == [("Antriebsart", "Elektro"), ("Batterie", "77 kWh"), ("SOH", "92 %"),
                                  ("Restkapazität", "70,8 kWh"), ("Reichweite", "410 km"), ("HV-Fehler", "keine")]
    assert ev_pairs(ev, "ru")[1] == ("Ёмкость батареи (номинальная)", "77 кВт·ч") and ev_pairs({"on": True}, "ru") == []
    t = ev_text_ru(ev)
    assert "SoH) — 92 %" in t and "410 км" in t and t.endswith("– В норме.") and "циклов" not in t
    assert "В норме" not in ev_text_ru({"type": "hev", "soh": "88"}) and "гибридной" in ev_text_ru({"type": "hev"})
    assert ev_on({"ev": {"on": False, "soh": "9"}}) is None and ev_on({}) is None


def selftest():
    _selftest_ev()
    """Проверка без бланков: словарь, форматы, почерк, схемы."""
    assert translate("color", "grau", "ru") == "Серый" and translate("gear", "акпп", "de") == "Automatik"
    assert translate("color", "небесный", "de") is None and translate("fuel", "", "ru") == ""
    assert translate("drive", "Vorderradantrieb", "ru") == "Передний" and translate("drive", "передний", "de") == "Frontantrieb"
    assert translate("gear", "Automatikgetriebe", "ru") == "АКПП" and translate("gear", "АКПП", "de") == "Automatik"
    assert variants("drive", 1) == ["Полный", "Передний", "Задний"] and "Vorderradantrieb" in variants("drive", 0)
    keep = dict(EXTRA)
    try:
        assert learn("body", "Roadster", "Родстер") and not learn("body", "suv", "кроссовер") and not learn("body", "Crossover", "Кроссовер")
        assert translate("body", "Кроссовер", "de") == "Crossover" and variants("body", 0).count("SUV") == 1 and translate("body", "SUV", "ru") == "Внедорожник"
        assert learn("color", "Himmelblau", "Небесный") and translate("color", "небесный", "de") == "Himmelblau"
    finally:
        EXTRA.clear()
        EXTRA.update(keep)
    assert percent_value("20") == "20%" and percent_value("20 %") == "20%" and percent_value("-/-") == "-/-" and percent_value("") == ""
    assert percent_value("13A") == "13A" and all(n in [x[0] for x in lkp_places((0, 0, 1, 1), k)] for k, _t in KIND_TITLES for n in PERCENT_BOXES)
    assert group_digits("53997") == "53 997" and group_digits("1598") == "1 598" and group_digits("997") == "997"
    assert volume_de("1,6", "1598") == "1.6 (1 598 cm³)" and volume_ru("1.6", "1598") == "1.6 л"
    assert clean_vin("u5yp-v81g bpl097231") == "U5YPV81GBPL097231" and not vin_problem("U5YPV81GBPL097231")
    assert vin_problem("U5YPV81GBPL09723") and vin_problem("O5YPV81GBPL097231")
    for kind, _ in KIND_TITLES:
        assert len(LKP[kind]["boxes"]) == 17 and len(LKP[kind]["wheels"]) == 4
        assert diagram_png(kind)[:4] == b"\x89PNG"
    g = {"1": [[(0.4, 0.1), (0.4, 0.9)]], "2": [[(0.2, 0.2), (0.6, 0.2), (0.2, 0.9), (0.6, 0.9)]]}
    st, w, h = hand_layout("121", g, 40, seed=3)
    st2, _, _ = hand_layout("121", g, 40, seed=4)
    assert len(st) == 3 and w > 20 and st != st2 and glyphs_missing("12%", g) == ["%"]
    assert len(lkp_places((0, 0, 200, 100), "van")) == 21
    return True
