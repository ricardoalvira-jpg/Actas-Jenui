#!/usr/bin/env python3
"""Generador estático de la web de las Actas de JENUI.

Lee config.json y data/articulos.json y escribe la web en ./site:
  index.html, acerca.html, comite.html, politicas.html, envios.html, contacto.html,
  archivo.html, autores.html, buscar.html,
  volumenes/<año>.html, fichas/<id>.html (mismas rutas que la web actual),
  sitemap.xml, robots.txt, atom.xml, oai/static.xml (OAI-PMH Static Repository),
  doaj/JENUI_<año>.xml (carga de artículos en DOAJ), buscar.json.

Solo usa la biblioteca estándar de Python 3.9+.  Uso:  python3 build.py
"""
import datetime
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from xml.sax.saxutils import escape as xesc

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "site")
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
DATA = json.load(open(os.path.join(HERE, "data", "articulos.json"), encoding="utf-8"))
# Variables de entorno para publicar una copia de prueba en otra dirección (p. ej. GitHub Pages):
#   JENUI_SITE_URL  URL pública de la copia (canónicas, sitemap, OAI…); por defecto, site_url de config.json
#   JENUI_PDF_BASE  URL donde están los PDF (p. ej. https://aenui.org/actas/); por defecto, la misma web
#   JENUI_NOINDEX=1 pide a los buscadores que no indexen la copia
BASE = (os.environ.get("JENUI_SITE_URL") or CFG["site_url"]).rstrip("/") + "/"
PDF_BASE = (os.environ.get("JENUI_PDF_BASE") or BASE).rstrip("/") + "/"
NOINDEX = os.environ.get("JENUI_NOINDEX") == "1"


def pdf_href(root, path):
    """Enlace a un PDF: relativo si los PDF están en la misma web, absoluto si no."""
    return PDF_BASE + path if os.environ.get("JENUI_PDF_BASE") else root + path
TODAY = datetime.date.today().isoformat()

E = html.escape


def num(n):
    return f"{n:,}".replace(",", ".")


def pending(v):
    return isinstance(v, str) and "PENDIENTE" in v


def txt(v):
    """Texto de configuración; lo pendiente se marca en amarillo para que no pase desapercibido."""
    if pending(v):
        return f'<mark class="pendiente">{E(v)}</mark>'
    return E(v)


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def author_name(a):
    return f"{a['given']} {a['family']}".strip()


def author_inverted(a):
    return f"{a['family']}, {a['given']}" if a["given"] else a["family"]


def is_journal(ed):
    return ed["year"] >= CFG["first_journal_year"]


def ed_title(ed):
    if is_journal(ed):
        return f"Vol. {ed['volume']} ({ed['year']})"
    return f"JENUI {ed['year']}"


def ed_long(ed):
    if is_journal(ed) and ed["ordinal"]:
        return f"Actas de las {ed['ordinal']} Jornadas sobre la Enseñanza Universitaria de la Informática"
    return f"Actas de las Jornadas sobre la Enseñanza Universitaria de la Informática, {ed['year']}"


EDITIONS = sorted(DATA["editions"], key=lambda e: e["year"])
JOURNAL = [e for e in EDITIONS if is_journal(e)]
LATEST = JOURNAL[-1]
ARTICLES = [(ed, a) for ed in EDITIONS for a in ed["articles"]]


def _load_optional(name, default):
    f = os.path.join(HERE, "data", name)
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else default


# Sede, universidad organizadora y web de cada edición; mejores ponencias por año.
ED_INFO = _load_optional("ediciones.json", {"editions": {}})["editions"]
AWARDS = _load_optional("mejores_ponencias.json", {"awards": []})["awards"]
AWARDED = {x["id"]: x["year"] for x in AWARDS if x.get("id")}
BY_ID = {a["id"]: (ed, a) for ed, a in ARTICLES}


def ed_info_html(ed, sep=" · "):
    """Universidad organizadora y enlace a la web del congreso, si se conocen."""
    info = ED_INFO.get(str(ed["year"]))
    if not info:
        return ""
    out = f"{info['ordinal']} JENUI" + sep + E(info["organizer"])
    if info.get("website"):
        out += sep + f'<a href="{E(info["website"])}">web del congreso</a>'
    return out


# ---------------------------------------------------------------- plantilla común
NAV = [
    ("index.html", "Inicio"),
    ("acerca.html", "Sobre la revista"),
    ("comite.html", "Comité editorial"),
    ("politicas.html", "Políticas"),
    ("envios.html", "Envíos"),
    ("archivo.html", "Archivo"),
    ("mejores.html", "Mejores ponencias"),
    ("autores.html", "Índice de autores"),
    ("buscar.html", "Buscar"),
    ("contacto.html", "Contacto"),
]


def page(path, title, body, head_extra="", description=None):
    depth = path.count("/")
    root = "../" * depth
    cur = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{root}{href}"{cur if href == path else ""}>{label}</a></li>'
        for href, label in NAV
    )
    desc = description or f"{CFG['title']} (ISSN {CFG['issn_online']}), revista de acceso abierto editada por {CFG['publisher_short']}."
    lic = CFG["license"]
    doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{'<meta name="robots" content="noindex, nofollow">' + chr(10) if NOINDEX else ''}<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{BASE}{path}">
<link rel="license" href="{lic['url']}">
<link rel="alternate" type="application/atom+xml" title="Últimos artículos" href="{root}atom.xml">
<link rel="stylesheet" href="{root}static/estilo.css">
{head_extra}</head>
<body>
<a class="saltar" href="#contenido">Saltar al contenido</a>
<header class="cabecera">
  <div class="marco">
    <p class="editor"><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></p>
    <p class="cabecera-titulo"><a href="{root}index.html">{E(CFG['title'])}</a></p>
    <p class="issn">e-ISSN {CFG['issn_online']} · Acceso abierto · {E(CFG['frequency'].split(' (')[0])}</p>
  </div>
  <nav aria-label="Principal"><ul class="marco">{nav}</ul></nav>
</header>
<main id="contenido" class="marco">
{body}
</main>
<footer class="pie">
  <div class="marco">
    <p><strong>{E(CFG['title'])}</strong> · e-ISSN {CFG['issn_online']} · Editada por <a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a>, {E(CFG['country'])}.</p>
    <p>Salvo indicación en contrario, los contenidos se publican bajo licencia <a rel="license" href="{lic['url']}">{E(lic['name'])}</a>. {E(CFG['apc'])}</p>
    <p><a href="{root}politicas.html">Políticas editoriales</a> · <a href="{root}oai/static.xml">OAI-PMH</a> · <a href="{root}atom.xml">Atom</a> · <a href="{root}sitemap.xml">Mapa del sitio</a> · <a href="{root}contacto.html">Contacto</a></p>
  </div>
</footer>
</body>
</html>
"""
    write(path, doc)


def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


def article_line(ed, a, root):
    authors = "; ".join(author_name(x) for x in a["authors"])
    title = E(a["title"])
    if a["has_landing"]:
        title = f'<a href="{root}fichas/{a["id"]}.html">{title}</a>'
    pdf = f' <a class="pdf" href="{pdf_href(root, a["pdf"])}" aria-label="PDF de «{E(a["title"])}»">PDF</a>' if a["pdf"] else ""
    au = f'<p class="autores">{E(authors)}</p>' if authors else ""
    star = (f' <a class="distintivo" href="{root}mejores.html#a{AWARDED[a["id"]]}">★ Mejor ponencia</a>'
            if a["id"] in AWARDED else "")
    return f'<li class="articulo"><p class="titulo">{title}{pdf}{star}</p>{au}</li>'


# ---------------------------------------------------------------- citas
def cite_apa(ed, a):
    names = [f"{x['family']}, {' '.join(p[0] + '.' for p in x['given'].replace('-', ' ').split() if p)}".rstrip(", ")
             for x in a["authors"]]
    if len(names) > 1:
        au = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        au = names[0] if names else ""
    url = f"{BASE}fichas/{a['id']}.html"
    if is_journal(ed):
        return f"{au} ({ed['year']}). {a['title']}. <i>{CFG['title']}</i>, <i>{ed['volume']}</i>. {url}"
    return f"{au} ({ed['year']}). {a['title']}. En <i>{ed_long(ed)}</i> ({ed['place']}). {CFG['publisher_short']}. {url}"


def bibtex(ed, a):
    key = a["id"].replace("JENUI_", "jenui")
    authors = " and ".join(author_inverted(x) for x in a["authors"])
    if is_journal(ed):
        kind, venue = "article", f"  journal   = {{{CFG['title']}}},\n  volume    = {{{ed['volume']}}},\n  issn      = {{{CFG['issn_online']}}},\n"
    else:
        kind, venue = "inproceedings", f"  booktitle = {{{ed_long(ed)}}},\n  address   = {{{ed['place']}}},\n"
    return (f"@{kind}{{{key},\n  author    = {{{authors}}},\n  title     = {{{a['title']}}},\n{venue}"
            f"  year      = {{{ed['year']}}},\n"
            + (f"  pages     = {{{a['pages'][0]}--{a['pages'][1]}}},\n" if a.get("pages") else "")
            + f"  publisher = {{{CFG['publisher']}}},\n"
            f"  url       = {{{BASE}fichas/{a['id']}.html}}\n}}")


def ris(ed, a):
    lines = ["TY  - " + ("JOUR" if is_journal(ed) else "CONF")]
    lines += [f"AU  - {author_inverted(x)}" for x in a["authors"]]
    lines += [f"TI  - {a['title']}", f"PY  - {ed['year']}"]
    if is_journal(ed):
        lines += [f"JO  - {CFG['title']}", f"VL  - {ed['volume']}", f"SN  - {CFG['issn_online']}"]
    else:
        lines += [f"T2  - {ed_long(ed)}", f"CY  - {ed['place']}"]
    lines += [f"PB  - {CFG['publisher']}", f"UR  - {BASE}fichas/{a['id']}.html"]
    if a.get("pdf"):
        lines.append(f"L1  - {PDF_BASE}{a['pdf']}")
    if a.get("pages"):
        lines += [f"SP  - {a['pages'][0]}", f"EP  - {a['pages'][1]}"]
    for k in a.get("keywords", []):
        lines.append(f"KW  - {k}")
    if a.get("abstract"):
        lines.append(f"AB  - {a['abstract']}")
    lines.append("ER  - ")
    return "\n".join(lines)


# ---------------------------------------------------------------- páginas de artículo
def article_page(ed, a):
    path = f"fichas/{a['id']}.html"
    root = "../"
    url = BASE + path
    pdf_url = PDF_BASE + a["pdf"] if a["pdf"] else None
    lic = CFG["license"]
    m = []  # metaetiquetas Highwire Press (Google Scholar) y Dublin Core
    m.append(("citation_title", a["title"]))
    for x in a["authors"]:
        m.append(("citation_author", author_inverted(x)))
    m.append(("citation_publication_date", str(ed["year"])))
    if is_journal(ed):
        m += [("citation_journal_title", CFG["title"]), ("citation_journal_abbrev", CFG["abbrev_iso4"]),
              ("citation_issn", CFG["issn_online"]), ("citation_volume", str(ed["volume"]))]
    else:
        m.append(("citation_conference_title", ed_long(ed)))
    m += [("citation_publisher", CFG["publisher"]), ("citation_language", "es"),
          ("citation_abstract_html_url", url)]
    if pdf_url:
        m.append(("citation_pdf_url", pdf_url))
    if a.get("pages"):
        m += [("citation_firstpage", str(a["pages"][0])), ("citation_lastpage", str(a["pages"][1]))]
    if a.get("keywords"):
        m.append(("citation_keywords", "; ".join(a["keywords"])))
    m.append(("DC.title", a["title"]))
    for x in a["authors"]:
        m.append(("DC.creator", author_inverted(x)))
    m += [("DC.date", str(ed["year"])), ("DC.type", "Text.Serial.Journal" if is_journal(ed) else "Text.Proceedings"),
          ("DC.format", "application/pdf"), ("DC.identifier", url), ("DC.language", "es"),
          ("DC.publisher", CFG["publisher"]), ("DC.rights", lic["url"]),
          ("DC.source", f"{CFG['title']}; Vol. {ed['volume']} ({ed['year']})" if is_journal(ed) else ed_long(ed))]
    if is_journal(ed):
        m.append(("DC.source.ISSN", CFG["issn_online"]))
    for k in a.get("keywords", []):
        m.append(("DC.subject", k))
    if a.get("abstract"):
        m.append(("DC.description", a["abstract"]))
    if a.get("abstract_en"):
        m.append(("DC.description", a["abstract_en"]))
    meta = "".join(f'<meta name="{k}" content="{E(v)}">\n' for k, v in m)

    ld = {
        "@context": "https://schema.org",
        "@type": "ScholarlyArticle",
        "@id": url,
        "headline": a["title"][:110],
        "name": a["title"],
        "author": [{"@type": "Person", "name": author_name(x), "familyName": x["family"], "givenName": x["given"]}
                   for x in a["authors"]],
        "datePublished": str(ed["year"]),
        "inLanguage": "es",
        "isAccessibleForFree": True,
        "license": lic["url"],
        "url": url,
        "publisher": {"@type": "Organization", "name": CFG["publisher"], "url": CFG["publisher_url"]},
    }
    if pdf_url:
        ld["encoding"] = {"@type": "MediaObject", "encodingFormat": "application/pdf", "contentUrl": pdf_url}
    if a.get("abstract"):
        ld["abstract"] = a["abstract"]
    if a.get("pages"):
        ld["pageStart"], ld["pageEnd"] = str(a["pages"][0]), str(a["pages"][1])
    if a.get("keywords"):
        ld["keywords"] = a["keywords"]
    if is_journal(ed):
        ld["isPartOf"] = {"@type": "PublicationVolume", "volumeNumber": str(ed["volume"]),
                          "datePublished": str(ed["year"]),
                          "isPartOf": {"@type": "Periodical", "name": CFG["title"], "issn": CFG["issn_online"],
                                       "publisher": {"@type": "Organization", "name": CFG["publisher"]}}}
    else:
        ld["isPartOf"] = {"@type": "Book", "name": ed_long(ed), "datePublished": str(ed["year"])}
    head = meta + '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"

    authors = "".join(f"<li>{E(author_name(x))}</li>" for x in a["authors"])
    kw = ""
    if a.get("keywords"):
        kw = "<h2>Palabras clave</h2><ul class=\"etiquetas\">" + "".join(f"<li>{E(k)}</li>" for k in a["keywords"]) + "</ul>"
    if a.get("abstract_en"):
        kw += ('<h2 lang="en">Abstract</h2><p class="resumen" lang="en">' + E(a["abstract_en"]) + "</p>")
    if a.get("keywords_en"):
        kw += ('<h2 lang="en">Keywords</h2><ul class="etiquetas" lang="en">' + "".join(f"<li>{E(k)}</li>" for k in a["keywords_en"]) + "</ul>")
    abstract = (f"<h2>Resumen</h2><p class=\"resumen\">{E(a['abstract'])}</p>" if a.get("abstract")
                else '<h2>Resumen</h2><p class="nota">Resumen no disponible en los metadatos. Consulte el texto completo en PDF.</p>')
    where = (f'<a href="{root}volumenes/{ed["year"]}.html">{CFG["title"]}, Vol. {ed["volume"]} ({ed["year"]})</a>'
             if is_journal(ed) else f'<a href="{root}volumenes/{ed["year"]}.html">{ed_long(ed)}</a> ({E(ed["place_dates"])})')
    pdf_btn = f'<p><a class="boton" href="{pdf_href(root, a["pdf"])}">Texto completo (PDF)</a></p>' if a["pdf"] else ""
    body = f"""
<nav class="migas" aria-label="Ruta"><a href="{root}archivo.html">Archivo</a> › <a href="{root}volumenes/{ed['year']}.html">{E(ed_title(ed))}</a> › {E(a['section'] or 'Artículo')}</nav>
<article class="ficha">
  <p class="seccion">{E(a['section'])}</p>
  {f'<p class="distintivo"><a href="{root}mejores.html#a{AWARDED[a["id"]]}">★ Mejor ponencia JENUI {AWARDED[a["id"]]}</a></p>' if a["id"] in AWARDED else ""}
  <h1>{E(a['title'])}</h1>
  <ul class="lista-autores">{authors}</ul>
  {('<p class="instituciones">' + E("; ".join(a["institutions"])) + "</p>") if a.get("institutions") else ""}
  <p class="publicado">Publicado en {where}{f", págs. {a['pages'][0]}–{a['pages'][1]}" if a.get("pages") else ""}</p>
  {pdf_btn}
  {abstract}
  {kw}
  <h2>Cómo citar</h2>
  <p class="cita">{cite_apa(ed, a)}</p>
  <details><summary>BibTeX</summary><pre>{E(bibtex(ed, a))}</pre></details>
  <details><summary>RIS (Zotero, Mendeley, EndNote)</summary><pre>{E(ris(ed, a))}</pre></details>
  <h2>Licencia</h2>
  <p>Este artículo se publica en acceso abierto bajo licencia <a rel="license" href="{lic['url']}">{E(lic['name'])}</a>. Los autores conservan los derechos de autor.</p>
</article>
"""
    desc = (a.get("abstract") or f"{a['title']}. {', '.join(author_name(x) for x in a['authors'])}. {ed_long(ed)}, {ed['year']}.")[:300]
    page(path, f"{a['title']} | {CFG['short_title']}", body, head, desc)


# ---------------------------------------------------------------- volúmenes
def volume_page(ed):
    path = f"volumenes/{ed['year']}.html"
    root = "../"
    sections = []
    cur = None
    for a in ed["articles"]:
        if cur is None or cur[0] != a["section"]:
            cur = (a["section"], [])
            sections.append(cur)
        cur[1].append(a)
    parts = []
    for name, arts in sections:
        h = f'<h2 id="{slug(name) or "articulos"}">{E(name or "Artículos")}</h2>'
        parts.append(h + '<ol class="sumario">' + "".join(article_line(ed, a, root) for a in arts) + "</ol>")
    full = "".join(f'<li><a href="{pdf_href(root, v["pdf"])}">{E(v["label"])}</a></li>' for v in ed["full_volume"])
    full = f'<ul class="volumen-completo">{full}</ul>' if full else ""
    idx = [x["year"] for x in EDITIONS]
    i = idx.index(ed["year"])
    prev = f'<a href="{EDITIONS[i-1]["year"]}.html">← {E(ed_title(EDITIONS[i-1]))}</a>' if i > 0 else ""
    nxt = f'<a href="{EDITIONS[i+1]["year"]}.html">{E(ed_title(EDITIONS[i+1]))} →</a>' if i + 1 < len(EDITIONS) else ""
    kind = (f"Volumen {ed['volume']} · e-ISSN {CFG['issn_online']}" if is_journal(ed)
            else "Edición histórica, anterior a la publicación como revista con ISSN")
    ld = {"@context": "https://schema.org", "@type": "PublicationVolume" if is_journal(ed) else "Book",
          "name": ed_long(ed), "datePublished": str(ed["year"]), "url": BASE + path}
    if is_journal(ed):
        ld["volumeNumber"] = str(ed["volume"])
        ld["isPartOf"] = {"@type": "Periodical", "name": CFG["title"], "issn": CFG["issn_online"]}
    head = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"
    body = f"""
<nav class="migas" aria-label="Ruta"><a href="{root}archivo.html">Archivo</a> › {E(ed_title(ed))}</nav>
<p class="seccion">{kind}</p>
<h1>{E(ed_title(ed))}</h1>
<p class="subtitulo">{E(ed_long(ed))}<br>{E(ed['place_dates'])}{'<br>' + ed_info_html(ed) if ed_info_html(ed) else ''}</p>
<p class="nota">{len(ed['articles'])} {"artículos" if is_journal(ed) else "trabajos"}.</p>
{full}
{''.join(parts)}
<nav class="paginacion" aria-label="Volúmenes">{prev} {nxt}</nav>
"""
    page(path, f"{ed_title(ed)} | {CFG['short_title']}", body, head,
         f"{ed_long(ed)}, {ed['place_dates']}. Sumario y textos completos en acceso abierto.")


# ---------------------------------------------------------------- páginas generales
def home():
    recent = LATEST["articles"][:8]
    lis = "".join(article_line(LATEST, a, "") for a in recent)
    ld = {"@context": "https://schema.org", "@type": "Periodical", "name": CFG["title"],
          "alternateName": CFG["short_title"], "issn": CFG["issn_online"], "url": BASE,
          "inLanguage": CFG["languages"], "isAccessibleForFree": True, "license": CFG["license"]["url"],
          "startDate": str(CFG["first_journal_year"]),
          "publisher": {"@type": "Organization", "name": CFG["publisher"], "url": CFG["publisher_url"]}}
    head = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"
    body = f"""
<section class="portada">
  <h1>{E(CFG['title'])}</h1>
  <p class="lema">Revista anual de acceso abierto sobre la enseñanza universitaria de la informática. Publica como artículos, revisados por pares, las ponencias, pósteres y recursos docentes que se presentan en las Jornadas JENUI, que {E(CFG['publisher_short'])} organiza desde 1994.</p>
  <dl class="ficha-revista">
    <div><dt>e-ISSN</dt><dd>{CFG['issn_online']}</dd></div>
    <div><dt>Editor</dt><dd>{E(CFG['publisher'])}</dd></div>
    <div><dt>Periodicidad</dt><dd>{E(CFG['frequency'])}</dd></div>
    <div><dt>Acceso</dt><dd>Abierto e inmediato, sin tasas para autores ni lectores</dd></div>
    <div><dt>Licencia</dt><dd><a rel="license" href="{CFG['license']['url']}">{E(CFG['license']['name'])}</a></dd></div>
    <div><dt>Revisión</dt><dd>Por pares (ver <a href="politicas.html#revision">proceso</a>)</dd></div>
  </dl>
</section>
<section>
  <h2>Último volumen: <a href="volumenes/{LATEST['year']}.html">{E(ed_title(LATEST))}</a></h2>
  <p class="subtitulo">{E(ed_long(LATEST))} · {E(LATEST['place_dates'])}</p>
  <ol class="sumario">{lis}</ol>
  <p><a class="boton" href="volumenes/{LATEST['year']}.html">Ver el sumario completo ({len(LATEST['articles'])} artículos)</a></p>
</section>
<section>
  <h2>En cifras</h2>
  <p>{len(EDITIONS)} ediciones (1994–{EDITIONS[-1]['year']}), {num(len(ARTICLES))} artículos y {num(len(author_index()))} autores, todos con texto completo en acceso abierto.</p>
</section>
"""
    page("index.html", CFG["title"], body, head)


def acerca():
    idx = "".join(f'<li><a href="{x["url"]}">{E(x["name"])}</a></li>' for x in CFG["indexed_in"])
    body = f"""
<h1>Sobre la revista</h1>
<h2 id="enfoque">Enfoque y alcance</h2>
<p><i>{E(CFG['title'])}</i> (<i>{E(CFG['title_en'])}</i>) publica investigación y experiencias sobre la enseñanza y el aprendizaje de la informática en la universidad. Acoge artículos sobre metodologías docentes, evaluación, diseño curricular y planes de estudio, uso educativo de la tecnología e inteligencia artificial, igualdad y diversidad en las aulas de informática, prácticas y trabajos fin de estudios, recursos docentes y transferencia entre universidad y empresa.</p>
<p>La revista publica las actas de las JENUI, nacidas como foro de intercambio de ideas sobre la enseñanza universitaria de la informática. Su objetivo es promover el contacto, el intercambio y la discusión de conocimientos y experiencias entre el profesorado universitario de informática y los grupos de investigación; debatir el contenido de los programas y los métodos pedagógicos, y dar a conocer temas y enfoques innovadores que mejoren la docencia de la informática en las universidades.</p>
<p>Acepta artículos de cuatro categorías: experiencias docentes, recursos educativos, investigación en educación y reflexiones. Las áreas temáticas de la convocatoria de 2026 fueron:</p>
<ul>
  <li>Innovación educativa y tecnologías emergentes.</li>
  <li>Evaluación y calidad del aprendizaje y de la docencia.</li>
  <li>Competencias, empleabilidad e inclusión.</li>
  <li>Ética, sostenibilidad y compromiso social.</li>
  <li>Estrategias institucionales y gestión académica.</li>
  <li>Didáctica de la informática en otros contextos.</li>
</ul>
<p>Se dirige al profesorado universitario de informática y de disciplinas afines, a investigadores en educación en ingeniería y a responsables de la gestión académica.</p>
<h2 id="tipos">Tipos de artículo</h2>
<ul>
  <li><b>Ponencias</b>: artículos completos de investigación o de experiencia docente evaluada.</li>
  <li><b>Pósteres</b>: artículos breves con resultados preliminares o experiencias acotadas.</li>
  <li><b>Recursos docentes</b>: materiales y herramientas reutilizables, con su evaluación.</li>
  <li><b>Artículos relevantes</b> y conferencias invitadas.</li>
</ul>
<h2 id="historia">Historia</h2>
<p>En 1994 Pedro Blesa, profesor de la Universidad Politécnica de Valencia, organizó una reunión sobre docencia que acabó convirtiéndose en las Jornadas sobre la Enseñanza Universitaria de la Informática (JENUI). A la primera edición asistió una treintena de profesores; hoy las Jornadas reúnen a un centenar de personas, en su mayoría profesorado universitario de informática, y son un referente para la docencia de la informática en las universidades españolas. En ellas se presentan trabajos sobre innovación docente, planes de estudios y preparación del alumnado para la profesión, junto con nuevos recursos docentes.</p>
<p>Al crecer las Jornadas se vio necesaria una entidad que velara por su celebración y su calidad. En 1999, en las JENUI de La Almunia de Doña Godina, se creó la comisión que redactó los estatutos, y en las JENUI de 2000, en Alcalá de Henares, diez socios fundadores firmaron el acta de creación de la Asociación de Enseñantes Universitarios de la Informática (AENUI). Su primera asamblea, en las JENUI de 2001, eligió como primer coordinador a Pedro Blesa. Le han sucedido Marián Díaz Fondón (hasta 2006), Gloria Martínez (hasta 2009), Juan José Escribano Otero (hasta 2013), Joe Miró (hasta 2018) y Faraón Llorens (hasta 2024). El coordinador actual es David López.</p>
<p>AENUI vela por el mantenimiento y el desarrollo de las JENUI y confía cada año su organización a una universidad distinta, de modo que las Jornadas han recorrido toda la geografía española. Hoy son una de las citas más relevantes para el profesorado universitario de informática.</p>
<p>Las Jornadas sobre la Enseñanza Universitaria de la Informática (JENUI) se celebran desde 1994. Desde 2016 sus actas se publican como revista con e-ISSN {CFG['issn_online']}, con un volumen por año: el volumen 1 corresponde a las XXII Jornadas (Almería, 2016). El <a href="archivo.html">archivo</a> conserva también las actas de las ediciones de 1994 a 2015.</p>
<h2 id="datos">Datos de la revista</h2>
<dl class="ficha-revista">
  <div><dt>Título</dt><dd>{E(CFG['title'])}</dd></div>
  <div><dt>Título abreviado</dt><dd>{E(CFG['abbrev_iso4'])}</dd></div>
  <div><dt>e-ISSN</dt><dd>{CFG['issn_online']}</dd></div>
  <div><dt>Editor</dt><dd><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></dd></div>
  <div><dt>Dirección</dt><dd>{txt(CFG['publisher_address'])}</dd></div>
  <div><dt>País</dt><dd>{E(CFG['country'])}</dd></div>
  <div><dt>Periodicidad</dt><dd>{E(CFG['frequency'])}</dd></div>
  <div><dt>Primer volumen</dt><dd>{CFG['first_journal_year']}</dd></div>
  <div><dt>Idiomas</dt><dd>{txt(CFG['languages_text'])}</dd></div>
  <div><dt>Materias</dt><dd>{E(', '.join(CFG['subjects']))}</dd></div>
  <div><dt>Soporte</dt><dd>Electrónico, en línea (PDF)</dd></div>
</dl>
<h2 id="indexacion">Indexación y difusión</h2>
<ul>{idx}</ul>
<p>Los metadatos de todos los artículos están disponibles mediante <a href="oai/static.xml">OAI-PMH</a>, en <a href="atom.xml">Atom</a> y en el <a href="sitemap.xml">mapa del sitio</a>, y cada ficha incluye metadatos Dublin Core, Highwire Press (Google Scholar) y schema.org.</p>
"""
    page("acerca.html", f"Sobre la revista | {CFG['short_title']}", body)


def comite():
    groups = {}
    for m in CFG["editorial_board"]:
        groups.setdefault(m["role"], []).append(m)
    parts = []
    for role, ms in groups.items():
        lis = "".join(
            f"<li><b>{txt(m['name'])}</b>{(' · ' + E(m['position'])) if m.get('position') else ''}, {txt(m['affiliation'])} ({txt(m['country'])})"
            + (f' · <a href="https://orcid.org/{E(m["orcid"])}">ORCID</a>' if m.get("orcid") else "") + "</li>"
            for m in ms)
        parts.append(f"<h2>{E(role)}</h2><ul class=\"comite\">{lis}</ul>")
    pcm = CFG.get("program_committee")
    if pcm:
        lis = "".join(f"<li>{E(x['name'])}, {E(x['affiliation'])}</li>" for x in pcm["members"])
        parts.append(f"<h2>Comité de programa (revisores), {E(pcm['volume'])}</h2>"
                     f"<p class=\"nota\">{len(pcm['members'])} personas. Fuente: {E(pcm['source'])}.</p>"
                     f"<ul class=\"comite\">{lis}</ul>")
    body = f"""
<h1>Comité editorial</h1>
<p>El equipo editorial lo nombra la junta directiva de {E(CFG['publisher_short'])}. Para cada volumen, el comité de programa de las Jornadas actúa como cuerpo de revisores; su composición se publica en el volumen correspondiente.</p>
{''.join(parts)}
"""
    page("comite.html", f"Comité editorial | {CFG['short_title']}", body)


def paras(v):
    """Lista de párrafos de config.json: '- ' abre un punto de lista; [[texto|ruta]] es un enlace interno."""
    if isinstance(v, str):
        v = [v]
    out, items = [], []
    def link(t):
        return re.sub(r"\[\[(.+?)\|(.+?)\]\]", lambda m: f'<a href="{E(m.group(2))}">{m.group(1)}</a>', t)
    for x in v + [""]:
        if x.startswith("- "):
            items.append(f"<li>{link(txt(x[2:]))}</li>")
            continue
        if items:
            out.append("<ul>" + "".join(items) + "</ul>")
            items = []
        if x:
            out.append(f"<p>{link(txt(x))}</p>")
    return "\n".join(out)


def politicas():
    lic = CFG["license"]
    body = f"""
<h1>Políticas editoriales</h1>
<nav class="indice-local" aria-label="En esta página"><ul>
<li><a href="#acceso">Acceso abierto</a></li><li><a href="#licencia">Licencia y derechos de autor</a></li>
<li><a href="#tasas">Tasas</a></li><li><a href="#revision">Revisión por pares</a></li>
<li><a href="#etica">Ética de la publicación</a></li><li><a href="#plagio">Plagio</a></li>
<li><a href="#ia">Uso de inteligencia artificial</a></li><li><a href="#preservacion">Preservación</a></li>
<li><a href="#autoarchivo">Autoarchivo</a></li><li><a href="#privacidad">Privacidad</a></li>
</ul></nav>
<h2 id="acceso">Acceso abierto</h2>
<p>La revista ofrece acceso abierto inmediato a todo su contenido, sin periodo de embargo ni registro, conforme a la definición de la Budapest Open Access Initiative: cualquier persona puede leer, descargar, copiar, distribuir, imprimir, buscar o enlazar los textos completos.</p>
<h2 id="licencia">Licencia y derechos de autor</h2>
<p>Los artículos se publican bajo licencia <a rel="license" href="{lic['url']}">{E(lic['name'])}</a>{'' if lic.get('confirmed') else ' <mark class="pendiente">PENDIENTE: confirmar la licencia</mark>'}. Los autores conservan los derechos de autor sin restricciones y conceden a la revista el derecho de primera publicación.</p>
<h2 id="tasas">Tasas</h2>
<p>{E(CFG['apc'])}</p>
<h2 id="revision">Revisión por pares</h2>
{paras(CFG['peer_review'])}
<p>El proceso y los criterios se detallan en la <a href="https://aenui.org/wp-content/uploads/2025/11/2026_Guia_proceso_de_revision_JENUI_2026.pdf">Guía del revisor de JENUI</a>.</p>
<h2 id="etica">Ética de la publicación</h2>
<p>La revista sigue las directrices del <a href="https://publicationethics.org/">Committee on Publication Ethics (COPE)</a>. Los autores garantizan que el artículo es original, que no se ha publicado ni está en evaluación en otro medio, que todas las personas firmantes han contribuido de forma sustancial y que se han obtenido los permisos necesarios para datos de estudiantes. Las quejas, correcciones y retractaciones se gestionan según los diagramas de COPE y se publican como fe de erratas enlazada al trabajo original.</p>
<h2 id="plagio">Detección de plagio</h2>
<p>Los envíos pueden someterse a herramientas de detección de similitud. Un artículo con plagio o autoplagio no declarado se rechaza; si se detecta después de publicado, se retracta.</p>
<h2 id="ia">Uso de inteligencia artificial</h2>
<p>Las herramientas de IA generativa no pueden figurar como autoras. Su uso en la redacción, el análisis de datos o la generación de materiales debe declararse en el artículo. Las personas revisoras no deben subir los manuscritos a servicios de IA que no garanticen su confidencialidad.</p>
<h2 id="preservacion">Preservación digital</h2>
{paras(CFG['preservation'])}
<h2 id="autoarchivo">Autoarchivo</h2>
<p>Se permite y anima a los autores a depositar la versión publicada en repositorios institucionales o temáticos y en su web personal, citando la publicación original con su enlace.</p>
<h2 id="privacidad">Privacidad</h2>
<p>Los nombres y direcciones de correo electrónico que se facilitan a la revista se usan solo para los fines declarados de la gestión editorial y no se ceden a terceros.</p>
"""
    page("politicas.html", f"Políticas editoriales | {CFG['short_title']}", body)


def envios():
    body = f"""
<h1>Envíos y normas para autores</h1>
<p>Los envíos se hacen en la convocatoria anual de las Jornadas JENUI, que se publica cada noviembre en la web de la edición correspondiente y en <a href="https://aenui.org/jenui/#informacion-para-autores-y-revisores">aenui.org</a>. Se aceptan ponencias y pósteres en cuatro categorías: experiencias docentes, recursos educativos, investigación en educación y reflexiones. También se aceptan artículos de especial relevancia ya publicados en congresos o revistas de referencia, de los que las actas recogen un resumen.</p>
<h2>Guías para autores</h2>
<ul>
  <li><a href="https://aenui.org/wp-content/uploads/2025/11/2026_Que_se_espera_trabajo_JENUI.pdf">¿Qué se espera de un trabajo de JENUI?</a></li>
  <li><a href="https://aenui.org/wp-content/uploads/2025/11/2026_Que_se_espera_articulo_especial_relevancia.pdf">¿Qué se espera de un artículo de especial relevancia?</a></li>
  <li><a href="https://aenui.org/wp-content/uploads/2025/11/2026_Recomendaciones_genero_para_trabajos_JENUI.pdf">Recomendaciones para la inclusión de la perspectiva de género en los trabajos de JENUI</a></li>
  <li><a href="https://aenui.org/wp-content/uploads/2026/02/checklist_errores_frecuentes_formato_JENUI.pdf">Errores de formato frecuentes: lista de comprobación para autores</a></li>
</ul>
<h2>Plantillas</h2>
<p>Toda contribución debe seguir rigurosamente el formato de estas plantillas; las que no lo cumplan no se aceptan.</p>
<ul>
  <li>Ponencias y pósteres: <a href="https://aenui.org/wp-content/uploads/2025/11/2026_EstiloJenuiPonenciaPosterLatex.zip">LaTeX</a> · <a href="https://aenui.org/wp-content/uploads/2026/11/EstiloJenuiPonenciaPosterWord_2027.zip">Microsoft Word</a></li>
  <li>Artículos de especial relevancia: <a href="https://aenui.org/wp-content/uploads/2024/11/EstiloJenuiRelevanteLatex.zip">LaTeX</a> · <a href="https://aenui.org/wp-content/uploads/2024/11/EstiloJenuiRelevanteWord.zip">Microsoft Word</a></li>
</ul>
<h2>Requisitos del manuscrito</h2>
<ul>
  <li>Artículo original e inédito, no enviado a la vez a otro medio.</li>
  <li>Plantilla oficial basada en la de los congresos IEEE, que fija la extensión y el formato de cada tipo de artículo.</li>
  <li>Resumen y palabras clave en español, y resumen (<i>Abstract</i>) también en inglés.</li>
  <li>Para cada autor: nombre completo, departamento, universidad u organización, ciudad, país y ORCID o correo.</li>
  <li>Referencias en estilo IEEE (el de la plantilla), con DOI o URL cuando existan.</li>
  <li>La versión enviada a revisión debe estar anonimizada: no puede identificar a los autores.</li>
  <li>Declaración de uso de IA y de permisos sobre datos de estudiantes, si procede.</li>
</ul>
<h2>Proceso</h2>
<ol>
  <li>Envío en la convocatoria anual.</li>
  <li>Revisión por pares (ver <a href="politicas.html#revision">política</a>).</li>
  <li>Notificación con los informes de revisión.</li>
  <li>Versión final y cesión del derecho de primera publicación.</li>
  <li>Publicación del volumen en julio, coincidiendo con las Jornadas.</li>
</ol>
<h2>Fechas</h2>
<p>Cada artículo publicado indica las fechas de recepción y aceptación. <mark class="pendiente">PENDIENTE: añadir esas fechas a los datos de los artículos.</mark></p>
<p>{E(CFG['apc'])}</p>
"""
    page("envios.html", f"Envíos | {CFG['short_title']}", body)


def contacto():
    body = f"""
<h1>Contacto</h1>
<dl class="ficha-revista">
  <div><dt>Contacto editorial</dt><dd>{txt(CFG['contact_name'])}{f' · <a href="mailto:{E(CFG["contact_person_email"])}">{E(CFG["contact_person_email"])}</a>' if CFG.get("contact_person_email") else ''}</dd></div>
  <div><dt>Correo de la revista (entidad editora)</dt><dd><a href="mailto:{E(CFG['contact_email'])}">{E(CFG['contact_email'])}</a></dd></div>
  <div><dt>Editor</dt><dd><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></dd></div>
  <div><dt>Dirección</dt><dd>{txt(CFG['publisher_address'])}</dd></div>
</dl>
"""
    page("contacto.html", f"Contacto | {CFG['short_title']}", body)


def mejores():
    years = {}
    for x in AWARDS:
        years.setdefault(x["year"], []).append(x)
    parts = []
    for y in sorted(years, reverse=True):
        lis = []
        for x in years[y]:
            if x.get("id") in BY_ID:
                ed, a = BY_ID[x["id"]]
                lis.append(article_line(ed, a, ""))
            else:
                lis.append(f'<li class="articulo"><p class="titulo">{E(x.get("title", ""))}</p></li>')
        parts.append(f'<h2 id="a{y}">JENUI {y}</h2><ol class="sumario">{"".join(lis)}</ol>')
    body = f"""
<h1>Mejores ponencias</h1>
<p>Desde la edición de 2003, en cada edición de las Jornadas se eligen dos de las ponencias presentadas como mejores ponencias (en 2020, celebrada en formato virtual, fueron cuatro).</p>
{''.join(parts)}
"""
    page("mejores.html", f"Mejores ponencias | {CFG['short_title']}", body)


def archivo():
    def li(ed):
        return (f'<li><a href="volumenes/{ed["year"]}.html"><b>{E(ed_title(ed))}</b></a> · {E(ed["place_dates"])}'
                f' <span class="nota">({len(ed["articles"])} {"artículos" if is_journal(ed) else "trabajos"})</span>'
                + (f'<br><span class="nota">{ed_info_html(ed)}</span>' if ed_info_html(ed) else "") + "</li>")
    body = f"""
<h1>Archivo</h1>
<h2>Revista (desde {CFG['first_journal_year']}, e-ISSN {CFG['issn_online']})</h2>
<ul class="archivo">{''.join(li(e) for e in reversed(JOURNAL))}</ul>
<h2>Ediciones históricas (1994–{CFG['first_journal_year'] - 1})</h2>
<p class="nota">Actas de las Jornadas anteriores a su publicación como revista con ISSN.</p>
<ul class="archivo">{''.join(li(e) for e in reversed(EDITIONS) if not is_journal(e))}</ul>
"""
    page("archivo.html", f"Archivo | {CFG['short_title']}", body)


_AUTHOR_INDEX = None


def author_index():
    global _AUTHOR_INDEX
    if _AUTHOR_INDEX is None:
        idx = {}
        for ed, a in ARTICLES:
            for x in a["authors"]:
                k = author_inverted(x)
                idx.setdefault(k, []).append((ed, a))
        _AUTHOR_INDEX = idx
    return _AUTHOR_INDEX


def autores():
    idx = author_index()
    keys = sorted(idx, key=lambda k: unicodedata.normalize("NFKD", k).encode("ascii", "ignore").decode().lower())
    letters, parts, cur = [], [], None
    for k in keys:
        L = (unicodedata.normalize("NFKD", k[:1]).encode("ascii", "ignore").decode() or "#").upper()
        if L != cur:
            if cur is not None:
                parts.append("</ul>")
            cur = L
            letters.append(L)
            parts.append(f'<h2 id="l-{L}">{L}</h2><ul class="indice-autores">')
        works = ", ".join(
            (f'<a href="fichas/{a["id"]}.html" title="{E(a["title"])}">{ed["year"]}</a>' if a["has_landing"] else str(ed["year"]))
            for ed, a in idx[k])
        parts.append(f"<li>{E(k)} <span class=\"nota\">{works}</span></li>")
    parts.append("</ul>")
    nav = " ".join(f'<a href="#l-{L}">{L}</a>' for L in letters)
    body = f"""<h1>Índice de autores</h1>
<p class="nota">{num(len(keys))} nombres tal como figuran en las actas. Cada año enlaza a la ficha del artículo.</p>
<nav class="letras" aria-label="Letras">{nav}</nav>
{''.join(parts)}"""
    page("autores.html", f"Índice de autores | {CFG['short_title']}", body)


def buscar():
    recs = [{"i": a["id"], "y": ed["year"], "t": a["title"],
             "a": "; ".join(author_name(x) for x in a["authors"]),
             "k": ", ".join(a.get("keywords", [])), "l": a["has_landing"], "p": pdf_href("", a["pdf"]) if a["pdf"] else ""}
            for ed, a in ARTICLES]
    write("buscar.json", json.dumps(recs, ensure_ascii=False, separators=(",", ":")))
    body = """<h1>Buscar</h1>
<form class="buscador" role="search" onsubmit="return false">
  <label for="q">Título, autor o palabra clave</label>
  <input id="q" type="search" autocomplete="off" placeholder="p. ej. evaluación continua, aprendizaje basado en proyectos…">
</form>
<p id="estado" class="nota" aria-live="polite">Cargando índice…</p>
<ol id="resultados" class="sumario"></ol>
<script>
(function(){
  var norm=function(s){return (s||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();};
  var esc=function(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});};
  var data=[], q=document.getElementById('q'), out=document.getElementById('resultados'), st=document.getElementById('estado');
  fetch('buscar.json').then(function(r){return r.json();}).then(function(d){
    data=d.map(function(r){r.n=norm(r.t+' '+r.a+' '+r.k+' '+r.y);return r;});
    st.textContent=data.length+' artículos indexados.';
    var p=new URLSearchParams(location.search).get('q'); if(p){q.value=p;run();}
  });
  function run(){
    var terms=norm(q.value).split(/\\s+/).filter(Boolean);
    if(!terms.length){out.innerHTML='';st.textContent=data.length+' artículos indexados.';return;}
    var hits=data.filter(function(r){return terms.every(function(t){return r.n.indexOf(t)>=0;});});
    hits.sort(function(a,b){return b.y-a.y;});
    st.textContent=hits.length+' resultados'+(hits.length>200?' (se muestran 200)':'')+'.';
    out.innerHTML=hits.slice(0,200).map(function(r){
      var t=r.l?'<a href="fichas/'+r.i+'.html">'+esc(r.t)+'</a>':esc(r.t);
      var pdf=r.p?' <a class="pdf" href="'+r.p+'">PDF</a>':'';
      return '<li class="articulo"><p class="titulo">'+t+pdf+'</p><p class="autores">'+esc(r.a)+' · '+r.y+'</p></li>';
    }).join('');
  }
  q.addEventListener('input',run);
})();
</script>"""
    page("buscar.html", f"Buscar | {CFG['short_title']}", body)


# ---------------------------------------------------------------- ficheros para indexadores
def sitemap():
    urls = ["index.html", "acerca.html", "comite.html", "politicas.html", "envios.html", "archivo.html",
            "autores.html", "contacto.html", "mejores.html"]
    urls += [f"volumenes/{e['year']}.html" for e in EDITIONS]
    urls += [f"fichas/{a['id']}.html" for _, a in ARTICLES if a["has_landing"]]
    body = "".join(f"<url><loc>{xesc(BASE + u)}</loc></url>\n" for u in urls)
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")
    write("robots.txt", "User-agent: *\nDisallow: /\n" if NOINDEX
          else f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n")


def atom():
    entries = []
    for a in LATEST["articles"]:
        if not a["has_landing"]:
            continue
        url = f"{BASE}fichas/{a['id']}.html"
        au = "".join(f"<author><name>{xesc(author_name(x))}</name></author>" for x in a["authors"])
        summ = f"<summary>{xesc(a['abstract'])}</summary>" if a.get("abstract") else ""
        entries.append(f"<entry><id>{url}</id><title>{xesc(a['title'])}</title><link href=\"{url}\"/>"
                       f"<updated>{LATEST['year']}-07-01T00:00:00Z</updated>{au}{summ}</entry>")
    write("atom.xml", f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
          f"<id>{BASE}</id><title>{xesc(CFG['title'])}</title><link href=\"{BASE}\"/>"
          f"<link rel=\"self\" href=\"{BASE}atom.xml\"/><updated>{TODAY}T00:00:00Z</updated>\n"
          + "\n".join(entries) + "\n</feed>\n")


def oai_static():
    """OAI-PMH Static Repository (https://www.openarchives.org/OAI/2.0/guidelines-static-repository.htm).
    Un servicio OAI 'Static Repository Gateway' (o la herramienta de cualquier agregador) lo expone como
    OAI-PMH completo. Se incluyen solo los artículos de la etapa como revista y los que tienen ficha."""
    host = re.sub(r"^https?://", "", BASE).split("/")[0]
    recs = []
    for ed, a in ARTICLES:
        if not a["has_landing"]:
            continue
        url = f"{BASE}fichas/{a['id']}.html"
        dc = [f"<dc:title xml:lang=\"es\">{xesc(a['title'])}</dc:title>"]
        dc += [f"<dc:creator>{xesc(author_inverted(x))}</dc:creator>" for x in a["authors"]]
        dc += [f"<dc:subject>{xesc(k)}</dc:subject>" for k in a.get("keywords", [])]
        if a.get("abstract"):
            dc.append(f"<dc:description xml:lang=\"es\">{xesc(a['abstract'])}</dc:description>")
        if a.get("abstract_en"):
            dc.append(f"<dc:description xml:lang=\"en\">{xesc(a['abstract_en'])}</dc:description>")
        dc += [f"<dc:publisher>{xesc(CFG['publisher'])}</dc:publisher>", f"<dc:date>{ed['year']}</dc:date>",
               "<dc:type>info:eu-repo/semantics/article</dc:type>" if is_journal(ed)
               else "<dc:type>info:eu-repo/semantics/conferenceObject</dc:type>",
               "<dc:type>info:eu-repo/semantics/publishedVersion</dc:type>",
               "<dc:format>application/pdf</dc:format>", f"<dc:identifier>{url}</dc:identifier>"]
        if a["pdf"]:
            dc.append(f"<dc:identifier>{PDF_BASE}{a['pdf']}</dc:identifier>")
        src = (f"{CFG['title']}; Vol. {ed['volume']} ({ed['year']}); ISSN {CFG['issn_online']}" if is_journal(ed)
               else ed_long(ed))
        dc += [f"<dc:source>{xesc(src)}</dc:source>", "<dc:language>spa</dc:language>",
               f"<dc:rights>{xesc(CFG['license']['url'])}</dc:rights>",
               "<dc:rights>info:eu-repo/semantics/openAccess</dc:rights>"]
        setspec = f"vol:{ed['year']}"
        recs.append(f"""<oai:record><oai:header><oai:identifier>oai:{host}:{a['id']}</oai:identifier><oai:datestamp>{TODAY}</oai:datestamp><oai:setSpec>{setspec}</oai:setSpec></oai:header><oai:metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="http://www.openarchives.org/OAI/2.0/oai_dc/ http://www.openarchives.org/OAI/2.0/oai_dc.xsd">{''.join(dc)}</oai_dc:dc></oai:metadata></oai:record>""")
    sets = "".join(f"<oai:set><oai:setSpec>vol:{e['year']}</oai:setSpec><oai:setName>{xesc(ed_title(e))}</oai:setName></oai:set>"
                   for e in EDITIONS)
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Repository xmlns="http://www.openarchives.org/OAI/2.0/static-repository" xmlns:oai="http://www.openarchives.org/OAI/2.0/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="http://www.openarchives.org/OAI/2.0/static-repository http://www.openarchives.org/OAI/2.0/static-repository.xsd">
<Identify><oai:repositoryName>{xesc(CFG['title'])}</oai:repositoryName><oai:baseURL>{BASE}oai/static.xml</oai:baseURL><oai:protocolVersion>2.0</oai:protocolVersion><oai:adminEmail>{xesc(CFG['contact_email'] if not pending(CFG['contact_email']) else 'pendiente@example.org')}</oai:adminEmail><oai:earliestDatestamp>{TODAY}</oai:earliestDatestamp><oai:deletedRecord>no</oai:deletedRecord><oai:granularity>YYYY-MM-DD</oai:granularity></Identify>
<ListMetadataFormats><oai:metadataFormat><oai:metadataPrefix>oai_dc</oai:metadataPrefix><oai:schema>http://www.openarchives.org/OAI/2.0/oai_dc.xsd</oai:schema><oai:metadataNamespace>http://www.openarchives.org/OAI/2.0/oai_dc/</oai:metadataNamespace></oai:metadataFormat></ListMetadataFormats>
<ListRecords metadataPrefix="oai_dc">
{chr(10).join(recs)}
</ListRecords>
</Repository>
"""
    # Los conjuntos no forman parte del esquema estático; se documentan aparte.
    write("oai/static.xml", xml)
    write("oai/sets.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<ListSets xmlns:oai="http://www.openarchives.org/OAI/2.0/">{sets}</ListSets>\n')


def doaj_xml():
    """Un fichero por volumen en el formato de carga XML de DOAJ (doajArticles.xsd)."""
    for ed in JOURNAL:
        recs = []
        for a in ed["articles"]:
            if not a["has_landing"] or not a["pdf"]:
                continue
            au = "".join(f"<author><name>{xesc(author_name(x))}</name></author>" for x in a["authors"])
            ab = f'<abstract language="spa">{xesc(a["abstract"])}</abstract>' if a.get("abstract") else ""
            if a.get("abstract_en"):
                ab += f'<abstract language="eng">{xesc(a["abstract_en"])}</abstract>'
            kw = ("<keywords language=\"spa\">" + "".join(f"<keyword>{xesc(k)}</keyword>" for k in a["keywords"])
                  + "</keywords>") if a.get("keywords") else ""
            doi = f"<doi>{CFG['doi_prefix']}/{a['id'].lower()}</doi>" if CFG["doi_prefix"] else ""
            recs.append(
                f"<record><language>spa</language><publisher>{xesc(CFG['publisher'])}</publisher>"
                f"<journalTitle>{xesc(CFG['title'])}</journalTitle><eissn>{CFG['issn_online']}</eissn>"
                f"<publicationDate>{ed['year']}-07-01</publicationDate><volume>{ed['volume']}</volume>"
                + (f"<startPage>{a['pages'][0]}</startPage><endPage>{a['pages'][1]}</endPage>" if a.get("pages") else "")
                + f"{doi}"
                f"<publisherRecordId>{a['id']}</publisherRecordId><documentType>article</documentType>"
                f"<title language=\"spa\">{xesc(a['title'])}</title><authors>{au}</authors>{ab}"
                f"<fullTextUrl format=\"pdf\">{xesc(PDF_BASE + a['pdf'])}</fullTextUrl>{kw}</record>")
        write(f"doaj/JENUI_{ed['year']}.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<records>\n'
              + "\n".join(recs) + "\n</records>\n")


# ---------------------------------------------------------------- principal
def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(os.path.join(HERE, "static"), os.path.join(OUT, "static"))
    home(); acerca(); comite(); politicas(); envios(); contacto(); archivo(); mejores(); autores(); buscar()
    for ed in EDITIONS:
        volume_page(ed)
    n = 0
    for ed, a in ARTICLES:
        if a["has_landing"]:
            article_page(ed, a)
            n += 1
    sitemap(); atom(); oai_static(); doaj_xml()

    todo = []

    def walk(v, p):
        if isinstance(v, dict):
            for k, x in v.items():
                if k.startswith("_"):
                    continue
                walk(x, f"{p}.{k}" if p else k)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{p}[{i}]")
        elif pending(v):
            todo.append(p)
    walk(CFG, "")
    if not CFG["license"].get("confirmed"):
        todo.append("license.confirmed")
    print(f"Web generada en {OUT}: {len(EDITIONS)} ediciones, {n} fichas de artículo.")
    if todo:
        print(f"\nAVISO: {len(todo)} datos de config.json siguen PENDIENTES:", file=sys.stderr)
        for t in todo:
            print("  -", t, file=sys.stderr)


if __name__ == "__main__":
    main()
