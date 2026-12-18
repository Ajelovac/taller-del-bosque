"""Build the website in docs/ from the Spanish sources in contenido/.

Run from the project root:  python3 -I scripts/build.py

Source format, one block per tutorial:
  @@ slug
  T: Spanish title          F: French title      A: author
  N: difficulty 1-3         Q: who it fits       K: technique
  E: index.json entry numbers covered            P: forum post ids used
  R: <entry number> title   (how to list an entry that lives in another chapter)
  I: short introduction
  M: / S: / C:              materials, steps, tips ("- " lines, "## " subheads)
  PAT: / G:                 pattern images, finished-result images
  {file.jpg} inside any line places that photo (looked up in the P: posts).
"""
import hashlib
import html
import json
import struct
import re
import time
import urllib.request
from pathlib import Path

SRC = Path("contenido")
OUT = Path("docs")
TITLE = "El pequeño taller del bosque"
COVER = "duendecilla/tuto_l11.jpg"
RAW = Path("raw")
CHAPTERS = [
    ("adultos", "Ropa para adultos", "Mamás, papás y abuelos estrenan armario."),
    ("ninos", "Ropa para niños", "Para los peques de la casa."),
    ("bebes", "Ropa para bebés", "Prendas diminutas y muy sencillas."),
    ("disfraces", "Disfraces y Navidad", "Papá Noel, Mamá Noel y sus duendes."),
    ("accesorios", "Gorros y accesorios", "El detalle que lo cambia todo."),
    ("casa", "La casa", "Adornos y ropa de cama."),
    ("extras", "Extras", "Regalos que no estaban en el índice original del foro."),
]
FIELDS = {"T", "F", "A", "N", "Q", "K", "E", "P", "I"}
SECTIONS = {"M", "S", "C", "PAT", "G"}
IMG = re.compile(r"\{([^{}]+\.(?:jpg|jpeg|gif|png))\}", re.I)


def esc(s):
    return html.escape(s, quote=True)


def parse_source(path):
    tutos, cur, section = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.rstrip()
        if line.startswith("@@ "):
            cur = {"slug": line[3:].strip(), "cat": path.stem.split("_", 1)[1],
                   "R": {}, "M": [], "S": [], "C": [], "PAT": [], "G": []}
            tutos.append(cur)
            section = None
            continue
        if not line or cur is None:
            continue
        m = re.match(r"([A-Z]+):\s*(.*)", line)
        if m and m.group(1) in FIELDS:
            cur[m.group(1)] = m.group(2)
            section = None
        elif m and m.group(1) == "R":
            num, title = m.group(2).split(" ", 1)
            cur["R"][int(num)] = title
        elif m and m.group(1) in SECTIONS:
            section = m.group(1)
            if m.group(2):
                cur[section].append(m.group(2))
        elif section:
            cur[section].append(line)
        else:
            raise SystemExit(f"{path}: unexpected line: {line}")
    return tutos


class Images:
    def __init__(self):
        self.posts, self.page_of, self.problems, self.count = {}, {}, [], 0
        for f in sorted((RAW / "posts").glob("*.json")):
            for p in json.loads(f.read_text(encoding="utf-8")):
                self.posts.setdefault(p["id"], p)
                self.page_of.setdefault(p["id"], f.stem)

    def urls(self, tuto):
        found = {}
        for pid in map(int, tuto["P"].split()):
            if pid not in self.posts:
                self.problems.append(f"{tuto['slug']}: unknown post {pid}")
                continue
            for url in re.findall(r"\[IMG (\S+)\]", self.posts[pid]["text"]):
                found.setdefault(url.rsplit("/", 1)[-1], url)
        return found

    def get(self, tuto, name):
        url = self.urls(tuto).get(name)
        if not url:
            self.problems.append(f"{tuto['slug']}: image {name} not in its posts")
            return None
        path = OUT / "img" / tuto["slug"] / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
                    if not r.headers.get_content_type().startswith("image/"):
                        raise OSError("not an image")
                path.write_bytes(data)
                time.sleep(0.2)
            except (OSError, ValueError) as err:
                self.problems.append(f"{tuto['slug']}: {url} failed ({err})")
                return None
        self.count += 1
        return f"img/{tuto['slug']}/{name}"


def image_size(data):
    """Width and height of a JPEG, PNG or GIF, or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:4] == b"GIF8":
        return struct.unpack("<HH", data[6:10])
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data):
        if data[i] != 0xFF or data[i + 1] == 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


def digest(data):
    return hashlib.sha256(data).hexdigest()[:8]


def img_tag(src, alt):
    """<img> whose URL changes when the file does, with its size reserved."""
    data = (OUT / src).read_bytes()
    size = image_size(data)
    size = f' width="{size[0]}" height="{size[1]}"' if size else ""
    return f'<img src="{src}?v={digest(data)}" alt="{esc(alt)}"{size}>'


def figure(images, tuto, name, kind=""):
    src = images.get(tuto, name)
    if not src:
        return '<figure class="missing">Foto no disponible</figure>'
    return f'<figure class="{kind}">{img_tag(src, tuto["T"])}</figure>'


def block(images, tuto, lines, tag):
    """Render "- " lines as a list; photos go right under the line naming them."""
    out, open_list = [], False
    for line in lines:
        names = IMG.findall(line)
        text = IMG.sub("", line).strip()
        photos = "".join(figure(images, tuto, n) for n in names)
        photos = f'<div class="fotos">{photos}</div>' if photos else ""
        if text.startswith("- "):
            if not open_list:
                out.append(f"<{tag}>")
                open_list = True
            out.append(f"<li>{esc(text[2:])}{photos}</li>")
            continue
        if open_list:
            out.append(f"</{tag}>")
            open_list = False
        if text.startswith("## "):
            out.append(f"<h4>{esc(text[3:])}</h4>")
        elif text:
            out.append(f"<p>{esc(text)}</p>")
        out.append(photos)
    if open_list:
        out.append(f"</{tag}>")
    return "\n".join(out)


def source_url(images, tuto):
    topic, offset = images.page_of[int(tuto["P"].split()[0])].split("p")
    offset = f"p{offset}" if offset != "0" else ""
    return f"https://lespetitsmalins.forumactif.com/{topic}{offset}-x"


def render(images, tuto, chapter_no):
    stars = "●" * int(tuto["N"]) + "○" * (3 - int(tuto["N"]))
    out = [f'<article class="tuto c{chapter_no}" id="{tuto["slug"]}">',
           f'<header><h3>{esc(tuto["T"])}</h3>',
           f'<p class="orig" lang="fr">{esc(tuto["F"])}</p>',
           '<dl class="ficha">',
           f'<div><dt>Para</dt><dd>{esc(tuto["Q"])}</dd></div>',
           f'<div><dt>Técnica</dt><dd>{esc(tuto["K"])}</dd></div>',
           f'<div><dt>Dificultad</dt><dd class="nivel">{stars}</dd></div>',
           f'<div><dt>Autora</dt><dd>{esc(tuto["A"])}</dd></div>',
           "</dl></header>"]
    if tuto.get("I"):
        out.append(f'<p class="intro">{esc(tuto["I"])}</p>')
    if tuto["M"]:
        out.append(f'<section class="materiales"><h4>Materiales</h4>{block(images, tuto, tuto["M"], "ul")}</section>')
    if tuto["PAT"]:
        figs = "".join(figure(images, tuto, n, "patron") for n in IMG.findall(" ".join(tuto["PAT"])))
        note = " ".join(IMG.sub("", x).strip() for x in tuto["PAT"]).strip()
        out.append(f'<section class="patrones"><h4>Patrón</h4>{"<p>%s</p>" % esc(note) if note else ""}{figs}</section>')
    if tuto["S"]:
        out.append(f'<section class="pasos"><h4>Paso a paso</h4>{block(images, tuto, tuto["S"], "ol")}</section>')
    if tuto["G"]:
        figs = "".join(figure(images, tuto, n) for n in IMG.findall(" ".join(tuto["G"])))
        out.append(f'<section class="resultado"><h4>Así queda</h4><div class="fotos">{figs}</div></section>')
    if tuto["C"]:
        out.append(f'<aside><h4>Consejos y notas</h4>{block(images, tuto, tuto["C"], "ul")}</aside>')
    out.append(f'<p class="fuente">Original en francés: <a href="{source_url(images, tuto)}">foro Les Petits Malins</a></p></article>')
    return "\n".join(out)


def page(body, title=TITLE, root="", kind="web"):
    shell = (SRC / "plantilla.html").read_text(encoding="utf-8")
    script = "" if kind == "imprimir" else f'<script src="{root}app.js" defer></script>'
    for key, value in (("TITULO", esc(title)), ("RAIZ", root), ("CLASE", kind),
                       ("SCRIPT", script), ("CUERPO", body)):
        shell = shell.replace("{{%s}}" % key, value)
    return shell


def web(body):
    """Lazy-load photos on screen (the print page loads them all)."""
    return body.replace("<img ", '<img loading="lazy" decoding="async" ')


def bar(label, href):
    return f'<nav class="barra"><a href="{href}">‹ {esc(label)}</a></nav>'


def chapters(tutos, entries):
    """[(key, name, description, own tutorials, index rows)] for non-empty chapters."""
    out = []
    for key, name, desc in CHAPTERS:
        own = [t for t in tutos if t["cat"] == key]
        if not own:
            continue
        rows = [(t["T"], t, False) for t in own]
        for t in tutos:
            for n in map(int, t.get("E", "").split()):
                if t["cat"] != key and entries[n]["cat"] == key:
                    rows.append((t["R"].get(n, t["T"]), t, True))
        out.append((key, name, desc, own, rows))
    return out


def index_list(book, href, searchable):
    out = []
    for no, (key, name, _, _, rows) in enumerate(book, 1):
        items = []
        for title, t, elsewhere in rows:
            words = " ".join([title, t["T"], t["F"], t["Q"], t["K"]])
            data = f' data-busca="{esc(words)}"' if searchable else ""
            extra = " <em>(en otro capítulo)</em>" if elsewhere else ""
            items.append(f'<li{data}><a href="{href(t["slug"])}"><span>{esc(title)}{extra}</span></a></li>')
        items = "<ul>%s</ul>" % "".join(items)
        if searchable:
            out.append(f'<details class="toc c{no}" id="cap-{key}"><summary>{no}. {esc(name)}'
                       f' <small>{len(rows)}</small></summary>{items}</details>')
        else:
            out.append(f'<section class="toc c{no}"><h3><a href="#cap-{key}">{no}. {esc(name)}</a></h3>{items}</section>')
    return "\n".join(out)


def cover():
    return ('<header class="portada"><p class="sobre">Costura y punto en miniatura</p>'
            f"<h1>{TITLE}</h1><p>Tutoriales para vestir a tus Sylvanian</p>"
            f'<figure>{img_tag("img/" + COVER, "")}</figure>'
            '<p class="dedicatoria">Para ❣Laura❣</p></header>')


HOME_TOOLS = """<main class="inicio">
<p class="centrado"><a class="boton" href="intro.html">Antes de empezar</a></p>
<input type="search" id="buscar" placeholder="Buscar: vestido, papá, punto…" aria-label="Buscar en el libro" autocomplete="off">
<p id="nada" hidden>No encuentro nada con esas palabras.</p>
%s
<section class="toc enlaces" id="enlaces"><h3>Enlaces útiles</h3><ul>
<li><a href="https://drive.google.com/file/d/12DGu9Ie4xq328NUGsOiXO3bIUy6S93YM/view" target="_blank" rel="noopener noreferrer"><span>Daisuki Sylvanian Vol.4</span></a></li>
<li><a href="https://drive.google.com/file/d/1-eBSpd01eQi8aGZO0fmU8RzuBI9L3Z8Y/view" target="_blank" rel="noopener noreferrer"><span>Sewing for Sylvanian</span></a></li>
<li><a href="https://drive.google.com/drive/folders/1ou5auHAlDAfoL7CJKrSddI5rYb3qxZEv" target="_blank" rel="noopener noreferrer"><span>Sylvanian patterns</span></a></li>
<li><a href="https://drive.google.com/file/d/1ArfRou2fL-TZXjWWE8MnROjIo-8xIVSg/view" target="_blank" rel="noopener noreferrer"><span>Sylvanian patterns 2</span></a></li>
</ul></section>
<section class="offline" id="offline" hidden>
<h2>Para usarlo sin internet</h2>
<p>En el iPhone, abre esta página en Safari, pulsa <strong>Compartir</strong> y luego <strong>Añadir a pantalla de inicio</strong>. Abre el libro desde ese icono y pulsa el botón.</p>
<button type="button" class="boton" id="guardar">Guardar sin conexión</button>
<p id="estado" role="status"></p>
</section>
</main>"""


def write_site(images, tutos, entries):
    book = chapters(tutos, entries)
    rendered = {t["slug"]: render(images, t, no)
                for no, chapter in enumerate(book, 1) for t in chapter[3]}
    intro = (SRC / "intro.html").read_text(encoding="utf-8")
    credits = (SRC / "creditos.html").read_text(encoding="utf-8")
    pages = {}

    home = cover() + HOME_TOOLS % index_list(book, lambda s: f"t/{s}.html", True)
    pages["index.html"] = page(web(home))
    pages["intro.html"] = page(bar("Índice", "index.html") + f"<main>{intro}{credits}</main>",
                               f"Antes de empezar · {TITLE}")

    order = [(no, key, name, t) for no, (key, name, _, own, _) in enumerate(book, 1) for t in own]
    for i, (no, key, name, t) in enumerate(order):
        links = []
        for step, label, css in ((-1, "‹ Anterior", "antes"), (1, "Siguiente ›", "despues")):
            if 0 <= i + step < len(order):
                other = order[i + step][3]
                links.append(f'<a class="{css}" href="{other["slug"]}.html">'
                             f'<small>{label}</small>{esc(other["T"])}</a>')
        body = (bar(name, f"../index.html#cap-{key}") + f"<main>{rendered[t['slug']]}</main>"
                + f'<nav class="paso">{"".join(links)}</nav>')
        body = web(body).replace('src="img/', 'src="../img/')
        pages[f"t/{t['slug']}.html"] = page(body, f"{t['T']} · {TITLE}", "../")

    toc = f'<nav class="indice"><h2>Índice</h2>{index_list(book, lambda s: "#" + s, False)}</nav>'
    body = [cover(), intro, toc, "<main>"]
    for no, (key, name, desc, own, _) in enumerate(book, 1):
        body.append(f'<section class="capitulo c{no}" id="cap-{key}"><p>Capítulo {no}</p>'
                    f"<h2>{esc(name)}</h2><p>{esc(desc)}</p></section>")
        body += [rendered[t["slug"]] for t in own]
    body += ["</main>", credits]
    pages["imprimir.html"] = page("\n".join(body), kind="imprimir")

    (OUT / "t").mkdir(parents=True, exist_ok=True)
    for stale in (OUT / "t").glob("*.html"):
        if f"t/{stale.name}" not in pages:
            stale.unlink()
    for name, text in pages.items():
        (OUT / name).write_text(text, encoding="utf-8")
    write_offline([n for n in pages if n != "imprimir.html"])


def write_offline(pages):
    """Photo list for the save button, and a service worker versioned by content."""
    photos = sorted({src for name in pages
                     for src in re.findall(r'src="(?:\.\./)?(img/[^"]+)"',
                                           (OUT / name).read_text(encoding="utf-8"))})
    (OUT / "fotos.json").write_text(json.dumps(photos), encoding="utf-8")
    core = ["./", *pages, "estilo.css", "app.js", "fotos.json",
            "manifest.webmanifest", "icono-180.png", "icono-512.png"]
    version = hashlib.sha256()
    for name in core[1:]:
        version.update((OUT / name).read_bytes())
    worker = (SRC / "sw.js").read_text(encoding="utf-8")
    worker = worker.replace("{{VERSION}}", version.hexdigest()[:10])
    worker = worker.replace("{{CORE}}", json.dumps(core))
    (OUT / "sw.js").write_text(worker, encoding="utf-8")


def main():
    images = Images()
    tutos = [t for f in sorted(SRC.glob("[0-9]*.txt")) for t in parse_source(f)]
    entries = json.loads((RAW / "index.json").read_text(encoding="utf-8"))

    covered = {int(n) for t in tutos for n in t.get("E", "").split()}
    for i, e in enumerate(entries):
        if i not in covered:
            images.problems.append(f"index entry {i} not covered: {e['title_fr']}")

    write_site(images, tutos, entries)
    (RAW / "report.txt").write_text("\n".join(images.problems) + "\n", encoding="utf-8")
    print(f"tutorials: {len(tutos)}  photos placed: {images.count}  problems: {len(images.problems)}")
    print("\n".join(images.problems))


if __name__ == "__main__":
    main()
