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
import urllib.parse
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
    return isinstance(v, str) and ("PENDIENTE" in v or "PENDING" in v)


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
# Grafías distintas de una misma persona en el índice de autores (los artículos conservan el nombre impreso).
SAME_AUTHOR = _load_optional("autores_unificados.json", {"map": {}})["map"]
AWARDED = {x["id"]: x["year"] for x in AWARDS if x.get("id")}
BY_ID = {a["id"]: (ed, a) for ed, a in ARTICLES}


def ed_info_html(ed, sep=" · "):
    """Universidad organizadora y enlace a la web del congreso, si se conocen."""
    info = ED_INFO.get(str(ed["year"]))
    if not info:
        return ""
    out = f"{info['ordinal']} JENUI" + sep + E(info["organizer"])
    if info.get("website"):
        out += sep + f'<a href="{E(info["website"])}">{L("web del congreso", "conference website")}</a>'
    return out


# ---------------------------------------------------------------- idiomas
# La web se genera dos veces: en español (raíz) y en inglés (carpeta en/). Los artículos conservan su idioma.
LANG = "es"
EN_CFG = CFG.get("en", {})


def L(es, en):
    """Devuelve el texto en el idioma que se está generando."""
    return en if LANG == "en" else es


def C(key):
    """Valor de config.json en el idioma actual (la traducción vive en config.json, clave «en»)."""
    if LANG == "en" and key in EN_CFG:
        return EN_CFG[key]
    return CFG[key]


SECTIONS_EN = {
    "Ponencias": "Papers", "Ponencia": "Papers", "Pósteres": "Posters", "Póster": "Posters",
    "Recursos docentes": "Teaching resources", "Artículos relevantes": "Relevant articles (previously published)",
    "Premio AENUI": "AENUI Award", "Candidatos a mejor ponencia": "Best paper candidates",
    "Candidatos a mejores trabajos": "Best paper candidates", "Taller previo": "Pre-conference workshop",
    "Conferencias": "Keynotes", "Conferencia": "Keynote", "Conferencia inaugural": "Opening keynote",
    "Presentación": "Preface", "Comités": "Committees", "Editorial": "Editorial", "JENewbie": "JENewbie",
    "Mesa redonda": "Round table", "Sesión plenaria": "Plenary session",
}


# En la etapa de revista (desde 2016) lo que se publica son artículos, aunque en las Jornadas se presenten
# como ponencia o como póster; las ediciones anteriores son libros de actas y conservan su nombre.
SECTIONS_JOURNAL = {
    "Ponencias": ("Artículos", "Articles"), "Ponencia": ("Artículos", "Articles"),
    "Pósteres": ("Artículos breves (pósteres)", "Short articles (posters)"),
    "Póster": ("Artículos breves (pósteres)", "Short articles (posters)"),
    "Candidatos a mejor ponencia": ("Candidatos a mejor artículo", "Best article candidates"),
    "Candidatos a mejores trabajos": ("Candidatos a mejor artículo", "Best article candidates"),
}


def best_label(ed):
    return L("Mejor artículo", "Best article") if is_journal(ed) else L("Mejor ponencia", "Best paper")


def section_name(s, ed=None):
    if ed is not None and is_journal(ed) and s in SECTIONS_JOURNAL:
        return L(*SECTIONS_JOURNAL[s])
    return SECTIONS_EN.get(s, s) if LANG == "en" else s


MONTHS_EN = {"enero": "January", "febrero": "February", "marzo": "March", "abril": "April", "mayo": "May",
             "junio": "June", "julio": "July", "agosto": "August", "septiembre": "September", "octubre": "October",
             "noviembre": "November", "diciembre": "December"}


MONTHS_NUM = {m: i + 1 for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                                                  "agosto", "septiembre", "octubre", "noviembre", "diciembre"])}


def pub_date(ed):
    """Fecha de publicación (AAAA-MM-DD): la de data/ediciones.json ("published") o, si no la hay,
    el primer día de las jornadas, cuando se publican las actas."""
    info = ED_INFO.get(str(ed["year"])) or {}
    if info.get("published"):
        return info["published"]
    t = ed.get("place_dates") or ""
    d = re.search(r"\b(\d{1,2})\b", t.split(",", 1)[-1])
    m = re.search(r"\b(" + "|".join(MONTHS_NUM) + r")\b", t.lower())
    if d and m:
        return f"{ed['year']}-{MONTHS_NUM[m.group(1)]:02d}-{int(d.group(1)):02d}"
    return None


def date_text(iso):
    y, mo, d = iso.split("-")
    names = list(MONTHS_NUM)
    return (f"{int(d)} de {names[int(mo) - 1]} de {y}" if LANG == "es"
            else f"{int(d)} {MONTHS_EN[names[int(mo) - 1]]} {y}")


def place_dates(ed):
    s = ed["place_dates"]
    if LANG != "en":
        return s
    s = re.sub(r"(\d+) y (\d+) de (\w+) de (\d{4})",
               lambda m: f"{m.group(1)} and {m.group(2)} {MONTHS_EN.get(m.group(3).lower(), m.group(3))} {m.group(4)}", s)
    return s


def vol_label(label):
    return L(label, {"Volumen completo": "Full volume"}.get(label, label))


# ---------------------------------------------------------------- plantilla común
NAV = [
    ("index.html", "Inicio", "Home"),
    ("acerca.html", "Sobre la revista", "About"),
    ("comite.html", "Comité editorial", "Editorial board"),
    ("politicas.html", "Políticas", "Policies"),
    ("envios.html", "Envíos", "Submissions"),
    ("archivo.html", "Archivo", "Archive"),
    ("mejores.html", "Mejores artículos", "Best articles"),
    ("autores.html", "Índice de autores", "Author index"),
    ("buscar.html", "Buscar", "Search"),
    ("contacto.html", "Contacto", "Contact"),
]


LEMA = ("Revista anual de acceso abierto que publica, en formato de artículo y tras revisión por pares, los trabajos "
        "presentados en las JENUI, jornadas nacidas en 1994 como foro de intercambio de ideas sobre la enseñanza "
        "universitaria de la informática.")
LEMA_EN = ("Annual open access journal that publishes, as peer-reviewed articles, the papers presented at JENUI, "
           "a conference founded in 1994 as a forum for exchanging ideas on university teaching of computer science.")

MENU_JS = """<script>
(function(){var b=document.querySelector('.menu-boton'),n=document.getElementById('menu');if(!b||!n)return;
document.documentElement.classList.add('js');
b.addEventListener('click',function(){var o=b.getAttribute('aria-expanded')==='true';b.setAttribute('aria-expanded',String(!o));n.classList.toggle('abierto',!o);});})();
</script>"""


def up(path):
    """Prefijo relativo hasta la raíz del sitio desde la página `path` de la versión actual."""
    return "../" * (path.count("/") + (1 if LANG == "en" else 0))


def page(path, title, body, head_extra="", description=None, canonical_es=False):
    """Escribe una página. En inglés va a en/<path>; `canonical_es` apunta la canónica a la versión española."""
    out_path = ("en/" + path) if LANG == "en" else path
    static = up(path)                          # raíz del sitio
    root = static + ("en/" if LANG == "en" else "")   # raíz de la versión actual
    es_url, en_url = BASE + path, BASE + "en/" + path
    es_href, en_href = static + path, static + "en/" + path
    cur = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{root}{href}"{cur if href == path else ""}>{L(es, en)}</a></li>'
        for href, es, en in NAV
    )
    other = (f'<a class="idioma" href="{en_href}" hreflang="en" lang="en">EN</a>' if LANG == "es"
             else f'<a class="idioma" href="{es_href}" hreflang="es" lang="es">ES</a>')
    desc = description or L(LEMA, LEMA_EN)
    lic = CFG["license"]
    canonical = es_url if (LANG == "es" or canonical_es) else en_url
    doc = f"""<!DOCTYPE html>
<html lang="{LANG}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{'<meta name="robots" content="noindex, nofollow">' + chr(10) if NOINDEX else ''}<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="es" href="{es_url}">
<link rel="alternate" hreflang="en" href="{en_url}">
<link rel="alternate" hreflang="x-default" href="{es_url}">
<link rel="license" href="{lic['url']}">
<link rel="alternate" type="application/atom+xml" title="{L('Últimos artículos', 'Latest articles')}" href="{static}atom.xml">
<link rel="stylesheet" href="{static}static/estilo.css">
{head_extra}</head>
<body>
<a class="saltar" href="#contenido">{L('Saltar al contenido', 'Skip to content')}</a>
{DEMO_BANNER() if NOINDEX else ''}<header class="cabecera">
  <div class="marco cabecera-fila">
    <div>
      <p class="editor"><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></p>
      <p class="cabecera-titulo"><a href="{root}index.html">{E(CFG['title'])}</a></p>
      <p class="issn">e-ISSN {CFG['issn_online']} · {L('Acceso abierto', 'Open access')} · {E(C('frequency').split(' (')[0])}</p>
    </div>
    <div class="cabecera-acciones">
      {other}
      <button class="menu-boton" type="button" aria-expanded="false" aria-controls="menu"><span aria-hidden="true">☰</span> {L('Menú', 'Menu')}</button>
    </div>
  </div>
  <nav id="menu" aria-label="{L('Principal', 'Main')}"><ul class="marco">{nav}</ul></nav>
</header>
<main id="contenido" class="marco">
{body}
</main>
<footer class="pie">
  <div class="marco">
    <p><strong>{E(CFG['title'])}</strong> · e-ISSN {CFG['issn_online']} · {L('Editada por', 'Published by')} <a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a>, {E(C('country'))}.</p>
    <p>{L('Salvo indicación en contrario, los contenidos se publican bajo licencia', 'Unless otherwise stated, content is published under a')} <a rel="license" href="{lic['url']}">{E(lic['name'])}</a>{L('', ' licence')}. {E(C('apc'))}</p>
    <p><a href="{root}politicas.html">{L('Políticas editoriales', 'Editorial policies')}</a> · <a href="{static}oai/static.xml">OAI-PMH ({L('repositorio estático', 'static repository')})</a> · <a href="{static}atom.xml">Atom</a> · <a href="{static}sitemap.xml">{L('Mapa del sitio', 'Sitemap')}</a> · <a href="{root}contacto.html">{L('Contacto', 'Contact')}</a></p>
  </div>
</footer>
{MENU_JS}
</body>
</html>
"""
    write(out_path, doc)


def DEMO_BANNER():
    return ('<div class="aviso-demo" role="note"><div class="marco">'
            + L('<strong>Propuesta de renovación de la web de Actas de las JENUI.</strong> Versión de demostración no oficial, pendiente de validación por AENUI. La web oficial está en <a href="https://aenui.org/actas/">aenui.org/actas</a>.',
                '<strong>Proposal for a new website for Actas de las JENUI.</strong> Unofficial demonstration version, pending validation by AENUI. The official website is at <a href="https://aenui.org/actas/">aenui.org/actas</a>.')
            + '</div></div>\n')


def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


def article_line(ed, a, root, pdf_root=None):
    """`root` es la raíz de la versión (es o en); `pdf_root`, la raíz del sitio para los PDF relativos."""
    pdf_root = root if pdf_root is None else pdf_root
    authors = "; ".join(author_name(x) for x in a["authors"])
    title = E(a["title"])
    if a["has_landing"]:
        title = f'<a href="{root}fichas/{a["id"]}.html" lang="es">{title}</a>'
    pdf = (f' <a class="pdf" href="{pdf_href(pdf_root, a["pdf"])}" aria-label="PDF {L("de", "of")} «{E(a["title"])}»">PDF</a>'
           if a["pdf"] else "")
    au = f'<p class="autores">{E(authors)}</p>' if authors else ""
    star = (f' <a class="distintivo" href="{root}mejores.html#a{AWARDED[a["id"]]}">★ {best_label(ed)}</a>'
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
        pp = f", {a['pages'][0]}–{a['pages'][1]}" if a.get("pages") else ""
        doi = f" https://doi.org/{a['doi']}" if a.get("doi") else ""
        return f"{au} ({ed['year']}). {a['title']}. <i>{CFG['title']}</i>, <i>{ed['volume']}</i>{pp}.{doi or ' ' + url}"
    pp = f" (pp. {a['pages'][0]}–{a['pages'][1]})" if a.get("pages") else ""
    return f"{au} ({ed['year']}). {a['title']}. {L('En', 'In')} <i>{ed_long(ed)}</i>{pp}. {CFG['publisher_short']}. {url}"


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
            + (f"  doi       = {{{a['doi']}}},\n" if a.get("doi") else "")
            + f"  url       = {{{BASE}fichas/{a['id']}.html}}\n}}")


def ris(ed, a):
    lines = ["TY  - " + ("JOUR" if is_journal(ed) else "CONF")]
    lines += [f"AU  - {author_inverted(x)}" for x in a["authors"]]
    lines += [f"TI  - {a['title']}", f"PY  - {ed['year']}"]
    if is_journal(ed):
        lines += [f"JO  - {CFG['title']}", f"VL  - {ed['volume']}", f"SN  - {CFG['issn_online']}"]
    else:
        lines += [f"T2  - {ed_long(ed)}", f"CY  - {ed['place']}"]
    lines += [f"PB  - {CFG['publisher']}", f"UR  - {BASE}fichas/{a['id']}.html"]
    if a.get("doi"):
        lines.append(f"DO  - {a['doi']}")
    if a.get("pdf"):
        lines.append(f"L1  - {PDF_BASE}{a['pdf']}")
    if a.get("pages"):
        lines += [f"SP  - {a['pages'][0]}", f"EP  - {a['pages'][1]}"]
    lines.append("LA  - es")
    for k in a.get("keywords", []):
        lines.append(f"KW  - {k}")
    if a.get("abstract"):
        lines.append("AB  - " + " ".join(a['abstract'].split()))
    lines.append("ER  - ")
    return "\n".join(lines)


# ---------------------------------------------------------------- páginas de artículo
def article_page(ed, a):
    path = f"fichas/{a['id']}.html"
    static = up(path)
    root = static + ("en/" if LANG == "en" else "")
    url = BASE + path
    pdf_url = PDF_BASE + a["pdf"] if a["pdf"] else None
    lic = CFG["license"]
    if LANG == "es":
        write(f"cita/{a['id']}.bib", bibtex(ed, a) + "\n")
        write(f"cita/{a['id']}.ris", ris(ed, a) + "\n")
    m = []  # metaetiquetas Highwire Press (Google Scholar) y Dublin Core
    m.append(("citation_title", a["title"]))
    for x in a["authors"]:
        m.append(("citation_author", author_inverted(x)))
        if x.get("affiliation"):
            m.append(("citation_author_institution", x["affiliation"]))
        if x.get("orcid"):
            m.append(("citation_author_orcid", "https://orcid.org/" + x["orcid"]))
    pd = pub_date(ed)
    m.append(("citation_publication_date", pd.replace("-", "/") if pd else str(ed["year"])))
    if is_journal(ed):
        m += [("citation_journal_title", CFG["title"]), ("citation_journal_abbrev", CFG["abbrev_iso4"]),
              ("citation_issn", CFG["issn_online"]), ("citation_volume", str(ed["volume"]))]
    else:
        m.append(("citation_conference_title", ed_long(ed)))
    m += [("citation_publisher", CFG["publisher"]), ("citation_language", "es"),
          ("citation_abstract_html_url", url)]
    if pdf_url:
        m.append(("citation_pdf_url", pdf_url))
    if a.get("doi"):   # cuando AENUI asigne DOI (Crossref), basta con añadir "doi" al artículo en data/articulos.json
        m.append(("citation_doi", a["doi"]))
    if a.get("pages"):
        m += [("citation_firstpage", str(a["pages"][0])), ("citation_lastpage", str(a["pages"][1]))]
    if a.get("keywords"):
        m.append(("citation_keywords", "; ".join(a["keywords"])))
    m.append(("DC.title", a["title"]))
    for x in a["authors"]:
        m.append(("DC.creator", author_inverted(x)))
    m += [("DC.date", pd or str(ed["year"])), ("DC.type", "Text.Serial.Journal" if is_journal(ed) else "Text.Proceedings"),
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
        "author": [dict({"@type": "Person", "name": author_name(x), "familyName": x["family"], "givenName": x["given"]},
                        **({"affiliation": {"@type": "Organization", "name": x["affiliation"]}} if x.get("affiliation") else {}),
                        **({"sameAs": "https://orcid.org/" + x["orcid"]} if x.get("orcid") else {}))
                   for x in a["authors"]],
        "datePublished": pd or str(ed["year"]),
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
    # Los metadatos bibliográficos van solo en la ficha española, que es la canónica: así Google Scholar
    # no ve dos páginas para el mismo artículo.
    head = (meta + '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n"
            if LANG == "es" else "")

    def author_li(x):
        orcid = (f' <a class="orcid" href="https://orcid.org/{x["orcid"]}" title="ORCID {x["orcid"]}">'
                 f'<span aria-hidden="true">iD</span><span class="oculto">ORCID {x["orcid"]}</span></a>') if x.get("orcid") else ""
        aff = f' <span class="afiliacion">({E(x["affiliation"])})</span>' if x.get("affiliation") else ""
        return f"<li>{E(author_name(x))}{orcid}{aff}</li>"
    authors = "".join(author_li(x) for x in a["authors"])
    es_abs = (f'<h2>{L("Resumen", "Abstract (Spanish)")}</h2><p class="resumen" lang="es">{E(a["abstract"])}</p>'
              if a.get("abstract") else "")
    es_kw = ""
    if a.get("keywords"):
        es_kw = (f'<h2>{L("Palabras clave", "Keywords (Spanish)")}</h2><ul class="etiquetas" lang="es">'
                 + "".join(f"<li>{E(k)}</li>" for k in a["keywords"]) + "</ul>")
    en_abs = (f'<h2 lang="en">Abstract</h2><p class="resumen" lang="en">{E(a["abstract_en"])}</p>'
              if a.get("abstract_en") else "")
    en_kw = ""
    if a.get("keywords_en"):
        en_kw = ('<h2 lang="en">Keywords</h2><ul class="etiquetas" lang="en">'
                 + "".join(f"<li>{E(k)}</li>" for k in a["keywords_en"]) + "</ul>")
    if not es_abs and not en_abs:
        es_abs = (f'<h2>{L("Resumen", "Abstract")}</h2><p class="nota">'
                  + L("Resumen no disponible en los metadatos. Consulte el texto completo en PDF.",
                      "No abstract is available in the metadata. Please see the full text (PDF).") + "</p>")
    # En inglés, el abstract en inglés va primero; el artículo conserva su idioma.
    abstracts = (en_abs + en_kw + es_abs + es_kw) if LANG == "en" else (es_abs + es_kw + en_abs + en_kw)
    where = (f'<a href="{root}volumenes/{ed["year"]}.html">{CFG["title"]}, Vol. {ed["volume"]} ({ed["year"]})</a>'
             if is_journal(ed) else f'<a href="{root}volumenes/{ed["year"]}.html">{ed_long(ed)}</a> ({E(place_dates(ed))})')
    pages = (f", {L('págs.', 'pp.')} {a['pages'][0]}–{a['pages'][1]}" if a.get("pages") else "")
    pdf_btn = (f'<p><a class="boton" href="{pdf_href(static, a["pdf"])}">{L("Texto completo (PDF)", "Full text (PDF, Spanish)")}</a></p>'
               if a["pdf"] else "")
    award = (f'<p class="distintivo"><a href="{root}mejores.html#a{AWARDED[a["id"]]}">★ '
             f'{best_label(ed)}, JENUI {AWARDED[a["id"]]}</a></p>' if a["id"] in AWARDED else "")
    inst = ('<p class="instituciones">' + E("; ".join(a["institutions"])) + "</p>"
            if a.get("institutions") and not all(x.get("affiliation") for x in a["authors"]) else "")
    pd = pub_date(ed)
    pub = f'<p class="fecha-pub">{L("Fecha de publicación", "Publication date")}: <time datetime="{pd}">{date_text(pd)}</time></p>' if pd else ""
    body = f"""
<nav class="migas" aria-label="{L('Ruta', 'Breadcrumb')}"><a href="{root}archivo.html">{L('Archivo', 'Archive')}</a> › <a href="{root}volumenes/{ed['year']}.html">{E(ed_title(ed))}</a> › {E(section_name(a['section'], ed) or L('Artículo', 'Article'))}</nav>
<article class="ficha">
  <p class="seccion">{E(section_name(a['section'], ed))}</p>
  {award}
  <h1 lang="es">{E(a['title'])}</h1>
  <ul class="lista-autores">{authors}</ul>
  {inst}
  <p class="publicado">{L('Publicado en', 'Published in')} {where}{pages}</p>
  {pub}
  {pdf_btn}
  {abstracts}
  <h2>{L('Cómo citar', 'How to cite')}</h2>
  <p class="cita">{cite_apa(ed, a)}</p>
  <p class="descargas-cita">{L('Descargar la referencia', 'Download the reference')}: <a href="{static}cita/{a['id']}.bib" download>BibTeX (.bib)</a> · <a href="{static}cita/{a['id']}.ris" download>RIS (.ris)</a></p>
  <details><summary>BibTeX</summary><pre>{E(bibtex(ed, a))}</pre></details>
  <details><summary>RIS (Zotero, Mendeley, EndNote)</summary><pre>{E(ris(ed, a))}</pre></details>
  <h2>{L('Licencia', 'Licence')}</h2>
  <p>{L('Este artículo se publica en acceso abierto bajo licencia', 'This article is published in open access under a')} <a rel="license" href="{lic['url']}">{E(lic['name'])}</a>{L('', ' licence')}. {L('Los autores conservan los derechos de autor.', 'The authors retain copyright.')}</p>
</article>
"""
    if LANG == "en":
        desc = (a.get("abstract_en") or a.get("abstract") or a["title"])[:300]
    else:
        desc = (a.get("abstract") or f"{a['title']}. {', '.join(author_name(x) for x in a['authors'])}. {ed_long(ed)}, {ed['year']}.")[:300]
    page(path, f"{a['title']} | {CFG['short_title']}", body, head, desc, canonical_es=True)


# ---------------------------------------------------------------- volúmenes
def volume_page(ed):
    path = f"volumenes/{ed['year']}.html"
    static = up(path)
    root = static + ("en/" if LANG == "en" else "")
    sections = []
    cur = None
    for a in ed["articles"]:
        if cur is None or cur[0] != a["section"]:
            cur = (a["section"], [])
            sections.append(cur)
        cur[1].append(a)
    parts = []
    for name, arts in sections:
        h = f'<h2 id="{slug(name) or "articulos"}">{E(section_name(name, ed) or L("Artículos", "Articles"))}</h2>'
        parts.append(h + '<ol class="sumario">' + "".join(article_line(ed, a, root, static) for a in arts) + "</ol>")
    full = "".join(f'<li><a href="{pdf_href(static, v["pdf"])}">{E(vol_label(v["label"]))}</a></li>' for v in ed["full_volume"])
    full = f'<ul class="volumen-completo">{full}</ul>' if full else ""
    idx = [x["year"] for x in EDITIONS]
    i = idx.index(ed["year"])
    prev = f'<a href="{EDITIONS[i-1]["year"]}.html">← {E(ed_title(EDITIONS[i-1]))}</a>' if i > 0 else ""
    nxt = f'<a href="{EDITIONS[i+1]["year"]}.html">{E(ed_title(EDITIONS[i+1]))} →</a>' if i + 1 < len(EDITIONS) else ""
    kind = (f"{L('Volumen', 'Volume')} {ed['volume']} · e-ISSN {CFG['issn_online']}" if is_journal(ed)
            else L("Edición histórica, anterior a la publicación como revista con ISSN",
                   "Historical edition, before publication as a journal with ISSN"))
    ld = {"@context": "https://schema.org", "@type": "PublicationVolume" if is_journal(ed) else "Book",
          "name": ed_long(ed), "datePublished": str(ed["year"]), "url": BASE + path}
    if is_journal(ed):
        ld["volumeNumber"] = str(ed["volume"])
        ld["isPartOf"] = {"@type": "Periodical", "name": CFG["title"], "issn": CFG["issn_online"]}
    head = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n" if LANG == "es" else ""
    if LANG == "es":
        write(f"cita/JENUI_{ed['year']}.bib", "\n\n".join(bibtex(ed, a) for a in ed["articles"]) + "\n")
        write(f"cita/JENUI_{ed['year']}.ris", "\n".join(ris(ed, a) for a in ed["articles"]) + "\n")
    count = len(ed["articles"])
    noun = L("artículos" if is_journal(ed) else "trabajos", "articles" if is_journal(ed) else "papers")
    info = ed_info_html(ed)
    body = f"""
<nav class="migas" aria-label="{L('Ruta', 'Breadcrumb')}"><a href="{root}archivo.html">{L('Archivo', 'Archive')}</a> › {E(ed_title(ed))}</nav>
<p class="seccion">{kind}</p>
<h1>{E(ed_title(ed))}</h1>
<p class="subtitulo"><span lang="es">{E(ed_long(ed))}</span><br>{E(place_dates(ed))}{'<br>' + info if info else ''}</p>
<p class="nota">{count} {noun}. {L('Referencias de todo el volumen', 'References for the whole volume')}: <a href="{static}cita/JENUI_{ed['year']}.bib" download>BibTeX</a> · <a href="{static}cita/JENUI_{ed['year']}.ris" download>RIS</a></p>
{full}
{''.join(parts)}
<nav class="paginacion" aria-label="{L('Volúmenes', 'Volumes')}">{prev} {nxt}</nav>
"""
    page(path, f"{ed_title(ed)} | {CFG['short_title']}", body, head,
         L(f"{ed_long(ed)}, {ed['place_dates']}. Sumario y textos completos en acceso abierto.",
           f"{ed_long(ed)}, {place_dates(ed)}. Table of contents and open access full texts."))


# ---------------------------------------------------------------- páginas generales
def home():
    s = up("index.html")
    recent = LATEST["articles"][:8]
    lis = "".join(article_line(LATEST, a, "", s) for a in recent)
    ld = {"@context": "https://schema.org", "@type": "Periodical", "name": CFG["title"],
          "alternateName": CFG["short_title"], "issn": CFG["issn_online"], "url": BASE,
          "inLanguage": CFG["languages"], "isAccessibleForFree": True, "license": CFG["license"]["url"],
          "startDate": str(CFG["first_journal_year"]),
          "publisher": {"@type": "Organization", "name": CFG["publisher"], "url": CFG["publisher_url"]}}
    head = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>\n" if LANG == "es" else ""
    body = f"""
<section class="portada">
  <h1>{E(CFG['title'])}</h1>
  {f'<p class="subtitulo" lang="en">{E(CFG["title_en"])}</p>' if LANG == "en" else ""}
  <p class="lema">{E(L(LEMA, LEMA_EN))}</p>
  <dl class="ficha-revista">
    <div><dt>e-ISSN</dt><dd>{CFG['issn_online']}</dd></div>
    <div><dt>{L('Editor', 'Publisher')}</dt><dd>{E(CFG['publisher'])}</dd></div>
    <div><dt>{L('Periodicidad', 'Frequency')}</dt><dd>{E(C('frequency'))}</dd></div>
    <div><dt>{L('Acceso', 'Access')}</dt><dd>{L('Abierto e inmediato, sin tasas para autores ni lectores', 'Immediate open access, with no fees for authors or readers')}</dd></div>
    <div><dt>{L('Licencia', 'Licence')}</dt><dd><a rel="license" href="{CFG['license']['url']}">{E(CFG['license']['name'])}</a></dd></div>
    <div><dt>{L('Revisión', 'Review')}</dt><dd>{L('Por pares', 'Peer review')} ({L('ver', 'see')} <a href="politicas.html#revision">{L('proceso', 'process')}</a>)</dd></div>
  </dl>
</section>
<section>
  <h2>{L('Último volumen', 'Latest volume')}: <a href="volumenes/{LATEST['year']}.html">{E(ed_title(LATEST))}</a></h2>
  <p class="subtitulo"><span lang="es">{E(ed_long(LATEST))}</span> · {E(place_dates(LATEST))}</p>
  <ol class="sumario">{lis}</ol>
  <p><a class="boton" href="volumenes/{LATEST['year']}.html">{L('Ver el sumario completo', 'Full table of contents')} ({len(LATEST['articles'])} {L('artículos', 'articles')})</a></p>
</section>
<section>
  <h2>{L('En cifras', 'In figures')}</h2>
  <p>{L(f"{len(EDITIONS)} ediciones (1994–{EDITIONS[-1]['year']}), {num(len(ARTICLES))} artículos y {num(len(author_index()))} autores, todos con texto completo en acceso abierto.",
        f"{len(EDITIONS)} editions (1994–{EDITIONS[-1]['year']}), {len(ARTICLES):,} articles and {len(author_index()):,} authors, all with open access full text.")}</p>
</section>
"""
    page("index.html", CFG["title"] if LANG == "es" else f"{CFG['title']} ({CFG['title_en']})", body, head)


def acerca():
    s = up("acerca.html")
    idx = "".join(f'<li><a href="{x["url"]}">{E(x["name"])}</a></li>' for x in CFG["indexed_in"])
    if LANG == "en":
        body = f"""
<h1>About the journal</h1>
<h2 id="enfoque">Focus and scope</h2>
<p><i>{E(CFG['title'])}</i> (<i>{E(CFG['title_en'])}</i>) publishes research and experience on teaching and learning computer science at university. It welcomes articles on teaching methods, assessment, curriculum design and degree programmes, educational use of technology and artificial intelligence, equality and diversity in computing classrooms, internships and final-year projects, teaching resources and university–industry transfer.</p>
<p>The journal publishes the proceedings of JENUI, a conference founded as a forum for exchanging ideas on university teaching of computer science. Its aim is to foster contact, exchange and discussion of knowledge and experience among computer science lecturers and research groups; to debate the content of programmes and teaching methods; and to present innovative topics and approaches that improve the teaching of computer science at university.</p>
<p>It accepts articles in four categories: teaching experiences, educational resources, research in education, and reflections. The thematic areas of the 2026 call were:</p>
<ul>
  <li>Educational innovation and emerging technologies.</li>
  <li>Assessment and quality of learning and teaching.</li>
  <li>Competences, employability and inclusion.</li>
  <li>Ethics, sustainability and social commitment.</li>
  <li>Institutional strategies and academic management.</li>
  <li>Teaching computer science in other contexts.</li>
</ul>
<p>Its audience is university lecturers in computer science and related disciplines, researchers in engineering education and those responsible for academic management.</p>
<h2 id="tipos">Article types</h2>
<ul>
  <li><b>Articles</b>: full works on research or on evaluated teaching experience, presented orally at the conference.</li>
  <li><b>Short articles (posters)</b>: preliminary results or focused experiences, presented at the conference as posters.</li>
  <li><b>Teaching resources</b>: reusable materials and tools, with their evaluation.</li>
  <li><b>Relevant articles</b> (previously published in leading journals) and invited talks.</li>
</ul>
<h2 id="historia">History</h2>
<p>In 1994 Pedro Blesa, a lecturer at the Universidad Politécnica de Valencia, organised a meeting on teaching that grew into the Jornadas sobre la Enseñanza Universitaria de la Informática (JENUI). About thirty lecturers attended the first edition; today the conference brings together around a hundred people, mostly university lecturers in computer science, and is a reference point for computer science teaching in Spanish universities. Papers address teaching innovation, curricula and preparing students for the profession, together with new teaching resources.</p>
<p>As the conference grew, an organisation was needed to look after its continuity and quality. In 1999, at JENUI in La Almunia de Doña Godina, a committee was set up to draft the statutes, and at JENUI 2000 in Alcalá de Henares ten founding members signed the founding charter of the Asociación de Enseñantes Universitarios de la Informática (AENUI). Its first general assembly, at JENUI 2001, elected Pedro Blesa as its first coordinator. He was followed by Marián Díaz Fondón (until 2006), Gloria Martínez (until 2009), Juan José Escribano Otero (until 2013), Joe Miró (until 2018) and Faraón Llorens (until 2024). The current coordinator is David López.</p>
<p>AENUI looks after the continuity and development of JENUI and entrusts its organisation to a different university each year, so the conference has travelled all over Spain. Today it is one of the most important meetings for university computer science lecturers.</p>
<p>JENUI has been held since 1994. Since 2016 its proceedings have been published as a journal with e-ISSN {CFG['issn_online']}, one volume per year: volume 1 corresponds to the 22nd conference (Almería, 2016). The <a href="archivo.html">archive</a> also keeps the proceedings of the 1994–2015 editions.</p>
"""
    else:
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
  <li><b>Artículos</b>: trabajos completos de investigación o de experiencia docente evaluada, que se presentan oralmente en las Jornadas.</li>
  <li><b>Artículos breves (pósteres)</b>: resultados preliminares o experiencias acotadas, que se presentan en las Jornadas en formato póster.</li>
  <li><b>Recursos docentes</b>: materiales y herramientas reutilizables, con su evaluación.</li>
  <li><b>Artículos relevantes</b> y conferencias invitadas.</li>
</ul>
<h2 id="historia">Historia</h2>
<p>En 1994 Pedro Blesa, profesor de la Universidad Politécnica de Valencia, organizó una reunión sobre docencia que acabó convirtiéndose en las Jornadas sobre la Enseñanza Universitaria de la Informática (JENUI). A la primera edición asistió una treintena de profesores; hoy las Jornadas reúnen a un centenar de personas, en su mayoría profesorado universitario de informática, y son un referente para la docencia de la informática en las universidades españolas. En ellas se presentan trabajos sobre innovación docente, planes de estudios y preparación del alumnado para la profesión, junto con nuevos recursos docentes.</p>
<p>Al crecer las Jornadas se vio necesaria una entidad que velara por su celebración y su calidad. En 1999, en las JENUI de La Almunia de Doña Godina, se creó la comisión que redactó los estatutos, y en las JENUI de 2000, en Alcalá de Henares, diez socios fundadores firmaron el acta de creación de la Asociación de Enseñantes Universitarios de la Informática (AENUI). Su primera asamblea, en las JENUI de 2001, eligió como primer coordinador a Pedro Blesa. Le han sucedido Marián Díaz Fondón (hasta 2006), Gloria Martínez (hasta 2009), Juan José Escribano Otero (hasta 2013), Joe Miró (hasta 2018) y Faraón Llorens (hasta 2024). El coordinador actual es David López.</p>
<p>AENUI vela por el mantenimiento y el desarrollo de las JENUI y confía cada año su organización a una universidad distinta, de modo que las Jornadas han recorrido toda la geografía española. Hoy son una de las citas más relevantes para el profesorado universitario de informática.</p>
<p>Las Jornadas sobre la Enseñanza Universitaria de la Informática (JENUI) se celebran desde 1994. Desde 2016 sus actas se publican como revista con e-ISSN {CFG['issn_online']}, con un volumen por año: el volumen 1 corresponde a las XXII Jornadas (Almería, 2016). El <a href="archivo.html">archivo</a> conserva también las actas de las ediciones de 1994 a 2015.</p>
"""
    body += f"""<h2 id="datos">{L('Datos de la revista', 'Journal information')}</h2>
<dl class="ficha-revista">
  <div><dt>{L('Título', 'Title')}</dt><dd>{E(CFG['title'])}</dd></div>
  {f'<div><dt>English title</dt><dd>{E(CFG["title_en"])}</dd></div>' if LANG == "en" else ""}
  <div><dt>{L('Título abreviado', 'Abbreviated title')}</dt><dd>{E(CFG['abbrev_iso4'])}</dd></div>
  <div><dt>e-ISSN</dt><dd>{CFG['issn_online']}</dd></div>
  <div><dt>{L('Editor', 'Publisher')}</dt><dd><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></dd></div>
  <div><dt>{L('Dirección', 'Address')}</dt><dd>{txt(CFG['publisher_address'])}</dd></div>
  <div><dt>{L('País', 'Country')}</dt><dd>{E(C('country'))}</dd></div>
  <div><dt>{L('Periodicidad', 'Frequency')}</dt><dd>{E(C('frequency'))}</dd></div>
  <div><dt>{L('Primer volumen', 'First volume')}</dt><dd>{CFG['first_journal_year']}</dd></div>
  <div><dt>{L('Idiomas', 'Languages')}</dt><dd>{txt(C('languages_text'))}</dd></div>
  <div><dt>{L('Materias', 'Subjects')}</dt><dd>{E(', '.join(C('subjects')))}</dd></div>
  <div><dt>{L('Soporte', 'Format')}</dt><dd>{L('Electrónico, en línea (PDF)', 'Electronic, online (PDF)')}</dd></div>
</dl>
<h2 id="indexacion">{L('Indexación y difusión', 'Indexing and dissemination')}</h2>
<ul>{idx}</ul>
<p>{L('Los metadatos de todos los artículos están disponibles mediante', 'Metadata for all articles are available via')} <a href="{s}oai/static.xml">OAI-PMH</a> ({L('repositorio estático, que requiere una pasarela OAI para responder a peticiones del protocolo', 'static repository, which needs an OAI gateway to answer protocol requests')}), {L('en', 'in')} <a href="{s}atom.xml">Atom</a> {L('y en el', 'and in the')} <a href="{s}sitemap.xml">{L('mapa del sitio', 'sitemap')}</a>, {L('y cada ficha incluye metadatos Dublin Core, Highwire Press (Google Scholar) y schema.org.', 'and each article page includes Dublin Core, Highwire Press (Google Scholar) and schema.org metadata.')}</p>
<h2 id="creditos">{L('Créditos de la edición integral', 'Credits for the complete edition')}</h2>
<p>{L('El archivo de esta web parte de la <a href="https://aenui.org/actas/indice_e.html">edición integral de las actas de JENUI</a>, que reúne todas las ediciones desde 1994.', 'The archive on this website is based on the <a href="https://aenui.org/actas/indice_e.html">complete edition of the JENUI proceedings</a> (in Spanish), which brings together every edition since 1994.')}</p>
<ul>
<li>{L('Edición a cargo de', 'Edited by')} Agustín Cernuda del Río.</li>
<li>{L('Compilación de', 'Compiled by')} Joe Miró Julià {L('y', 'and')} Agustín Cernuda del Río.</li>
<li>{L('Digitalización, tratamiento de imágenes, programación y desarrollo', 'Digitisation, image processing, programming and development')}: Agustín Cernuda del Río.</li>
<li>{L('Agradecimientos', 'Acknowledgements')}: Elena Latorre Castillo, {L('de la', 'of the')} <span lang="es">Escuela Universitaria Politécnica de La Almunia</span>.</li>
</ul>
<p>{L('Hecho en Asturies (España) en el verano de 2021 y siguientes.', 'Made in Asturies (Spain) in the summer of 2021 and after.')}</p>
"""
    page("acerca.html", f"{L('Sobre la revista', 'About the journal')} | {CFG['short_title']}", body)


def comite():
    roles, positions = EN_CFG.get("roles", {}), EN_CFG.get("positions", {})
    groups = {}
    for m in CFG["editorial_board"]:
        groups.setdefault(m["role"], []).append(m)
    parts = []
    for role, ms in groups.items():
        lis = "".join(
            f"<li><b>{txt(m['name'])}</b>"
            + ((' · ' + E(L(m['position'], positions.get(m['position'], m['position'])))) if m.get('position') else '')
            + f", {txt(m['affiliation'])} ({txt(m['country'] if LANG == 'es' else {'España': 'Spain', 'México': 'Mexico', 'Perú': 'Peru'}.get(m['country'], m['country']))})"
            + (f' · <a href="https://orcid.org/{E(m["orcid"])}">ORCID</a>' if m.get("orcid") else "") + "</li>"
            for m in ms)
        parts.append(f"<h2>{E(L(role, roles.get(role, role)))}</h2><ul class=\"comite\">{lis}</ul>")
    pcm = CFG.get("program_committee")
    if pcm:
        lis = "".join(f"<li>{E(x['name'])}, {E(x['affiliation'])}</li>" for x in pcm["members"])
        parts.append(f"<h2>{L('Comité de programa (revisores)', 'Programme committee (reviewers)')}, {E(pcm['volume'])}</h2>"
                     f"<p class=\"nota\">{len(pcm['members'])} {L('personas', 'people')}. {L('Fuente', 'Source')}: "
                     f"{E(L(pcm['source'], EN_CFG.get('program_committee_source', pcm['source'])))}.</p>"
                     f"<ul class=\"comite\">{lis}</ul>")
    intro = L(f"El equipo editorial lo nombra la junta directiva de {E(CFG['publisher_short'])}. Para cada volumen, el comité de programa de las Jornadas actúa como cuerpo de revisores; su composición se publica en el volumen correspondiente.",
              f"The editorial team is appointed by the board of {E(CFG['publisher_short'])}. For each volume, the conference programme committee acts as the body of reviewers; its membership is published in the corresponding volume.")
    body = f"""
<h1>{L('Comité editorial', 'Editorial board')}</h1>
<p>{intro}</p>
{''.join(parts)}
"""
    page("comite.html", f"{L('Comité editorial', 'Editorial board')} | {CFG['short_title']}", body)


def paras(v):
    """Lista de párrafos de config.json: '- ' abre un punto de lista; [[texto|ruta]] es un enlace interno."""
    if isinstance(v, str):
        v = [v]
    out, items = [], []
    def link(t):
        return re.sub(r"\[\[(.+?)\|(.+?)\]\]", lambda m: f'<a href="{E(m.group(2))}" lang="es">{m.group(1)}</a>', t)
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
    guide = '<a href="https://aenui.org/wp-content/uploads/2025/11/2026_Guia_proceso_de_revision_JENUI_2026.pdf">'
    cope = '<a href="https://publicationethics.org/">Committee on Publication Ethics (COPE)</a>'
    credit = '<a href="https://credit.niso.org/">CRediT</a>'
    def P(t):
        return f'<mark class="pendiente">{L("PENDIENTE", "PENDING")}: {t}</mark>'
    contact = f'<a href="mailto:{CFG["contact_email"]}">{CFG["contact_email"]}</a>' if CFG.get("contact_email") else "secretaria@aenui.org"
    # (id, título ES, título EN, estado, html ES, html EN). Estado: "a" aplicada, "p" propuesta, "m" mixta
    S = [
        ("acceso", "Acceso abierto", "Open access", "a",
         "<p>La revista ofrece acceso abierto inmediato a todo su contenido, sin periodo de embargo ni registro, conforme a la definición de la Budapest Open Access Initiative: cualquier persona puede leer, descargar, copiar, distribuir, imprimir, buscar o enlazar los textos completos.</p>",
         "<p>The journal provides immediate open access to all its content, with no embargo and no registration, in line with the Budapest Open Access Initiative definition: anyone may read, download, copy, distribute, print, search or link to the full texts.</p>"),
        ("licencia", "Licencia y derechos de autor", "Licence and copyright", "m",
         f'<p>Los artículos se publican bajo licencia <a rel="license" href="{lic["url"]}">{E(lic["name"])}</a>, como figura en la página de créditos de cada volumen.</p>'
         f'<p>Los autores conservan los derechos de autor y conceden a la revista el derecho de primera publicación. {P("confirmar con AENUI quién conserva los derechos de autor y si los autores firman alguna cesión.")}</p>',
         f'<p>Articles are published under a <a rel="license" href="{lic["url"]}">{E(lic["name"])}</a> licence, as stated on the credits page of each volume.</p>'
         f'<p>Authors retain copyright and grant the journal the right of first publication. {P("confirm with AENUI who holds copyright and whether authors sign any transfer.")}</p>'),
        ("tasas", "Tasas", "Fees", "p",
         f'<p>{E(CFG["apc"])} {P("confirmar con AENUI si la publicación exige que al menos una persona autora se inscriba en las jornadas; en ese caso, la cuota de inscripción debe indicarse aquí.")}</p>',
         f'<p>{E(CFG["en"]["apc"])} {P("confirm with AENUI whether publication requires at least one author to register for the conference; if so, the registration fee must be stated here.")}</p>'),
        ("revision", "Revisión por pares", "Peer review", "m",
         paras(CFG["peer_review"]) + f'<p>El proceso y los criterios se detallan en la {guide}Guía del revisor de JENUI</a>.</p>',
         paras(CFG["en"]["peer_review"]) + f'<p>The process and criteria are described in detail in the {guide}JENUI reviewer guide</a> (in Spanish).</p>'),
        ("independencia", "Independencia editorial", "Editorial independence", "p",
         "<p>Las decisiones de aceptación se basan solo en la calidad científica y docente del trabajo y en su adecuación a la revista. La junta directiva de AENUI, las universidades organizadoras y las entidades que apoyan las jornadas no intervienen en esas decisiones.</p>",
         "<p>Acceptance decisions are based solely on the scientific and teaching quality of the work and its fit with the journal. The AENUI board, the organising universities and the bodies that support the conference do not take part in those decisions.</p>"),
        ("conflictos", "Conflictos de intereses", "Conflicts of interest", "p",
         "<p>Autores: deben declarar en el artículo cualquier relación económica, profesional o personal que pueda influir en el trabajo, incluidas las herramientas o productos propios que evalúen.</p>"
         "<p>Revisores: deben rechazar la revisión de un trabajo cuando tengan un conflicto de intereses (por ejemplo, misma institución, colaboración reciente o relación personal con los autores) y comunicarlo al comité.</p>"
         "<p>Editores: un miembro del comité que firme un trabajo no participa en su asignación de revisores ni en la decisión sobre él.</p>",
         "<p>Authors must declare in the article any financial, professional or personal relationship that could influence the work, including their own tools or products being evaluated.</p>"
         "<p>Reviewers must decline to review a paper when they have a conflict of interest (for example, same institution, recent collaboration or a personal relationship with the authors) and inform the committee.</p>"
         "<p>Editors: a committee member who authors a paper takes no part in assigning its reviewers or in the decision on it.</p>"),
        ("autoria", "Autoría y contribuciones", "Authorship and contributions", "p",
         f"<p>Solo deben firmar quienes hayan contribuido de forma sustancial al trabajo y aprueben la versión final. Se recomienda describir la contribución de cada persona con la taxonomía {credit} (conceptualización, metodología, análisis, redacción, etc.). Las demás contribuciones se recogen en los agradecimientos. Cualquier cambio de autoría tras el envío requiere el acuerdo escrito de todas las personas firmantes.</p>",
         f"<p>Only those who have made a substantial contribution to the work and approve the final version should be authors. Describing each person's contribution with the {credit} taxonomy (conceptualisation, methodology, analysis, writing, etc.) is recommended. Other contributions go in the acknowledgements. Any change of authorship after submission requires the written agreement of all authors.</p>"),
        ("etica", "Ética de la publicación", "Publication ethics", "p",
         f"<p>La revista sigue las directrices del {cope}. Los autores garantizan que el artículo es original, que no se ha publicado ni está en evaluación en otro medio y que se han obtenido los permisos necesarios para usar datos de estudiantes. Las correcciones y retractaciones se gestionan según los diagramas de COPE y se publican como fe de erratas enlazada al trabajo original.</p>",
         f"<p>The journal follows the guidelines of the {cope}. Authors guarantee that the article is original, has not been published and is not under review elsewhere, and that the necessary permissions to use student data have been obtained. Corrections and retractions are handled following the COPE flowcharts and are published as an erratum linked to the original paper.</p>"),
        ("plagio", "Detección de plagio", "Plagiarism detection", "p",
         "<p>Antes de la revisión, cada envío se comprueba con una herramienta de detección de similitud. El porcentaje de coincidencia no decide por sí solo: el comité examina el informe y distingue entre citas correctas, texto reutilizado de trabajos propios y copia sin atribución.</p>"
         "<ul><li>La reutilización de texto propio debe citarse y declararse; la publicación duplicada de un mismo trabajo no se admite.</li>"
         "<li>Si se detecta plagio antes de la publicación, el envío se rechaza y se informa a los autores.</li>"
         "<li>Si se detecta después, se actúa según los diagramas de COPE y, si procede, se publica una retractación.</li></ul>"
         f'<p>{P("confirmar con AENUI si ya se comprueba la similitud y con qué herramienta (por ejemplo, la que ofrezca la universidad organizadora o Crossref Similarity Check si se contratan DOI).")}</p>',
         "<p>Before review, every submission is checked with a similarity detection tool. The similarity percentage does not decide on its own: the committee examines the report and distinguishes between proper quotation, reuse of the authors' own text and copying without attribution.</p>"
         "<ul><li>Reuse of one's own text must be cited and declared; duplicate publication of the same work is not accepted.</li>"
         "<li>If plagiarism is found before publication, the submission is rejected and the authors are informed.</li>"
         "<li>If it is found afterwards, the COPE flowcharts are followed and, where appropriate, a retraction is published.</li></ul>"
         f'<p>{P("confirm with AENUI whether similarity is already checked and with which tool (for example, one provided by the organising university, or Crossref Similarity Check if DOIs are taken up).")}</p>'),
        ("ia", "Uso de inteligencia artificial", "Use of artificial intelligence", "p",
         "<p>Las herramientas de IA generativa no pueden figurar como autoras. Su uso en la redacción, el análisis de datos o la generación de materiales debe declararse en el artículo. Las personas revisoras no deben subir los manuscritos a servicios de IA que no garanticen su confidencialidad.</p>",
         "<p>Generative AI tools cannot be listed as authors. Their use in writing, data analysis or producing materials must be declared in the article. Reviewers must not upload manuscripts to AI services that do not guarantee confidentiality.</p>"),
        ("datos", "Datos de investigación y materiales", "Research data and materials", "p",
         "<p>Se anima a los autores a publicar en abierto los datos, instrumentos (cuestionarios, rúbricas), código y materiales docentes en que se basa el trabajo, en un repositorio que les asigne un identificador persistente (por ejemplo, Zenodo o el repositorio de su universidad), y a citarlos en el artículo. Los datos de estudiantes solo se comparten anonimizados y con las autorizaciones necesarias. Si los datos no pueden compartirse, el artículo debe indicarlo.</p>",
         "<p>Authors are encouraged to share openly the data, instruments (questionnaires, rubrics), code and teaching materials on which the work is based, in a repository that assigns a persistent identifier (for example, Zenodo or their university repository), and to cite them in the article. Student data are shared only anonymised and with the necessary permissions. If the data cannot be shared, the article should say so.</p>"),
        ("reclamaciones", "Reclamaciones y recursos", "Complaints and appeals", "p",
         f"<p>Los autores pueden recurrir una decisión editorial escribiendo a {contact} en un plazo de 30 días, con una explicación razonada. El recurso lo estudia una persona del comité que no haya intervenido en la decisión, que puede pedir una revisión adicional. Las quejas sobre el proceso, la conducta de autores, revisores o editores, o sobre un artículo publicado se tramitan por la misma vía y siguiendo los diagramas de COPE.</p>"
         f'<p>{P("confirmar con AENUI la dirección de contacto, el plazo y quién resuelve los recursos.")}</p>',
         f"<p>Authors may appeal an editorial decision by writing to {contact} within 30 days, with a reasoned explanation. The appeal is examined by a committee member who was not involved in the decision, who may request an additional review. Complaints about the process, about the conduct of authors, reviewers or editors, or about a published article follow the same route and the COPE flowcharts.</p>"
         f'<p>{P("confirm with AENUI the contact address, the deadline and who decides on appeals.")}</p>'),
        ("financiacion", "Financiación", "Funding", "p",
         f'<p>La revista la edita AENUI y no incluye publicidad. {P("confirmar con AENUI las fuentes de financiación de la revista (por ejemplo, cuotas de socios, inscripciones a las jornadas o apoyo de la universidad organizadora).")}</p>',
         f'<p>The journal is published by AENUI and carries no advertising. {P("confirm with AENUI the journal’s funding sources (for example, membership fees, conference registrations or support from the organising university).")}</p>'),
        ("preservacion", "Preservación digital", "Digital preservation", "m",
         paras(CFG["preservation"]), paras(CFG["en"]["preservation"])),
        ("autoarchivo", "Autoarchivo", "Self-archiving", "p",
         "<p>Se permite y anima a los autores a depositar la versión publicada en repositorios institucionales o temáticos y en su web personal, citando la publicación original con su enlace. La licencia de la revista ya lo permite.</p>",
         "<p>Authors are allowed and encouraged to deposit the published version in institutional or subject repositories and on their personal website, citing the original publication with its link. The journal’s licence already allows this.</p>"),
        ("privacidad", "Privacidad y protección de datos", "Privacy and data protection", "p",
         f"<p>El responsable del tratamiento es {E(CFG['publisher'])}. Los datos personales que se facilitan en el envío y la revisión (nombre, filiación, correo electrónico) se usan solo para gestionar la revisión y la publicación, conforme al Reglamento General de Protección de Datos (RGPD) y a la Ley Orgánica 3/2018.</p>"
         "<ul><li>Se publican, como parte del artículo, el nombre y la filiación de los autores y, si así figura en el PDF, su correo electrónico.</li>"
         "<li>Los datos de las personas revisoras no se publican junto a los artículos que han revisado.</li>"
         "<li>Los datos no se ceden a terceros salvo a los servicios necesarios para la edición y la indexación (por ejemplo, la plataforma de envíos).</li>"
         f"<li>Cualquier persona puede ejercer sus derechos de acceso, rectificación, supresión y oposición escribiendo a {contact}.</li></ul>"
         "<p>Esta web no usa cookies ni herramientas de seguimiento.</p>"
         f'<p>{P("confirmar con AENUI el texto legal, la plataforma de envíos que se usa y el plazo de conservación de los datos.")}</p>',
         f"<p>The data controller is {E(CFG['publisher'])}. Personal data provided during submission and review (name, affiliation, email) are used only to manage review and publication, in accordance with the General Data Protection Regulation (GDPR) and Spanish Organic Law 3/2018.</p>"
         "<ul><li>The authors’ names and affiliations, and their email if it appears in the PDF, are published as part of the article.</li>"
         "<li>Reviewers’ data are not published alongside the articles they reviewed.</li>"
         "<li>Data are not passed on to third parties except to services needed for publishing and indexing (for example, the submission platform).</li>"
         f"<li>Anyone may exercise their rights of access, rectification, erasure and objection by writing to {contact}.</li></ul>"
         "<p>This website uses no cookies or tracking tools.</p>"
         f'<p>{P("confirm with AENUI the legal text, the submission platform used and the data retention period.")}</p>'),
    ]
    tag = {"a": L("Aplicada por AENUI", "Applied by AENUI"),
           "m": L("Aplicada en parte; ver puntos pendientes", "Partly applied; see pending points"),
           "p": L("Propuesta, pendiente de aprobación por AENUI", "Proposal, pending approval by AENUI")}
    intro = L("<p>Cada política indica si AENUI ya la aplica o si es una propuesta de esta nueva web que el equipo editorial aún debe aprobar. Una política no se considera implantada solo por figurar aquí. Los puntos marcados como pendientes requieren una confirmación concreta.</p>",
              "<p>Each policy states whether AENUI already applies it or whether it is a proposal of this new website that the editorial team has yet to approve. A policy is not considered in force merely because it appears here. Points marked as pending need specific confirmation.</p>")
    nav = "".join(f'<li><a href="#{i}">{L(es, en)}</a></li>' for i, es, en, *_ in S)
    secs = "".join(f'<h2 id="{i}">{L(es, en)}</h2>\n<p class="estado estado-{st}">{tag[st]}</p>\n{L(hes, hen)}\n'
                   for i, es, en, st, hes, hen in S)
    body = f"""
<h1>{L('Políticas editoriales', 'Editorial policies')}</h1>
{intro}
<nav class="indice-local" aria-label="{L('En esta página', 'On this page')}"><ul>{nav}</ul></nav>
{secs}"""
    page("politicas.html", f"{L('Políticas editoriales', 'Editorial policies')} | {CFG['short_title']}", body)


def envios():
    A = "https://aenui.org/wp-content/uploads/"
    links = f"""<h2>{L('Guías para autores', 'Author guides (in Spanish)')}</h2>
<ul>
  <li><a href="{A}2025/11/2026_Que_se_espera_trabajo_JENUI.pdf">{L('¿Qué se espera de un trabajo de JENUI?', 'What is expected of a JENUI paper?')}</a></li>
  <li><a href="{A}2025/11/2026_Que_se_espera_articulo_especial_relevancia.pdf">{L('¿Qué se espera de un artículo de especial relevancia?', 'What is expected of a relevant article?')}</a></li>
  <li><a href="{A}2025/11/2026_Recomendaciones_genero_para_trabajos_JENUI.pdf">{L('Recomendaciones para la inclusión de la perspectiva de género en los trabajos de JENUI', 'Recommendations for including a gender perspective in JENUI papers')}</a></li>
  <li><a href="{A}2026/02/checklist_errores_frecuentes_formato_JENUI.pdf">{L('Errores de formato frecuentes: lista de comprobación para autores', 'Common formatting errors: checklist for authors')}</a></li>
</ul>
<h2>{L('Plantillas', 'Templates')}</h2>
<p>{L('Toda contribución debe seguir rigurosamente el formato de estas plantillas; las que no lo cumplan no se aceptan.', 'Every contribution must strictly follow the format of these templates; submissions that do not are not accepted.')}</p>
<ul>
  <li>{L('Artículos y artículos breves (ponencia y póster)', 'Articles and short articles (talk and poster)')}: <a href="{A}2025/11/2026_EstiloJenuiPonenciaPosterLatex.zip">LaTeX</a> · <a href="{A}2026/11/EstiloJenuiPonenciaPosterWord_2027.zip">Microsoft Word</a></li>
  <li>{L('Artículos de especial relevancia', 'Relevant articles')}: <a href="{A}2024/11/EstiloJenuiRelevanteLatex.zip">LaTeX</a> · <a href="{A}2024/11/EstiloJenuiRelevanteWord.zip">Microsoft Word</a></li>
</ul>"""
    if LANG == "en":
        body = f"""
<h1>Submissions and author guidelines</h1>
<p>Submissions are made through the annual call for papers of the JENUI conference, published every November on the website of the corresponding edition and on <a href="https://aenui.org/jenui/#informacion-para-autores-y-revisores">aenui.org</a>. Articles are accepted, to be presented at the conference as a talk or a poster, in four categories: teaching experiences, educational resources, research in education, and reflections. Relevant articles already published in leading conferences or journals are also accepted; the proceedings include a summary of them. Articles are written in Spanish.</p>
{links}
<h2>Manuscript requirements</h2>
<ul>
  <li>Original, unpublished article, not submitted elsewhere at the same time.</li>
  <li>Official template based on the IEEE conference template, which sets the length and format of each article type.</li>
  <li>Abstract and keywords in Spanish, and an abstract in English as well. <mark class="pendiente">PENDING: proposal to also require keywords in English (<i>Keywords</i>), which indexing databases use; to be approved by AENUI and added to the template.</mark></li>
  <li>Name, affiliation and email of each author. <mark class="pendiente">PENDING: proposal to also require each author’s ORCID in the article header, stating which author each identifier belongs to; to be approved by AENUI and added to the template.</mark></li>
  <li>For each author: full name, department, university or organisation, city, country and ORCID or email.</li>
  <li>References in IEEE style (the one in the template), with DOI or URL where available.</li>
  <li>The version submitted for review must be anonymised: it must not identify the authors.</li>
  <li>Declaration of AI use and of permissions for student data, where applicable.</li>
</ul>
<h2>Process</h2>
<ol>
  <li>Submission in the annual call.</li>
  <li>Peer review (see the <a href="politicas.html#revision">policy</a>).</li>
  <li>Notification with the review reports.</li>
  <li>Final version and grant of the right of first publication.</li>
  <li>Publication of the volume in July, when the conference is held.</li>
</ol>
<h2>Dates</h2>
<p>Each published article states its dates of receipt and acceptance. <mark class="pendiente">PENDING: add these dates to the article data.</mark></p>
<p>{E(C('apc'))}</p>
"""
    else:
        body = f"""
<h1>Envíos y normas para autores</h1>
<p>Los envíos se hacen en la convocatoria anual de las Jornadas JENUI, que se publica cada noviembre en la web de la edición correspondiente y en <a href="https://aenui.org/jenui/#informacion-para-autores-y-revisores">aenui.org</a>. Se aceptan artículos, que se presentan en las Jornadas como ponencia o como póster, en cuatro categorías: experiencias docentes, recursos educativos, investigación en educación y reflexiones. También se aceptan artículos de especial relevancia ya publicados en congresos o revistas de referencia, de los que las actas recogen un resumen.</p>
{links}
<h2>Requisitos del manuscrito</h2>
<ul>
  <li>Artículo original e inédito, no enviado a la vez a otro medio.</li>
  <li>Plantilla oficial basada en la de los congresos IEEE, que fija la extensión y el formato de cada tipo de artículo.</li>
  <li>Resumen y palabras clave en español, y resumen (<i>Abstract</i>) también en inglés. <mark class="pendiente">PENDIENTE: propuesta de exigir también palabras clave en inglés (<i>Keywords</i>), que usan las bases de indexación; debe aprobarla AENUI e incorporarse a la plantilla.</mark></li>
  <li>Nombre, filiación y correo de cada autor. <mark class="pendiente">PENDIENTE: propuesta de exigir también el ORCID de cada autor en la cabecera del artículo, indicando a qué autor corresponde cada identificador; debe aprobarla AENUI e incorporarse a la plantilla.</mark></li>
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
    page("envios.html", f"{L('Envíos', 'Submissions')} | {CFG['short_title']}", body)


def contacto():
    pe = CFG.get("contact_person_email")
    body = f"""
<h1>{L('Contacto', 'Contact')}</h1>
<dl class="ficha-revista">
  <div><dt>{L('Contacto editorial', 'Editorial contact')}</dt><dd>{txt(C('contact_name'))}{f' · <a href="mailto:{E(pe)}">{E(pe)}</a>' if pe else ''}</dd></div>
  <div><dt>{L('Correo de la revista (entidad editora)', 'Journal email (publisher)')}</dt><dd><a href="mailto:{E(CFG['contact_email'])}">{E(CFG['contact_email'])}</a></dd></div>
  <div><dt>{L('Editor', 'Publisher')}</dt><dd><a href="{CFG['publisher_url']}">{E(CFG['publisher'])}</a></dd></div>
  <div><dt>{L('Dirección', 'Address')}</dt><dd>{txt(CFG['publisher_address'])}</dd></div>
</dl>
"""
    page("contacto.html", f"{L('Contacto', 'Contact')} | {CFG['short_title']}", body)


def mejores():
    s = up("mejores.html")
    years = {}
    for x in AWARDS:
        years.setdefault(x["year"], []).append(x)
    parts = []
    for y in sorted(years, reverse=True):
        lis = []
        for x in years[y]:
            if x.get("id") in BY_ID:
                ed, a = BY_ID[x["id"]]
                lis.append(article_line(ed, a, "", s))
            else:
                lis.append(f'<li class="articulo"><p class="titulo">{E(x.get("title", ""))}</p></li>')
        parts.append(f'<h2 id="a{y}">JENUI {y}</h2><ol class="sumario">{"".join(lis)}</ol>')
    intro = L("<p>Desde 2003, durante cada edición de las Jornadas se eligen los dos mejores trabajos de entre los publicados en el volumen de ese año (en 2020, edición celebrada en formato virtual, fueron cuatro). La elección se hace tras su presentación en las Jornadas, entre los artículos candidatos que se indican en cada volumen.</p>"
              "<p>Desde 2016, cuando las actas pasaron a publicarse como revista con ISSN, el premio distingue artículos de la revista. Los premios anteriores corresponden a ponencias de los libros de actas de cada edición.</p>",
              "<p>Since 2003, at each edition of the conference the two best works are chosen from among those published in that year’s volume (four in 2020, when the conference was held online). The choice is made after they are presented at the conference, from the candidate articles indicated in each volume.</p>"
              "<p>Since 2016, when the proceedings began to be published as a journal with an ISSN, the award recognises journal articles. Earlier awards correspond to papers in the proceedings book of each edition.</p>")
    body = f"""
<h1>{L('Mejores artículos', 'Best articles')}</h1>
{intro}
{''.join(parts)}
"""
    page("mejores.html", f"{L('Mejores artículos', 'Best articles')} | {CFG['short_title']}", body)


def archivo():
    def li(ed):
        info = ed_info_html(ed)
        noun = L("artículos" if is_journal(ed) else "trabajos", "articles" if is_journal(ed) else "papers")
        return (f'<li><a href="volumenes/{ed["year"]}.html"><b>{E(ed_title(ed))}</b></a> · {E(place_dates(ed))}'
                f' <span class="nota">({len(ed["articles"])} {noun})</span>'
                + (f'<br><span class="nota">{info}</span>' if info else "") + "</li>")
    y0 = CFG['first_journal_year']
    body = f"""
<h1>{L('Archivo', 'Archive')}</h1>
<h2>{L(f'Revista (desde {y0}, e-ISSN {CFG["issn_online"]})', f'Journal (since {y0}, e-ISSN {CFG["issn_online"]})')}</h2>
<ul class="archivo">{''.join(li(e) for e in reversed(JOURNAL))}</ul>
<h2>{L(f'Ediciones históricas (1994–{y0 - 1})', f'Historical editions (1994–{y0 - 1})')}</h2>
<p class="nota">{L('Actas de las Jornadas anteriores a su publicación como revista con ISSN.', 'Conference proceedings published before the journal had an ISSN.')}</p>
<ul class="archivo">{''.join(li(e) for e in reversed(EDITIONS) if not is_journal(e))}</ul>
"""
    page("archivo.html", f"{L('Archivo', 'Archive')} | {CFG['short_title']}", body)


_AUTHOR_INDEX = None


def author_index():
    global _AUTHOR_INDEX
    if _AUTHOR_INDEX is None:
        idx = {}
        # Con ORCID, la persona es el ORCID: todas sus firmas van a una entrada, con su nombre más completo.
        by_orcid = {}
        for ed, a in ARTICLES:
            for x in a["authors"]:
                if x.get("orcid"):
                    raw = f"{x['family']}, {x['given'] or ''}"
                    by_orcid.setdefault(x["orcid"], set()).add(SAME_AUTHOR.get(raw, raw).rstrip(", "))
        name_orcids, orcid_affs = {}, {}
        for ed, a in ARTICLES:
            for x in a["authors"]:
                if x.get("orcid"):
                    raw = f"{x['family']}, {x['given'] or ''}"
                    name_orcids.setdefault(SAME_AUTHOR.get(raw, raw).rstrip(", "), set()).add(x["orcid"])
                    for i in ([x["affiliation"]] if x.get("affiliation") else a.get("institutions", [])):
                        orcid_affs.setdefault(x["orcid"], set()).add(i)
        orcid_name = {o: max(ns, key=lambda k: (len(k.split(",", 1)[-1].replace(" ", "")), len(k), sum(ord(c) > 127 for c in k)))
                      for o, ns in by_orcid.items()}
        for ed, a in ARTICLES:
            for x in a["authors"]:
                raw = f"{x['family']}, {x['given'] or ''}"
                k = SAME_AUTHOR.get(raw, raw).rstrip(", ")
                o = x.get("orcid")
                if not o and len(name_orcids.get(k, ())) == 1:
                    cand = next(iter(name_orcids[k]))
                    affs = [x["affiliation"]] if x.get("affiliation") else a.get("institutions", [])
                    # misma grafía sin ORCID: es esa persona salvo que la filiación lo contradiga
                    if not affs or set(affs) & orcid_affs.get(cand, set()):
                        o = cand
                if o:
                    k = orcid_name[o]
                e = idx.setdefault(k, {"works": [], "forms": set(), "orcid": None})
                if (ed, a) not in e["works"]:
                    e["works"].append((ed, a))
                if raw.rstrip(", ") != k:
                    e["forms"].add(author_inverted(x))
                e["orcid"] = e["orcid"] or x.get("orcid")
        _AUTHOR_INDEX = idx
    return _AUTHOR_INDEX


def autores():
    idx = author_index()
    keys = sorted(idx, key=lambda k: unicodedata.normalize("NFKD", k).encode("ascii", "ignore").decode().lower())
    letters, parts, cur = [], [], None
    for k in keys:
        Lt = (unicodedata.normalize("NFKD", k[:1]).encode("ascii", "ignore").decode() or "#").upper()
        if Lt != cur:
            if cur is not None:
                parts.append("</ul>")
            cur = Lt
            letters.append(Lt)
            parts.append(f'<h2 id="l-{Lt}">{Lt}</h2><ul class="indice-autores">')
        works = ", ".join(
            (f'<a href="fichas/{a["id"]}.html" title="{E(a["title"])}">{ed["year"]}</a>' if a["has_landing"] else str(ed["year"]))
            for ed, a in sorted(idx[k]["works"], key=lambda w: (w[0]["year"], w[1]["id"])))
        orc = idx[k]["orcid"]
        orc = (f' <a class="orcid" href="https://orcid.org/{orc}" title="ORCID {orc}"><span aria-hidden="true">iD</span>'
               f'<span class="oculto">ORCID {orc}</span></a>') if orc else ""
        forms = (f' <span class="variantes">({L("también", "also")}: {E("; ".join(sorted(idx[k]["forms"])))})</span>'
                 if idx[k]["forms"] else "")
        parts.append(f"<li>{E(k)}{orc}{forms} <span class=\"nota\">{works}</span></li>")
    parts.append("</ul>")
    nav = " ".join(f'<a href="#l-{x}">{x}</a>' for x in letters)
    body = f"""<h1>{L('Índice de autores', 'Author index')}</h1>
<p class="nota">{L(f'{num(len(keys))} nombres tal como figuran en las actas. Cada año enlaza a la ficha del artículo.', f'{len(keys):,} names as they appear in the proceedings. Each year links to the article page.')}</p>
<nav class="letras" aria-label="{L('Letras', 'Letters')}">{nav}</nav>
{''.join(parts)}"""
    page("autores.html", f"{L('Índice de autores', 'Author index')} | {CFG['short_title']}", body)


def buscar():
    s = up("buscar.html")
    if LANG == "es":
        recs = [{"i": a["id"], "y": ed["year"], "t": a["title"],
                 "a": "; ".join(author_name(x) for x in a["authors"]),
                 "k": ", ".join(a.get("keywords", []) + a.get("keywords_en", [])), "l": a["has_landing"],
                 "p": pdf_href("", a["pdf"]) if a["pdf"] else ""}
                for ed, a in ARTICLES]
        write("buscar.json", json.dumps(recs, ensure_ascii=False, separators=(",", ":")))
    T = {"label": L("Título, autor o palabra clave", "Title, author or keyword"),
         "ph": L("p. ej. evaluación continua, aprendizaje basado en proyectos…", "e.g. evaluación continua, project-based learning…"),
         "loading": L("Cargando índice…", "Loading index…"),
         "n": L(" artículos indexados.", " articles indexed."),
         "res": L(" resultados", " results"), "shown": L(" (se muestran 200)", " (showing 200)")}
    body = f"""<h1>{L('Buscar', 'Search')}</h1>
<form class="buscador" role="search" onsubmit="return false">
  <label for="q">{T['label']}</label>
  <input id="q" type="search" autocomplete="off" placeholder="{T['ph']}">
</form>
{L('', '<p class="nota">Most articles are in Spanish: searching in Spanish finds more results.</p>')}
<p id="estado" class="nota" aria-live="polite">{T['loading']}</p>
<ol id="resultados" class="sumario"></ol>
<script>
(function(){{
  var R='{s}';
  var norm=function(s){{return (s||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();}};
  var esc=function(s){{return String(s).replace(/[&<>"]/g,function(c){{return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c];}});}};
  var data=[], q=document.getElementById('q'), out=document.getElementById('resultados'), st=document.getElementById('estado');
  fetch(R+'buscar.json').then(function(r){{return r.json();}}).then(function(d){{
    data=d.map(function(r){{r.n=norm(r.t+' '+r.a+' '+r.k+' '+r.y);return r;}});
    st.textContent=data.length+'{T['n']}';
    var p=new URLSearchParams(location.search).get('q'); if(p){{q.value=p;run();}}
  }});
  function run(){{
    var terms=norm(q.value).split(/\\s+/).filter(Boolean);
    if(!terms.length){{out.innerHTML='';st.textContent=data.length+'{T['n']}';return;}}
    var hits=data.filter(function(r){{return terms.every(function(t){{return r.n.indexOf(t)>=0;}});}});
    hits.sort(function(a,b){{return b.y-a.y;}});
    st.textContent=hits.length+'{T['res']}'+(hits.length>200?'{T['shown']}':'')+'.';
    out.innerHTML=hits.slice(0,200).map(function(r){{
      var t=r.l?'<a href="fichas/'+r.i+'.html">'+esc(r.t)+'</a>':esc(r.t);
      var u=/^https?:/.test(r.p)?r.p:R+r.p;
      var pdf=r.p?' <a class="pdf" href="'+u+'">PDF</a>':'';
      return '<li class="articulo"><p class="titulo">'+t+pdf+'</p><p class="autores">'+esc(r.a)+' · '+r.y+'</p></li>';
    }}).join('');
  }}
  q.addEventListener('input',run);
}})();
</script>"""
    page("buscar.html", f"{L('Buscar', 'Search')} | {CFG['short_title']}", body)


# ---------------------------------------------------------------- ficheros para indexadores
def sitemap():
    urls = ["index.html", "acerca.html", "comite.html", "politicas.html", "envios.html", "archivo.html",
            "autores.html", "contacto.html", "mejores.html"]
    urls += [f"volumenes/{e['year']}.html" for e in EDITIONS]
    urls += [f"fichas/{a['id']}.html" for _, a in ARTICLES if a["has_landing"]]
    urls += ["en/" + u for u in ("index.html", "acerca.html", "comite.html", "politicas.html", "envios.html",
                                 "archivo.html", "autores.html", "contacto.html", "mejores.html")]
    body = "".join(f"<url><loc>{xesc(BASE + u)}</loc></url>\n" for u in urls)
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")
    # Antiguas páginas de aenui.org/actas/: redirección en el servidor (Apache) y, por si no se usa, páginas puente
    OLD = {"indice_e.html": "archivo.html", "indice_i.html": "buscar.html", "pax/about.html": "acerca.html"}
    write(".htaccess", "# Redirecciones permanentes desde la web anterior (Apache, mod_alias)\n"
          + "".join(f"Redirect 301 {urllib.parse.urlparse(BASE).path}{o} {BASE}{n}\n" for o, n in OLD.items()))
    for o, n in OLD.items():
        target = up(o) + n
        write(o, f'<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><title>{E(CFG["title"])}</title>'
                 f'<meta name="robots" content="noindex"><link rel="canonical" href="{BASE}{n}">'
                 f'<meta http-equiv="refresh" content="0; url={target}"></head>'
                 f'<body><p>Esta página se ha trasladado a <a href="{target}">{BASE}{n}</a>.</p></body></html>\n')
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
        recs.append(f"""<oai:record><oai:header><oai:identifier>oai:{host}:{a['id']}</oai:identifier><oai:datestamp>{TODAY}</oai:datestamp></oai:header><oai:metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="http://www.openarchives.org/OAI/2.0/oai_dc/ http://www.openarchives.org/OAI/2.0/oai_dc.xsd">{''.join(dc)}</oai_dc:dc></oai:metadata></oai:record>""")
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
    global LANG
    for LANG in ("es", "en"):
        home(); acerca(); comite(); politicas(); envios(); contacto(); archivo(); mejores(); autores(); buscar()
        for ed in EDITIONS:
            volume_page(ed)
        n = 0
        for ed, a in ARTICLES:
            if a["has_landing"]:
                article_page(ed, a)
                n += 1
    LANG = "es"
    sitemap(); atom(); oai_static(); doaj_xml()

    todo = []

    def walk(v, p):
        if isinstance(v, dict):
            for k, x in v.items():
                if k.startswith("_") or k == "en":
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
