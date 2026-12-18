#!/usr/bin/env python3
"""Convierte el índice integral de aenui.org/actas (indice_e.html) en data/articulos.json.

Uso:  python3 tools/importar_aenui.py indice_e.html [corpus.jsonl] > data/articulos.json
El corpus opcional (JSONL con id, abstract, keywords) añade resúmenes y palabras clave.
"""
import html, json, re, sys

ROMAN_RE = re.compile(r"Actas de las ([IVXLC]+) Jornadas")


def clean(s):
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_authors(s):
    out = []
    for a in s.split(";"):
        a = a.strip()
        if not a:
            continue
        if "," in a:
            fam, giv = (p.strip() for p in a.split(",", 1))
            if not fam:
                fam, giv = giv, ""
            out.append({"family": fam, "given": giv})
        else:
            out.append({"family": a, "given": ""})
    return out


def main(path, corpus_path=None):
    src = open(path, encoding="utf-8").read()
    extra = {}
    if corpus_path:
        for line in open(corpus_path, encoding="utf-8"):
            r = json.loads(line)
            extra[r["id"]] = r
    blocks = re.split(r"<div id='id_jenui_(\d{4})' class='edicion'>", src)
    ediciones = []
    for i in range(1, len(blocks), 2):
        year, body = int(blocks[i]), blocks[i + 1]
        h2 = clean(re.search(r"<h2>(.*?)</h2>", body, re.S).group(1))
        datos = clean(re.search(r"<div class='datosEdicion'>(.*?)</div>", body, re.S).group(1))
        vol = re.match(r"Vol (\d+) \(", h2)
        rom = ROMAN_RE.search(h2)
        ed = {
            "year": year,
            "volume": int(vol.group(1)) if vol else None,
            "ordinal": rom.group(1) if rom else None,
            "heading": h2,
            "place_dates": datos,
            "place": datos.split(",")[0].strip(),
            "full_volume": [],
            "articles": [],
        }
        for href, label in re.findall(r"href='(pdf/JENUI_\d{4}(?:_Taller)?\.pdf)'[^>]*>([^<]*)", body):
            ed["full_volume"].append({"pdf": href, "label": clean(label)})
        section = ""
        tokens = re.finditer(
            r"<h3>(?P<h3>.*?)</h3>|<div class='tituloPonencia'>(?P<t>.*?)</div>|<div class='autores'>(?P<a>.*?)</div>",
            body, re.S)
        cur = None
        order = 0
        for m in tokens:
            if m.group("h3") is not None:
                section = clean(m.group("h3"))
            elif m.group("t") is not None:
                t = m.group("t")
                fid = re.search(r"fichas/(JENUI_\d{4}_\d{3})\.html", t)
                pdf = re.search(r"href='(pdf/[^']+\.pdf)'", t)
                order += 1
                aid = fid.group(1) if fid else f"JENUI_{year}_x{order:03d}"
                cur = {
                    "id": aid,
                    "year": year,
                    "order": order,
                    "section": section,
                    "title": clean(re.sub(r"<a href='pdf/.*", "", t, flags=re.S)),
                    "authors": [],
                    "pdf": pdf.group(1) if pdf else None,
                    "has_landing": bool(fid),
                }
                x = extra.get(aid)
                if x:
                    if x.get("abstract"):
                        cur["abstract"] = re.sub(r"^(?:Resumen|Abstract)?[\s\-–—:.]+", "", x["abstract"].strip())
                    if x.get("keywords"):
                        cur["keywords"] = [k.strip() for k in re.split(r"[,;]", x["keywords"]) if k.strip()]
                ed["articles"].append(cur)
            elif m.group("a") is not None and cur is not None:
                cur["authors"] = parse_authors(clean(m.group("a")))
        ediciones.append(ed)
    json.dump({"source": "https://aenui.org/actas/indice_e.html", "editions": ediciones},
              sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
