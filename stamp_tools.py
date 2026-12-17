# -*- coding: utf-8 -*-
"""Инструменты для заполнения документов: регистр текста, конвертеры валют,
сумма прописью в рублях, перевод л.с. ⇄ кВт. Без Qt.

Курсы валют: официальные Нацбанка РБ на дату (по умолчанию) или как показывает Google;
любой курс можно вписать вручную.
"""
import datetime
import json
import time
import re
import urllib.request

import stamp_word as _W

# ---------------------------------------------------------------- регистр текста

def to_upper(s):
    return str(s or "").upper()


def to_lower(s):
    return str(s or "").lower()


def to_title(s):
    """Каждое Слово С Заглавной (дефис и кавычки тоже начинают слово)."""
    return re.sub(r"[^\W\d_]+", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), str(s or ""), flags=re.UNICODE)


def to_sentence(s):
    """Как в предложении: первая буква каждого предложения заглавная, остальные строчные."""
    s = str(s or "").lower()
    return re.sub(r"(^|[.!?…]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), s, flags=re.UNICODE)


def to_invert(s):
    """Поменять регистр каждой буквы местами."""
    return str(s or "").swapcase()


CASE_MODES = [("upper", "ВСЕ ЗАГЛАВНЫЕ", to_upper), ("lower", "все строчные", to_lower),
              ("sentence", "Как в предложении", to_sentence), ("title", "Каждое Слово", to_title),
              ("invert", "иНВЕРСИЯ", to_invert)]


# ---------------------------------------------------------------- сумма прописью (рубли)

def rub_in_words(value, currency="RUB"):
    """«49482,39» → «Сорок девять тысяч четыреста восемьдесят два рубля 39 копеек».

    currency: RUB — рубль/копейка, BYN — белорусский рубль/копейка, EUR — евро/цент."""
    parsed = _W.parse_number(value)
    if parsed is None:
        return ""
    rub, kop = parsed
    units = {
        "RUB": (("рубль", "рубля", "рублей"), ("копейка", "копейки", "копеек")),
        "BYN": (("белорусский рубль", "белорусских рубля", "белорусских рублей"),
                ("копейка", "копейки", "копеек")),
        "EUR": (("евро", "евро", "евро"), ("цент", "цента", "центов")),
    }.get(str(currency).upper(), (("рубль", "рубля", "рублей"), ("копейка", "копейки", "копеек")))
    words = _W.number_words(rub, capital=True)
    r_unit = _W._plural(rub, units[0])
    k_unit = _W._plural(kop, units[1])
    return f"{words} {r_unit} {kop:02d} {k_unit}"


# ---------------------------------------------------------------- л.с. ⇄ кВт

HP_TO_KW = 0.735498750

def hp_to_kw(value, decimals=2):
    n = _num(value)
    return "" if n is None else _fmt(n * HP_TO_KW, decimals)


def kw_to_hp(value, decimals=2):
    n = _num(value)
    return "" if n is None else _fmt(n / HP_TO_KW, decimals)


# ---------------------------------------------------------------- валюты

NBRB = "https://api.nbrb.by/exrates/rates/{cur}?parammode=2"
CBR = "https://www.cbr-xml-daily.ru/daily_json.js"


def _nbrb(cur, on_date=None):
    """Официальный курс НБ РБ: (рублей BYN за 1 единицу, дата). on_date — datetime.date."""
    url = NBRB.format(cur=cur)
    if on_date:
        url += "&ondate=%04d-%d-%d" % (on_date.year, on_date.month, on_date.day)
    with urllib.request.urlopen(url, timeout=12) as r:
        d = json.loads(r.read().decode("utf-8"))
    rate = float(d["Cur_OfficialRate"]) / float(d.get("Cur_Scale") or 1)
    return rate, str(d.get("Date", ""))[:10]


GOOGLE = "https://www.google.com/finance/quote/{a}-{b}"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/126.0 Safari/537.36")


def google_price(html, a, b):
    """Курс пары из страницы Google Финансов — то самое число, что Google показывает в поиске."""
    m = re.search(r'"%s / %s",\d+,null,\[([0-9]+(?:\.[0-9]+)?(?:[eE][-+]?\d+)?)' % (a, b), html)
    if not m:
        m = re.search(r'data-source="%s" data-target="%s" data-last-price="([0-9.]+)"' % (a, b), html)
    if not m:
        raise ValueError("на странице Google нет курса %s/%s" % (a, b))
    v = float(m.group(1))
    if v <= 0:
        raise ValueError("нулевой курс")
    return v


_GOOGLE_DOWN = [0.0]                                     # когда Google последний раз не пустил — 10 минут не стучимся


def _google(a, b):
    if time.time() - _GOOGLE_DOWN[0] < 600:
        raise ValueError("Google не пускает программы (проверка «Verifying…»)")
    req = urllib.request.Request(GOOGLE.format(a=a, b=b), headers={"User-Agent": _UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception:
        _GOOGLE_DOWN[0] = time.time()
        raise
    if "sgsync" in html or "<title>Verifying" in html:  # с декабря 2026 Google требует проверку JavaScript
        _GOOGLE_DOWN[0] = time.time()
        raise ValueError("Google не пускает программы (проверка «Verifying…»)")
    return google_price(html, a, b)


YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{a}{b}=X?range=1d&interval=1d"
ERAPI = "https://open.er-api.com/v6/latest/USD"


def _yahoo_raw(a, b):
    req = urllib.request.Request(YAHOO.format(a=a, b=b), headers={"User-Agent": _UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        meta = json.loads(r.read().decode("utf-8"))["chart"]["result"][0]["meta"]
    v = float(meta.get("regularMarketPrice") or 0)
    if v <= 0:
        raise ValueError("нет курса %s/%s" % (a, b))
    return v


def _yahoo(a, b):
    """Биржевой курс (тот же рынок, что у Google). Мелкий курс (1 ₽ в €) Yahoo даёт всего с 4 знаками —
    тогда точнее через обратную пару; нет пары вовсе — через евро или доллар."""
    direct = inv = None
    try:
        direct = _yahoo_raw(a, b)
    except Exception:
        pass
    if direct is None or direct < 10:
        try:
            inv = 1.0 / _yahoo_raw(b, a)
        except Exception:
            pass
    if inv is not None and (direct is None or direct < 10):
        return inv
    if direct is not None:
        return direct
    for via in ("EUR", "USD"):
        if via in (a, b):
            continue
        try:
            return _yahoo(a, via) * _yahoo(via, b)
        except Exception:
            pass
    raise ValueError("нет курса %s/%s" % (a, b))


_ERAPI = {}


def _erapi(a, b):
    """Запасной: exchangerate-api (обновляется раз в сутки)."""
    if time.time() - _ERAPI.get("t", 0) > 1800:
        req = urllib.request.Request(ERAPI, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            _ERAPI.update(rates=json.loads(r.read().decode("utf-8"))["rates"], t=time.time())
    rt = _ERAPI["rates"]
    return float(rt[b]) / float(rt[a])


def _market(a, b):
    """(курс, откуда): Google → Yahoo Finance → exchangerate-api."""
    errs = []
    for name, fn in (("Google", _google), ("Yahoo Finance", _yahoo), ("exchangerate-api", _erapi)):
        try:
            v = fn(a, b)
            if v > 0:
                return v, name
        except Exception as e:
            errs.append(f"{name}: {e}")
    raise ValueError("; ".join(errs))


def fetch_rates(on_date=None, source="nbrb"):
    """Курсы валют. source: google — как показывает Google сейчас; nbrb — официальный Нацбанка РБ на дату.
    Возвращает {eur_byn, rub_byn, rub_eur, date, source}: сколько второй валюты за 1 единицу первой.
    Бросает RateError, если получить не удалось."""
    if source == "google":
        try:
            (eur_byn, s1), (rub_byn, s2), (rub_eur, s3) = _market("EUR", "BYN"), _market("RUB", "BYN"), _market("RUB", "EUR")
        except Exception as e:
            raise RateError(str(e))
        return {"eur_byn": eur_byn, "rub_byn": rub_byn, "rub_eur": rub_eur,
                "date": datetime.date.today().strftime("%d.%m.%Y"), "source": " / ".join(dict.fromkeys((s1, s2, s3)))}
    try:
        eur_byn, d1 = _nbrb("EUR", on_date)
        rub_byn, d2 = _nbrb("RUB", on_date)
    except Exception as e:
        raise RateError(str(e))
    if eur_byn <= 0 or rub_byn <= 0:
        raise RateError("нулевой курс")
    d = d1 or d2
    try:
        d = datetime.date.fromisoformat(d).strftime("%d.%m.%Y")
    except Exception:
        pass
    return {"eur_byn": eur_byn, "rub_byn": rub_byn, "rub_eur": rub_byn / eur_byn,
            "date": d, "source": "Нацбанк РБ"}


class RateError(Exception):
    """Не удалось получить курс (нет интернета или сервис недоступен)."""


# валюты для произвольного пересчёта: (код, название, знак)
CURRENCIES = (("RUB", "Российский рубль", "₽"), ("BYN", "Белорусский рубль", "Br"), ("EUR", "Евро", "€"),
              ("USD", "Доллар США", "$"), ("CNY", "Китайский юань", "¥"), ("PLN", "Польский злотый", "zł"),
              ("KZT", "Казахстанский тенге", "₸"), ("GBP", "Фунт стерлингов", "£"), ("CHF", "Швейцарский франк", "Fr"),
              ("JPY", "Японская иена", "¥"), ("KRW", "Южнокорейская вона", "₩"), ("AED", "Дирхам ОАЭ", "AED"),
              ("TRY", "Турецкая лира", "₺"), ("GEL", "Грузинский лари", "₾"), ("UAH", "Украинская гривна", "₴"),
              ("AMD", "Армянский драм", "֏"), ("KGS", "Киргизский сом", "сом"), ("CZK", "Чешская крона", "Kč"),
              ("SEK", "Шведская крона", "kr"), ("NOK", "Норвежская крона", "kr"))
CUR_SIGN = {c: sign for c, _n, sign in CURRENCIES}


def fetch_pair(a, b, on_date=None, source="google"):
    """Курс любой пары: сколько валюты b за 1 единицу a. {rate, date, source}. Бросает RateError.
    google — как показывает Google сейчас (нет прямой пары — через доллар); nbrb — через официальные курсы НБ РБ на дату."""
    a, b = str(a).upper(), str(b).upper()
    today = datetime.date.today().strftime("%d.%m.%Y")
    if a == b:
        return {"rate": 1.0, "date": today, "source": ""}
    if source == "google":
        try:
            rate, src = _market(a, b)
        except Exception as e:
            raise RateError(str(e))
        return {"rate": rate, "date": today, "source": src}
    try:
        d = ""
        if a == "BYN":
            ra = 1.0
        else:
            ra, d = _nbrb(a, on_date)
        if b == "BYN":
            rb = 1.0
        else:
            rb, d2 = _nbrb(b, on_date)
            d = d or d2
    except Exception as e:
        raise RateError(str(e))
    if ra <= 0 or rb <= 0:
        raise RateError("нулевой курс")
    try:
        d = datetime.date.fromisoformat(d).strftime("%d.%m.%Y")
    except Exception:
        d = d or today
    return {"rate": ra / rb, "date": d, "source": "Нацбанк РБ"}


def fmt_rate(rate):
    """Курс для показа: крупный — четыре знака, мелкий (1 ₽ в €) — шесть значащих."""
    try:
        r = float(rate)
    except (TypeError, ValueError):
        return ""
    if r <= 0:
        return ""
    if r >= 1:
        return fmt_plain(r, 4)
    dec = 4
    while dec < 12 and r * 10 ** dec < 100000:
        dec += 1
    return ("%.*f" % (dec, r)).rstrip("0").rstrip(".")


def convert(amount, rate, decimals=2):
    """Сумма × курс. amount и rate — числа или строки с запятой/точкой."""
    a, r = _num(amount), _num(rate)
    if a is None or r is None:
        return ""
    return _fmt(a * r, decimals)


def percent(part, whole, decimals=2):
    """part / whole × 100 % (жёлтое ÷ синее). «42,62»."""
    p, w = _num(part), _num(whole)
    if p is None or w is None or w == 0:
        return ""
    return _fmt(p / w * 100.0, decimals)


# ---------------------------------------------------------------- числа

def _num(value):
    """«14 587,54» / «14587.54» → float. None, если не число."""
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[\s  ]", "", str(value or "")).replace(",", ".")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return None
    return float(s)


def _fmt(n, decimals=2):
    """Число → «14 587,54» (пробел по тысячам, запятая)."""
    s = f"{round(float(n), decimals):,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",")


def fmt_plain(n, decimals=2):
    """Число → «14587.54» (точка, без разделителей) — как в полях ТПО."""
    v = _num(n)
    return "" if v is None else f"{round(v, decimals):.{decimals}f}"


# ---------------------------------------------------------------- самопроверка

def selftest():
    assert to_upper("Молчанов") == "МОЛЧАНОВ" and to_lower("АБВ") == "абв"
    assert to_title("молчанов дмитрий") == "Молчанов Дмитрий"
    assert to_title("мерседес-бенц glb") == "Мерседес-Бенц Glb"
    assert to_sentence("первое. второе предложение") == "Первое. Второе предложение"
    assert to_invert("аБв") == "АбВ"
    assert rub_in_words("49482,39") == "Сорок девять тысяч четыреста восемьдесят два рубля 39 копеек"
    assert rub_in_words("21090.50") == "Двадцать одна тысяча девяносто рублей 50 копеек"
    assert rub_in_words("1,01") == "Один рубль 01 копейка"
    assert rub_in_words("0,00") == "Ноль рублей 00 копеек"
    assert rub_in_words("нет") == ""
    assert rub_in_words("100", "EUR") == "Сто евро 00 центов"
    assert hp_to_kw("249") == "183,14" and kw_to_hp("183.14") == "249,00"
    assert hp_to_kw("бек") == ""
    assert convert("14587.54", "3.392") == "49 480,94"
    assert convert("100", "3,40") == "340,00"
    assert percent("21090.50", "49482.39") == "42,62"
    page = '[3.3115,0.035,0.0107,4,4,5]]]]],null,0,3.3419,"EUR / BYN",86400,3,["EUR","BYN"]] x "EUR / BYN",3,null,[3.3115,-0.03,-0.9,4,4,2],null,3.34'
    assert google_price(page, "EUR", "BYN") == 3.3115
    assert google_price('"RUB / EUR",3,null,[0.01095211,2.7E-4,0.02', "RUB", "EUR") == 0.01095211
    try:
        google_price("пусто", "EUR", "BYN")
        raise AssertionError("должно было не найтись")
    except ValueError:
        pass
    assert percent("1", "0") == ""
    assert _num("14 587,54") == 14587.54 and _num("14587.54") == 14587.54 and _num("x") is None
    assert fmt_plain("14 587,54") == "14587.54" and _fmt(1234567.8) == "1 234 567,80"
    return True
