# Web de las Actas de JENUI

Generador estático de la web de la revista *Actas de las Jornadas sobre la Enseñanza Universitaria de la Informática* (e-ISSN 2531-0607, AENUI). Produce HTML plano, sin base de datos ni dependencias: se puede servir desde el mismo alojamiento que hoy tiene `aenui.org/actas/`.

## Uso

```sh
python3 build.py          # genera ./site a partir de config.json y data/articulos.json
```

Después, copiar el contenido de `site/` a la carpeta `actas/` del servidor, **junto a** las carpetas `pdf/` e `img/` que ya existen allí (los PDF no se duplican aquí). Las fichas mantienen las rutas actuales (`fichas/JENUI_AAAA_NNN.html`), así que los enlaces y citas existentes siguen funcionando.

## Copia de prueba en GitHub Pages

Cada envío al repositorio regenera la web con `.github/workflows/pages.yml` y la publica en GitHub Pages (`https://<usuario>.github.io/<repositorio>/`). Esa copia:

- usa la dirección de Pages en las URL canónicas, el sitemap y OAI-PMH (`JENUI_SITE_URL`);
- enlaza los PDF a `https://aenui.org/actas/pdf/…`, que no se copian aquí (`JENUI_PDF_BASE`);
- pide a los buscadores que no la indexen (`JENUI_NOINDEX=1`), para no duplicar la web oficial ni confundir a Google Scholar.

Sin esas variables, `python3 build.py` genera la web definitiva para `aenui.org/actas/`.

## Ficheros

| Ruta | Qué es |
|---|---|
| `config.json` | Datos de la revista: editor, licencia, comité, contacto, políticas. Lo que pone **PENDIENTE** debe confirmarlo AENUI. `build.py` lista lo que falta. |
| `data/articulos.json` | 32 ediciones (1994–2026) y 1.958 trabajos: título, autores, sección, PDF; resumen y palabras clave en 253 de ellos. |
| `tools/importar_aenui.py` | Regenera `data/articulos.json` desde `indice_e.html` de la web actual (y, opcionalmente, un corpus con resúmenes). |
| `static/estilo.css` | Hoja de estilo (claro/oscuro, impresión). |
| `build.py` | El generador. |

## Qué genera

- Páginas de revista: inicio, sobre la revista (enfoque y alcance, historia, datos), comité editorial, políticas, envíos, contacto, archivo, índice de autores y buscador.
- Un sumario por volumen (`volumenes/AAAA.html`) y una ficha por trabajo (`fichas/ID.html`) con resumen, palabras clave, cita APA, BibTeX y RIS.
- En cada ficha: metaetiquetas **Highwire Press** (`citation_*`, las que lee Google Scholar), **Dublin Core** (`DC.*`) y **schema.org JSON-LD** (`ScholarlyArticle` dentro de `PublicationVolume` y `Periodical` con ISSN).
- `oai/static.xml`: repositorio estático **OAI-PMH** (oai_dc con vocabulario info:eu-repo), cosechable por BASE, Recolecta, OpenAIRE o Dialnet a través de una pasarela.
- `doaj/JENUI_AAAA.xml`: carga de artículos en el formato XML de **DOAJ**, un fichero por volumen desde 2016.
- `sitemap.xml`, `robots.txt` y `atom.xml`.

## Lista de comprobación para indexación

Lo que la web ya cubre y lo que falta decidir o aportar. Los criterios exactos cambian: revisar las guías vigentes de cada índice antes de solicitar.

**Ya cubierto por la web**
- ISSN visible en cabecera, pie y cada ficha; editor, país, periodicidad y año de inicio.
- Página de enfoque y alcance, normas para autores, proceso de revisión, política de acceso abierto, licencia, derechos de autor, ausencia de tasas, ética (COPE), plagio, uso de IA, autoarchivo y privacidad.
- Acceso abierto inmediato sin registro, licencia declarada en cada artículo y en formato legible por máquina (`rel="license"`, `DC.rights`, JSON-LD).
- Metadatos por artículo, archivo completo navegable, índice de autores, OAI-PMH y exportación DOAJ.

**Pendiente (lo tiene que aportar AENUI)**
1. **Licencia**: confirmar cuál se aplica. DOAJ exige una licencia CC o equivalente, declarada en la web y en cada PDF. CC BY 4.0 es la más valorada.
2. **Comité editorial** completo con nombre, institución y país de cada miembro (DOAJ, Latindex y ERIH PLUS lo exigen). Latindex valora que haya miembros externos a la entidad editora.
3. **Proceso real de revisión por pares** (tipo, número de revisores, plazos), datos de **contacto** y **dirección** del editor.
4. **Preservación digital** (PKP PN, LOCKSS, CLOCKSS o repositorio institucional). DOAJ la valora con su sello.
5. **Fechas de recepción y aceptación** por artículo (criterio de Latindex), y **resumen y palabras clave en inglés** (Latindex y ERIH PLUS). Hoy solo 253 de 1.958 trabajos tienen resumen en los datos.
6. **Filiación de los autores** en los metadatos (Latindex y ERIH PLUS miden la endogamia: menos de 2/3 de autores de la entidad editora).
7. **DOI**: darse de alta en Crossref y rellenar `doi_prefix` en `config.json`; las fichas y la exportación DOAJ ya lo recogen.
8. **ORCID** de autores y del comité, si se recogen en los envíos.

**Orden recomendado de solicitudes**: Latindex (catálogo 2.0) y DOAJ primero; ERIH PLUS (la revista encaja por Educación); MIAR calcula su ICDS a partir de la presencia en los demás índices, así que sube sola tras ellos. Dialnet ya la recoge.

## Origen de los datos

`aenui.org` no respondía desde el entorno donde se generó esto, así que los datos salen de una copia pública del índice integral (`indice_e.html`) incluida en el repositorio `joaquinballesteros/buscador-jenuino` de GitHub, y los resúmenes de su corpus. Para regenerarlos desde la web oficial:

```sh
curl -o indice_e.html https://aenui.org/actas/indice_e.html
python3 tools/importar_aenui.py indice_e.html > data/articulos.json
```
