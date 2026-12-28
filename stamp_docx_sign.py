# -*- coding: utf-8 -*-
"""Подпись и печать, наложенные на странице, — картинкой в сам документ Word, в ту же точку страницы.
Картинка «перед текстом»: текст не двигает и сама не сдвигается, её можно подвинуть или удалить в Word."""
import io
import re

EMU = 12700                                              # в одном пункте
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
_norm = lambda s: re.sub(r"[^0-9a-zа-яёäöüß]", "", str(s).lower())


def _text(p):
    return "".join(t.text or "" for t in p.iter(_W + "t"))


def anchors(d, pdf):
    """Абзацы вне таблиц, за которые можно закрепить картинку: [(страница с 0, y в пунктах, абзац)].
    Страница узнаётся по PDF этого же документа."""
    chars, where = [], []
    for pno in range(pdf.page_count):
        for w in pdf[pno].get_text("words", sort=False):
            for ch in _norm(w[4]):
                chars.append(ch)
                where.append((pno, w[1]))
    full, at, out = "".join(chars), 0, []
    body = d.element.body
    for p in body.iter(_W + "p"):
        t = _norm(_text(p))
        if len(t) < 6:
            continue
        i = full.find(t[:60], at)
        if i < 0 or (len(t) < 14 and i - at > 1500):      # короткая строка нашлась слишком далеко — это не она
            continue
        at = i + min(len(t), 60)
        if p.getparent() is body:
            out.append((where[i][0], where[i][1], p))
    return out


def _anchor_xml(rid, n, x, y, w, h, name):
    cx, cy = int(w * EMU), int(h * EMU)
    return (f'<w:r {_NS}><w:rPr><w:noProof/></w:rPr><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" '
            f'simplePos="0" relativeHeight="{251658240 + n}" behindDoc="0" locked="0" layoutInCell="0" allowOverlap="1">'
            f'<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{int(x * EMU)}</wp:posOffset>'
            f'</wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>{int(y * EMU)}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
            f'<wp:docPr id="{n}" name="{name} {n}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/>'
            f'</wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{name} {n}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
            f'<a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
            f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
            f'</a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>')


def place(src, items, pdf):
    """src — путь к .docx; items: [{"png", "page", "x", "y", "w", "h", "dx", "dy", "skip"}] в пунктах от угла страницы;
    pdf — открытый PDF этого документа. Возвращает байты нового .docx."""
    import docx
    from lxml import etree
    import stamp_word
    d = docx.Document(src)
    spots = anchors(d, pdf)
    ids = [int(x) for x in d.element.body.xpath(".//wp:docPr/@id") if str(x).isdigit()]
    n = max(ids + [900]) + 1
    for it in items:
        near = sorted((s for s in spots if s[0] == it["page"]), key=lambda s: abs(s[1] - (it["y"] + it["h"] / 2)))
        if len(near) <= it.get("skip", 0):
            raise ValueError(f"на странице {it['page'] + 1} нет обычного текста, за который можно закрепить подпись")
        p = near[it.get("skip", 0)][2]
        rid, _img = d.part.get_or_add_image(io.BytesIO(it["png"]))
        r = etree.fromstring(_anchor_xml(rid, n, it["x"] + it.get("dx", 0), it["y"] + it.get("dy", 0),
                                         it["w"], it["h"], "Подпись"))
        ppr = p.find(_W + "pPr")                          # в начало абзаца: страница картинки — страница его первой строки
        if ppr is not None:
            ppr.addnext(r)
        else:
            p.insert(0, r)
        n += 1
    stamp_word.repair(d)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def images(pdf):
    return [(i, tuple(im["bbox"])) for i in range(pdf.page_count) for im in pdf[i].get_image_info()]


def check(items, before, pdf):
    """Встали ли картинки туда, куда их положили. Правит у items поправку (dx, dy) или берёт другой абзац.
    True — всё на месте (или проверить нечем)."""
    same = lambda a, b: a[0] == b[0] and all(abs(x - y) < 0.7 for x, y in zip(a[1], b[1]))
    left = list(before)
    new = []
    for im in images(pdf):
        k = next((k for k, b in enumerate(left) if same(im, b)), None)
        if k is None:
            new.append(im)
        else:
            left.pop(k)
    ok = True
    for it in items:
        size = [m for m in new if abs((m[1][2] - m[1][0]) - it["w"]) < 3 and abs((m[1][3] - m[1][1]) - it["h"]) < 3]
        if not size:
            continue
        far = lambda m: (m[0] != it["page"], abs(m[1][0] - it["x"]) + abs(m[1][1] - it["y"]))
        m = min(size, key=far)
        new.remove(m)
        if m[0] != it["page"]:
            it["skip"] = it.get("skip", 0) + 1
            it["dx"] = it["dy"] = 0
            ok = False
        elif abs(m[1][0] - it["x"]) > 1.5 or abs(m[1][1] - it["y"]) > 1.5:
            it["dx"] = it.get("dx", 0) + it["x"] - m[1][0]
            it["dy"] = it.get("dy", 0) + it["y"] - m[1][1]
            ok = False
    return ok
