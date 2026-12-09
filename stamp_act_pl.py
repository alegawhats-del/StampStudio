"""Польский акт осмотра (Protokół oględzin): оригинал с крестиками и перевод на русский.

Бланки идут с программой (stamp_act_pl_kit). Оригинал заполняется по местам бланка: значения в ячейках,
крестики — переключением флажков Word. Перевод собирается строками «что проверено – результат».
Модуль не зависит от Qt и проверяется сам: python stamp_act_pl.py"""
import copy
import random
import re

from docx import Document
from docx.oxml.ns import qn

KIT_FILES = {"pl": "act_pl.docx", "ru": "act_pl_ru.docx"}
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
ON, OFF = "☒", "☐"

PLACE, ADDRESS, OWNER = "Warszawa", "ul. Powazkowska 12", "-"
CONCLUSION_RU = ("Автомобиль прошёл полную техническую проверку и осмотр. Серьёзных замечаний не выявлено. "
                 "Техническое состояние соответствует пробегу, эксплуатационных ограничений нет.")

# (ключ, как в бланке, по-русски) — порядок как в бланке
TYPES = [("car", "Samochód osobowy", "Легковой автомобиль"), ("suv", "Samochód terenowy", "Внедорожник"),
         ("bus", "Mikrobus", "Микроавтобус"), ("van", "Samochód dostawczy", "Грузовой фургон")]
BODIES = [("sedan", "Sedan", "Седан"), ("coupe", "Kupé", "Купе"), ("pickup", "Pickup", "Пикап"),
          ("crew", "Kabina z 2 rzędami siedzeń", "Двойная кабина"), ("hatch", "Hatchback", "Хэтчбек"),
          ("cabrio", "Kabriolet", "Кабриолет"), ("furgon", "Furgon", "Фургон"), ("kombi", "Kombi", "Универсал"),
          ("roadster", "Rodster", "Родстер"), ("autobus", "Autobus", "Автобус"), ("cross", "Crossover", "Кроссовер")]
STATES = [("new", "Nowy", "Новый"), ("vgood", "Bardzo dobry", "Очень хорошее"), ("good", "Dobry", "Хорошее"),
          ("ok", "Zadowalający", "Удовлетворительное"), ("bad", "Niezadowalający", "Неудовлетворительное"),
          ("unfit", "Nienadający się do eksploatacji", "Непригоден к эксплуатации")]
FUELS = [("petrol", "Benzyna", "Бензин"), ("diesel", "Olej napędowy", "Дизель"), ("hybrid", "Hybryda", "Гибрид"),
         ("electric", "Elektryczny", "Электро"), ("lpg", "Gaz, benzyna", "Газ / бензин")]
GEARS = [("auto", "Automatyczna", "АКПП"), ("manual", "Mechaniczna", "МКПП"), ("cvt", "Variator", "Вариатор"),
         ("robot", "Robot", "Робот")]
KIT = [("keys", "Drugi komplet kluczyków", "Второй комплект ключей"), ("jack", "Podnośnik", "Домкрат"),
       ("book", "Książka serwisowa", "Сервисная книжка"), ("tools", "Zestaw narzędzi", "Набор инструментов"),
       ("spare", "Koło zapasowe", "Запасное колесо"), ("aid", "Apteczka", "Аптечка"),
       ("triangle", "Trójkąt ostrzegawczy", "Знак аварийной остановки")]
KIT_DEFAULT = ("keys", "jack", "spare", "aid", "triangle")

ZONES = [("Tylny błotnik (lewa strona)", "Заднее крыло (левая сторона)"), ("Tylne drzwi (lewa strona)", "Задняя дверь (левая сторона)"),
         ("Przednie drzwi (lewa strona)", "Передняя дверь (левая сторона)"), ("Przedni błotnik (lewa strona)", "Переднее крыло (левая сторона)"),
         ("Przedni błotnik (prawa strona)", "Переднее крыло (правая сторона)"), ("Przednie drzwi (prawa strona)", "Передняя дверь (правая сторона)"),
         ("Tylne drzwi (prawa strona)", "Задняя дверь (правая сторона)"), ("Tylne błotnik (prawa strona)", "Заднее крыло (правая сторона)"),
         ("Tylny zderzak", "Задний бампер"), ("Pokrywa bagażnika", "Крышка багажника"), ("Dach", "Крыша"),
         ("Pokrywa silnika", "Капот"), ("Przedni zderzak", "Передний бампер")]

# частые замечания: по-русски → по-польски (и повреждения кузова, и отклонения в проверке)
DAMAGE = [("-", "-"), ("Царапина", "Zarysowanie"), ("Царапины", "Zarysowania"), ("Скол", "Odprysk"), ("Сколы", "Odpryski"),
          ("Вмятина", "Wgniecenie"), ("Вмятины", "Wgniecenia"), ("Окрашен", "Lakierowany"), ("Окрашена", "Lakierowana"),
          ("Окрашено", "Lakierowane"), ("Ремонтный окрас", "Lakier naprawczy"), ("Шпатлёвка", "Szpachla"),
          ("Заменён", "Wymieniony"), ("Заменена", "Wymieniona"), ("Заменено", "Wymienione"), ("Ремонт", "Naprawa"),
          ("Коррозия", "Korozja"), ("Трещина", "Pęknięcie"), ("Потёртости", "Otarcia"), ("Износ", "Zużycie"),
          ("Требует замены", "Wymaga wymiany"), ("Требует ремонта", "Wymaga naprawy"), ("Не работает", "Nie działa"),
          ("Течь", "Wyciek"), ("Запотевание", "Zapocenie"), ("Люфт", "Luz"), ("Посторонний шум", "Obcy hałas"),
          ("Загрязнение", "Zabrudzenie"), ("Ошибки в памяти", "Błędy w pamięci")]

COLORS = [("Белый", "Biały"), ("Чёрный", "Czarny"), ("Серый", "Szary"), ("Серебристый", "Srebrny"), ("Синий", "Niebieski"),
          ("Тёмно-синий", "Granatowy"), ("Голубой", "Błękitny"), ("Красный", "Czerwony"), ("Бордовый", "Bordowy"),
          ("Зелёный", "Zielony"), ("Коричневый", "Brązowy"), ("Бежевый", "Beżowy"), ("Оранжевый", "Pomarańczowy"),
          ("Жёлтый", "Żółty"), ("Золотистый", "Złoty"), ("Фиолетовый", "Fioletowy"), ("Графитовый", "Grafitowy")]

# разделы проверки: (как в бланке, по-русски, [(строка бланка, по-русски, «в норме», «отсутствует», стоит ли по умолчанию прочерк)])
SECTIONS = [
    ("Nadwozie", "Кузов", [
        ("Plastikowe elementy karoserii", "Пластиковые элементы кузова", "состояние в норме", "отсутствуют", 0),
        ("Szczeliny drzwi, maski silnika, pokrywy bagażnika", "Зазоры дверей, капота, крышки багажника", "соответствуют нормативу", "не проверялись", 0),
        ("Szyby (obecność odprysków, pęknięć, zgodność oznaczeń)", "Стёкла (сколы, трещины, соответствие маркировки)", "без повреждений, маркировка соответствует", "не проверялись", 0),
        ("Chromowane elementy", "Хромированные элементы", "в норме", "отсутствуют", 0),
        ("Przestrzeń pod maską silnika, bagażnik", "Подкапотное пространство, багажник", "в норме", "не проверялись", 0),
        ("Mocowania reflektorów, chłodnic", "Крепления фар, радиаторов", "исправны", "не проверялись", 0),
        ("Uszczelki drzwi, maski silnika, pokrywy bagażnika", "Уплотнители дверей, капота, крышки багажника", "герметичность в норме", "не проверялись", 0)]),
    ("Silnik, skrzynia biegów", "Двигатель, трансмиссия", [
        ("Gazy z miski olejowej (przez rurkę bagnetu lub wlew oleju)", "Картерные газы", "в норме", "не проверялись", 0),
        ("Praca na biegu jałowym (równomierna / z przerwami)", "Работа на холостом ходу", "равномерная, без перебоев", "не проверялась", 0),
        ("Odgłos pracy (obce odgłosy)", "Звук работы", "в норме", "не проверялся", 0),
        ("Wyniki diagnostyki komputerowej", "Результаты компьютерной диагностики", "без ошибок", "диагностика не проводилась", 0),
        ("Uruchomienie silnika spalinowego (pewne / utrudnione)", "Запуск ДВС", "уверенный", "отсутствует", 0),
        ("Działanie sprzęgła", "Работа сцепления", "без нареканий", "отсутствует", 0),
        ("Układ wydechowy (nadmierna głośność)", "Выхлопная система (шумность)", "без излишней шумности", "отсутствует", 0),
        ("Układ wydechowy (obecność napraw niezgodnych z dopuszczalnymi normami)", "Выхлопная система (ремонты, не соответствующие нормам)", "не выявлены", "отсутствует", 0),
        ("Silnik spalinowy, skrzynia biegów, napęd, chłodnice (szczelność, ślady wycieku płynów roboczych)", "ДВС, КПП, привод, радиаторы", "герметичность сохранена, подтеков нет", "не проверялись", 0),
        ("Płyn chłodzący (kolor, przezroczystość, obce domieszki)", "Охлаждающая жидкость", "прозрачная, без посторонних включений", "не проверялась", 0),
        ("Poziom oleju w silniku spalinowym (czystość oleju)", "Уровень масла в ДВС", "соответствует норме, чистое", "отсутствует", 0),
        ("Płyn automatycznej skrzyni biegów (poziom, czystość)", "Жидкость АКПП", "уровень и состояние в норме", "отсутствует", 0)]),
    ("Salon", "Салон", [
        ("System audio", "Аудиосистема", "в норме", "отсутствует", 0),
        ("Szczelność kabiny (uszczelki drzwi, klapy bagażnika)", "Герметичность салона (уплотнители дверей)", "в норме", "не проверялась", 0),
        ("Pasy bezpieczeństwa", "Ремни безопасности", "исправны", "отсутствуют", 0),
        ("Przełączniki, dźwignie i inne elementy sterujące", "Выключатели, рычаги и органы управления", "работают корректно", "не проверялись", 0),
        ("Podnośniki szyb (mechaniczne)", "Стеклоподъемники (механические)", "исправны", "отсутствуют", 1),
        ("Lusterka wsteczne", "Зеркала заднего вида", "без повреждений", "отсутствуют", 0),
        ("Mechanizm regulacji siedzeń (mechaniczny)", "Механизм регулировки сидений (механический)", "исправен", "отсутствует", 0),
        ("Tapicerka wnętrza (zabrudzenia, rozdarcia, uszkodzenia)", "Обивка салона", "без загрязнений и повреждений", "не проверялась", 0),
        ("Tapicerka siedzeń (zabrudzenia, rozdarcia, uszkodzenia)", "Обивка сидений", "в норме", "не проверялась", 0)]),
    ("Koła, układ hamulcowy", "Колеса, тормозная система", [
        ("Zużycie tarcz i klocków hamulcowych (zgodność z przebiegiem)", "Износ тормозных дисков и колодок", "соответствует пробегу", "не проверялся", 0),
        ("Wzmacniacz próżniowy", "Вакуумный усилитель", "исправен", "отсутствует", 0),
        ("Szczelność układu hamulcowego", "Герметичность тормозной системы", "сохранена", "не проверялась", 0),
        ("Stan przewodów hamulcowych", "Состояние тормозных шлангов", "без дефектов", "не проверялось", 0),
        ("Hamulec postojowy", "Стояночный тормоз", "работает корректно", "отсутствует", 0),
        ("Poziom płynu hamulcowego", "Уровень тормозной жидкости", "в норме", "не проверялся", 0),
        ("Stan opon", "Состояние покрышек", "исправно", "не проверялось", 0),
        ("Profil gumy (nie mniej niż 3 mm)", "Профиль резины", "более 3 мм", "не проверялся", 0),
        ("Stan felg", "Состояние колесных дисков", "без существенных повреждений", "не проверялось", 0)]),
    ("Wyposażenie elektryczne", "Электрооборудование", [
        ("Sygnał dźwiękowy", "Звуковой сигнал", "исправен", "отсутствует", 0),
        ("Ogrzewanie, klimatyzacja, klimatyzacja automatyczna", "Отопитель, кондиционер, климат-контроль", "работают корректно", "отсутствуют", 0),
        ("Wycieraczki i spryskiwacze szyb", "Стеклоочистители и омыватель", "исправны", "отсутствуют", 0),
        ("Podgrzewane siedzenia", "Электрические регулировки и подогрев сидений", "в норме", "отсутствуют", 0),
        ("Oświetlenie wnętrza", "Плафон освещения салона", "работает", "отсутствует", 0),
        ("Elektryczne szyby", "Электрические стеклоподъемники", "исправны", "отсутствуют", 0),
        ("Centralny zamek, system zabezpieczeń", "Центральный замок, охранная система", "в норме", "отсутствуют", 0),
        ("Korektor kąta światła", "Корректор угла света", "исправен", "отсутствует", 0),
        ("Reflektory (światła mijania, światła drogowe), dodatkowe reflektory", "Фары (ближний, дальний свет), дополнительные", "исправны", "не проверялись", 0),
        ("Sygnalizacja awaryjna", "Аварийная сигнализация", "работает", "отсутствует", 0),
        ("Ostrzeżenia na desce rozdzielczej", "Наличие предупреждений на панели приборов", "отсутствуют", "не проверялось", 0),
        ("Światła pozycyjne", "Габаритные огни", "в норме", "не проверялись", 0),
        ("Światła cofania, światła hamowania", "Фонари заднего хода, стоп-сигналы", "в норме", "не проверялись", 0),
        ("Kierunkowskazy, powtarzacze kierunkowskazów", "Указатели поворотов, повторители", "в норме", "не проверялись", 0),
        ("Podświetlenie tablicy rejestracyjnej", "Подсветка номерного знака", "работает", "отсутствует", 0),
        ("Bloki bezpieczników", "Блоки предохранителей", "исправны", "не проверялись", 0),
        ("Akumulator", "Аккумулятор", "в норме", "не проверялся", 0)]),
    ("Zawieszenie, układ jezdny", "Подвеска, ходовая часть", [
        ("Pyłowniki", "Пыльники", "в норме", "не проверялись", 0),
        ("Końcówki i drążki kierownicze", "Наконечники и рулевые тяги", "исправны", "не проверялись", 0),
        ("Łożyska piast", "Подшипники ступиц", "без дефектов", "не проверялись", 0),
        ("Mechanizm kierowniczy", "Рулевой механизм", "в норме", "не проверялся", 0),
        ("Wzmacniacz kierownicy hydrauliczny (elektryczny)", "Гидро- (электро-) усилитель руля", "в норме", "отсутствует", 0),
        ("Zawieszenie hydrauliczne (pneumatyczne)", "Гидравлическая (пневматическая) подвеска", "в норме", "отсутствует", 1),
        ("Sprężyny (resor, drążek skrętny)", "Пружины (рессоры, торсионы)", "исправны", "не проверялись", 0),
        ("Wahacze zawieszenia", "Рычаги подвески", "исправны", "не проверялись", 0),
        ("Szczelność amortyzatora", "Герметичность амортизаторов", "сохранена", "не проверялась", 0),
        ("Łożyska kulowe", "Шаровые опоры", "без дефектов", "не проверялись", 0),
        ("Silentbloki", "Сайлентблоки", "исправны", "не проверялись", 0),
        ("Tuleje amortyzatora", "Втулки амортизаторов", "исправны", "не проверялись", 0),
        ("Tuleje stabilizatora", "Втулки стабилизатора", "исправны", "не проверялись", 0)]),
    ("Jazda próbna", "Тестовая поездка", [
        ("Hamowanie (skrzypienie klocków, ściąganie w bok, samoczynne uruchamianie ABS)", "Торможение", "без скрипа, уводов, срабатывание ABS корректное", "не проверялось", 0),
        ("Przełączanie biegów skrzyni biegów, ruch dźwigni zmiany biegów (prawidłowość działania automatycznej skrzyni biegów)", "Переключение передач КПП и ход кулисы АКПП", "корректно", "не проверялось", 0),
        ("Przyspieszenie (z zacięciami)", "Ускорение", "без провалов", "не проверялось", 0),
        ("Ostrzeżenia na desce rozdzielczej (światła, testy)", "Предупреждения на панели приборов", "отсутствуют", "не проверялись", 0),
        ("Obiektywne odgłosy silnika spalinowego", "Посторонние шумы ДВС", "не выявлены", "не проверялись", 0),
        ("Obiektywne odgłosy, stukanie w układzie jezdnym", "Посторонние шумы, стуки ходовой части", "не выявлены", "не проверялись", 0),
        ("Obiektywne odgłosy przekładni", "Посторонние шумы трансмиссии", "не выявлены", "не проверялись", 0),
        ("Dymienie silnika spalinowego (pod obciążeniem, podczas przyspieszania)", "Дымность ДВС", "в норме", "не проверялась", 0),
        ("Temperatura silnika spalinowego (w normie)", "Температура ДВС", "в норме", "не проверялась", 0)]),
]

# строки перевода, которые при «всё в норме» идут одной строкой: (раздел, строки раздела) → (название, результат)
RU_GROUPS = {
    (1, (6, 7)): ("Выхлопная система", "без излишней шумности, ремонтов, не соответствующих нормам"),
    (4, (11, 12, 13)): ("Габаритные огни, фонари заднего хода, стоп-сигналы, указатели поворотов", "в норме"),
    (5, (3, 4)): ("Рулевой механизм, гидро- и электроусилитель", "в норме"),
    (5, (6, 7, 10, 11, 12)): ("Пружины, рычаги подвески, сайлентблоки, втулки стабилизатора и амортизатора", "исправны"),
    (6, (4, 5, 6)): ("Посторонние шумы ДВС, ходовой части, трансмиссии", "не выявлены"),
}

OK, BAD, NONE = "ok", "bad", "none"


def row_key(si, ri):
    return f"{si}.{ri}"


def default_checks():
    """Состояние всех строк проверки по умолчанию: всё в норме, прочерки — где они стоят в бланке."""
    return {row_key(si, ri): {"state": NONE if row[4] else OK, "ru": "", "pl": ""}
            for si, (_pl, _ru, rows) in enumerate(SECTIONS) for ri, row in enumerate(rows)}


def to_pl(text, table=None):
    """Замечание по-русски → по-польски по словарю; None — в словаре нет."""
    t = " ".join(str(text or "").split())
    if not t or t == "-":
        return t
    for ru, pl in (table or DAMAGE):
        if ru.lower() == t.lower().replace("е", "е"):
            return pl
    low = t.lower().replace("ё", "е")
    for ru, pl in (table or DAMAGE):
        if ru.lower().replace("ё", "е") == low:
            return pl
    return None


def color_pl(ru):
    return to_pl(ru, COLORS)


def kw_from_hp(hp):
    n = re.sub(r"\D", "", str(hp or ""))
    return str(int(round(int(n) * 0.7355))) if n else ""


def group_digits(s):
    n = re.sub(r"\D", "", str(s or ""))
    return f"{int(n):,}".replace(",", " ") if n else ""


def label(table, key, col=2):
    return next((row[col] for row in table if row[0] == key), "")


# ---------------------------------------------------------------- низкоуровневая работа с бланком

def _runs(p):
    return [r for r in p.iter(qn("w:r"))]


def set_text(p, text):
    """Текст абзаца целиком, оформление — первого его куска (или самого абзаца, если кусков нет)."""
    runs = [r for r in p.findall(qn("w:r"))]
    keep = next((r for r in runs if r.find(qn("w:t")) is not None), runs[0] if runs else None)
    for ch in list(p):
        if ch.tag != qn("w:pPr") and ch is not keep:
            p.remove(ch)
    if keep is None:
        keep = p.makeelement(qn("w:r"), {})
        ppr = p.find(qn("w:pPr"))
        rpr = ppr.find(qn("w:rPr")) if ppr is not None else None
        if rpr is not None:
            keep.append(copy.deepcopy(rpr))
        p.append(keep)
    for ch in list(keep):
        if ch.tag != qn("w:rPr"):
            keep.remove(ch)
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        if i:
            keep.append(keep.makeelement(qn("w:br"), {}))
        t = keep.makeelement(qn("w:t"), {})
        t.text = line
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        keep.append(t)


def _paras(tc):
    return tc.findall(qn("w:p"))


def _cells(tr):
    return tr.findall(qn("w:tc"))


def boxes(el):
    return [s for s in el.iter(qn("w:sdt")) if s.find(qn("w:sdtPr")) is not None and s.find(qn("w:sdtPr")).find(W14 + "checkbox") is not None]


def set_box(sdt, on):
    chk = sdt.find(qn("w:sdtPr")).find(W14 + "checkbox").find(W14 + "checked")
    if chk is not None:
        chk.set(W14 + "val", "1" if on else "0")
    for t in sdt.iter(qn("w:t")):
        t.text = ON if on else OFF


def box_on(sdt):
    return any((t.text or "") == ON for t in sdt.iter(qn("w:t")))


def _new_ids(el, rnd):
    for s in el.iter(qn("w:sdt")):
        i = s.find(qn("w:sdtPr")).find(qn("w:id"))
        if i is not None:
            i.set(qn("w:val"), str(rnd.randrange(10 ** 8, 2 * 10 ** 9)))


def _tables(doc):
    return doc.element.body.findall(qn("w:tbl"))


def _rows(tbl):
    return tbl.findall(qn("w:tr"))


def check_rows(tbl):
    """Строки таблицы проверки по разделам: [[tr, …], …] — заголовки разделов пропускаются."""
    out = []
    for tr in _rows(tbl):
        if len(_cells(tr)) == 3:
            out.append([])
        elif out:
            out[-1].append(tr)
    return out


# ---------------------------------------------------------------- оригинал

def fill_pl(blank, d, out):
    doc = Document(blank)
    t0, t1, t2, t3 = _tables(doc)[:4]
    r = _rows(t0)
    cell = lambda ri, ci: _cells(r[ri])[ci]
    last = lambda ri, ci, text: set_text(_paras(cell(ri, ci))[-1], text)
    dd, mm, yy = (re.findall(r"\d+", str(d.get("date") or "")) + ["", "", ""])[:3]
    last(0, 2, d.get("place") or PLACE)
    last(1, 0, dd.zfill(2) if dd else "")
    last(1, 1, mm.zfill(2) if mm else "")
    last(1, 2, yy)
    last(1, 4, d.get("owner") or "-")
    last(3, 0, d.get("time") or "")
    last(3, 2, d.get("address") or ADDRESS)
    for i, (key, _pl, _ru) in enumerate(TYPES):
        set_box(boxes(cell(5, 1 + i))[0], d.get("type") == key)
    km = group_digits(d.get("mileage"))
    for ci, val in enumerate((d.get("brand", ""), d.get("model", ""), (km + " km") if km else "", d.get("year", ""),
                              d.get("color_pl", ""))):
        last(7, ci, val)
    for sdt, (key, _pl, _ru) in zip(boxes(r[8]), BODIES):
        set_box(sdt, d.get("body") == key)
    vin = re.sub(r"\s+", "", str(d.get("vin") or "")).upper()
    for i in range(17):
        last(9, 1 + i, vin[i] if i < len(vin) else "")
    for sdt, (key, _pl, _ru) in zip(boxes(r[10]), STATES):
        set_box(sdt, d.get("state") == key)
    for sdt, (key, _pl, _ru) in zip(boxes(cell(11, 0)) + boxes(cell(12, 0)), FUELS):
        set_box(sdt, d.get("fuel") == key)
    ccm = re.sub(r"\D", "", str(d.get("ccm") or ""))
    hp = re.sub(r"\D", "", str(d.get("hp") or ""))
    kw = re.sub(r"\D", "", str(d.get("kw") or "")) or kw_from_hp(hp)
    last(11, 1, ccm or "-")
    last(11, 2, (f"{hp} ({kw})" if kw else hp) if hp else "-")
    last(11, 3, str(d.get("doors") or ""))
    last(11, 4, str(d.get("seats") or ""))
    gb = boxes(cell(11, 5))
    for sdt, (key, _pl, _ru) in zip(gb, GEARS):
        set_box(sdt, d.get("gear") == key)
    last(11, 6, str(d.get("gears") or "-"))
    last(11, 7, str(d.get("tires") or "-"))
    kit = set(d.get("kit") or ())
    for sdt, (key, _pl, _ru) in zip(boxes(r[14]), KIT):
        set_box(sdt, key in kit)
    zones = d.get("zones") or {}
    for i, tr in enumerate(_rows(t1)[1:14]):
        z = zones.get(str(i)) or zones.get(i) or {}
        set_text(_paras(_cells(tr)[1])[-1], (z.get("pl") or "").strip() or "-")
    # проверка: образцы «с флажками» и «прочерк» берутся из самого бланка
    secs = check_rows(t2)
    proto_chk = proto_dash = None
    for trs in secs:
        for tr in trs:
            c = _cells(tr)[-1]
            if proto_chk is None and len(boxes(c)) == 2:
                proto_chk = copy.deepcopy(_paras(c)[0])
            if proto_dash is None and not boxes(c):
                proto_dash = copy.deepcopy(_paras(c)[0])
    rnd = random.Random(20260311)
    checks = d.get("checks") or {}
    for si, trs in enumerate(secs):
        for ri, tr in enumerate(trs):
            st = checks.get(row_key(si, ri)) or {}
            state = st.get("state") or OK
            c = _cells(tr)[-1]
            for p in _paras(c):
                c.remove(p)
            if state == NONE:
                p = copy.deepcopy(proto_dash if proto_dash is not None else proto_chk)
                set_text(p, "-")
            else:
                p = copy.deepcopy(proto_chk)
                _new_ids(p, rnd)
                b = boxes(p)
                set_box(b[0], state == OK)
                set_box(b[1], state == BAD)
                note = (st.get("pl") or "").strip()
                if state == BAD and note:
                    src = [x for x in p.findall(qn("w:r")) if x.find(qn("w:t")) is not None][-1]
                    run = copy.deepcopy(src)
                    for t in run.findall(qn("w:t")):
                        run.remove(t)
                    t = run.makeelement(qn("w:t"), {})
                    t.text = ": " + note
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    run.append(t)
                    p.append(run)
            c.append(p)
    set_text(_paras(_cells(_rows(t3)[1])[0])[0], (d.get("extra_pl") or "").strip())
    _clean_props(doc)
    doc.save(out)


def _clean_props(doc):
    cp = doc.core_properties
    cp.author, cp.last_modified_by, cp.comments, cp.title = "", "", "", ""


# ---------------------------------------------------------------- перевод

def ru_lines(checks):
    """Строки перевода по разделам: [(заголовок, [строка, …]), …]."""
    checks = checks or {}
    out = []
    for si, (_pl, ru_title, rows) in enumerate(SECTIONS):
        state = lambda ri: (checks.get(row_key(si, ri)) or {}).get("state") or OK
        lines, done = [], set()
        for ri, (_p, ru, ok, none, _dash) in enumerate(rows):
            if ri in done:
                continue
            grp = next(((idx, val) for (s, idx), val in RU_GROUPS.items() if s == si and idx[0] == ri), None)
            if grp and all(state(i) == OK for i in grp[0]):
                lines.append(f"{grp[1][0]} – {grp[1][1]}")
                done.update(grp[0])
                continue
            st = checks.get(row_key(si, ri)) or {}
            if state(ri) == BAD:
                res = (st.get("ru") or "").strip() or "не в норме"
            elif state(ri) == NONE:
                res = none
            else:
                res = ok
            lines.append(f"{ru} – {res}")
        out.append((ru_title, lines))
    return out


def volume_ru(liters, ccm):
    cc = re.sub(r"\D", "", str(ccm or ""))
    lit = str(liters or "").strip().replace(",", ".")
    if not lit and cc:
        lit = f"{int(cc) / 1000:.1f}"
    parts = ([f"{lit} л"] if lit else []) + ([f"{cc} см³"] if cc else [])
    return " / ".join(parts) or "-"


def fill_ru(blank, d, out):
    doc = Document(blank)
    body = doc.element.body
    tbls = _tables(doc)
    val = lambda tbl, ri, text: set_text(_paras(_cells(_rows(tbl)[ri])[1])[-1], text)
    val(tbls[0], 0, d.get("date") or "")
    val(tbls[1], 0, d.get("owner_ru") or d.get("owner") or "-")
    km = group_digits(d.get("mileage")).replace(" ", " ")
    hp = re.sub(r"\D", "", str(d.get("hp") or ""))
    car = [d.get("brand", ""), d.get("model", ""), d.get("year", ""), d.get("color_ru", ""),
           label(GEARS, d.get("gear")), d.get("body_ru") or label(BODIES, d.get("body")),
           str(d.get("seats") or ""), str(d.get("doors") or ""), str(d.get("owners") or ""),
           (km + " км") if km else "", re.sub(r"\s+", "", str(d.get("vin") or "")).upper(),
           label(FUELS, d.get("fuel")), volume_ru(d.get("liters"), d.get("ccm")),
           (hp + " л.с.") if hp else "-", str(d.get("gears") or "-")]
    for ri, text in enumerate(car):
        val(tbls[2], ri, text or "-")
    # шапка: название сервиса остаётся, город и адрес — из формы
    ps = [p for p in body.findall(qn("w:p"))]
    head = ps[1]
    brs = [i for i, ch in enumerate(list(head)) if ch.tag == qn("w:r") and ch.find(qn("w:br")) is not None]
    if len(brs) >= 2 and ((d.get("place") or PLACE) != PLACE or (d.get("address") or ADDRESS) != ADDRESS):
        kids = list(head)
        plain = next(k for k in kids[brs[0] + 1:] if k.tag == qn("w:r") and k.find(qn("w:t")) is not None)
        br = kids[brs[1]]
        for k in kids[brs[0] + 1:]:
            head.remove(k)
        for i, text in enumerate((d.get("place") or PLACE, d.get("address") or ADDRESS)):
            run = copy.deepcopy(plain)
            run.find(qn("w:t")).text = text
            head.append(run)
            head.append(copy.deepcopy(br))
    # разделы: заголовок «N. Название», под ним строки
    text_of = lambda p: "".join(t.text or "" for t in p.iter(qn("w:t"))).strip()
    heads = [p for p in ps if re.match(r"^\d+\.\s+\S", text_of(p)) and p.find(qn("w:pPr")) is not None
             and p.find(qn("w:pPr")).find(qn("w:numPr")) is None and p.getprevious() is not None][-len(SECTIONS):]
    concl_h = next(p for p in ps if text_of(p) == "Заключение")
    item_proto = None
    for hi, (h, (title, lines)) in enumerate(zip(heads, ru_lines(d.get("checks")))):
        set_text(h, f"{hi + 1}. {title}")
        items = []
        nxt = h.getnext()
        while nxt is not None and nxt.tag == qn("w:p") and nxt is not concl_h and nxt not in heads:
            items.append(nxt)
            nxt = nxt.getnext()
        if not items:
            continue
        proto = items[0]
        if item_proto is None and hi:
            item_proto = copy.deepcopy(proto)
        at = h
        for line in lines:
            p = copy.deepcopy(proto)
            set_text(p, line)
            at.addnext(p)
            at = p
        for p in items:
            body.remove(p)
    # повреждения кузова и дополнительная информация — только если они есть
    extra = []
    zones = d.get("zones") or {}
    dmg = [f"{i + 1}. {ZONES[i][1]} – {(zones.get(str(i)) or zones.get(i) or {}).get('ru', '').strip()}"
           for i in range(len(ZONES)) if (zones.get(str(i)) or zones.get(i) or {}).get("ru", "").strip() not in ("", "-")]
    if dmg:
        extra.append(("Повреждения кузова", dmg))
    kit = [ru for key, _pl, ru in KIT if key in set(d.get("kit") or ())]
    if d.get("kit_in_ru", True) and kit:
        extra.append(("Комплектность", [", ".join(kit).capitalize()]))
    if (d.get("extra_ru") or "").strip():
        extra.append(("Дополнительная информация", [x.strip() for x in d["extra_ru"].split("\n") if x.strip()]))
    n = len(SECTIONS)
    for title, lines in extra:
        n += 1
        h = copy.deepcopy(heads[-1])
        set_text(h, f"{n}. {title}")
        concl_h.addprevious(h)
        for line in lines:
            p = copy.deepcopy(item_proto)
            set_text(p, line)
            concl_h.addprevious(p)
    concl = concl_h.getnext()
    if concl is not None and concl.tag == qn("w:p"):
        set_text(concl, (d.get("conclusion_ru") or CONCLUSION_RU).strip())
    _clean_props(doc)
    doc.save(out)


# ---------------------------------------------------------------- самопроверка

def blank_problems(pl_path, ru_path):
    """Подходит ли бланк: те же таблицы, флажки и строки. Пустой список — всё на месте."""
    bad = []
    try:
        doc = Document(pl_path)
        t = _tables(doc)
        if len(t) < 4:
            return ["в оригинале не хватает таблиц"]
        r = _rows(t[0])
        counts = [len(boxes(r[5])), len(boxes(r[8])), len(boxes(r[10])), len(boxes(_cells(r[11])[0])) + len(boxes(r[12])),
                  len(boxes(_cells(r[11])[5])), len(boxes(r[14]))]
        if counts != [len(TYPES), len(BODIES), len(STATES), len(FUELS), len(GEARS), len(KIT)]:
            bad.append(f"флажки в шапке оригинала: {counts}")
        secs = check_rows(t[2])
        if [len(x) for x in secs] != [len(s[2]) for s in SECTIONS]:
            bad.append("строки проверки в оригинале не совпадают")
        else:
            norm = lambda s: " ".join(s.split())
            for trs, (_p, _r, rows) in zip(secs, SECTIONS):
                for tr, row in zip(trs, rows):
                    have = norm("".join(x.text or "" for x in _cells(tr)[0].iter(qn("w:t"))))
                    if have != norm(row[0]):
                        bad.append(f"строка «{have}»")
        if len(_rows(t[1])) != len(ZONES) + 1:
            bad.append("таблица зон")
        rd = Document(ru_path)
        if len(_tables(rd)) < 3 or len(_rows(_tables(rd)[2])) != 15:
            bad.append("таблицы перевода")
    except Exception as e:
        bad.append(str(e))
    return bad


def _selftest():
    assert to_pl("царапина") == "Zarysowanie" and to_pl("Шпатлевка") == "Szpachla" and to_pl("-") == "-" and to_pl("что-то") is None
    assert color_pl("Синий") == "Niebieski" and kw_from_hp("150") == "110" and group_digits("23356") == "23 356"
    assert volume_ru("", "1998") == "2.0 л / 1998 см³" and volume_ru("1.6", "1 598") == "1.6 л / 1598 см³" and volume_ru("", "") == "-"
    ch = default_checks()
    assert sum(1 for v in ch.values() if v["state"] == NONE) == 2 and len(ch) == 76
    lines = dict(ru_lines(ch))
    assert "Выхлопная система – без излишней шумности, ремонтов, не соответствующих нормам" in lines["Двигатель, трансмиссия"]
    assert "Стеклоподъемники (механические) – отсутствуют" in lines["Салон"]
    ch[row_key(1, 7)] = {"state": BAD, "ru": "следы сварки", "pl": "ślady spawania"}
    two = dict(ru_lines(ch))["Двигатель, трансмиссия"]
    assert "Выхлопная система (шумность) – без излишней шумности" in two and "Выхлопная система (ремонты, не соответствующие нормам) – следы сварки" in two
    for idx in RU_GROUPS:
        assert all(i < len(SECTIONS[idx[0]][2]) for i in idx[1])
    print("stamp_act_pl: OK")


if __name__ == "__main__":
    _selftest()
