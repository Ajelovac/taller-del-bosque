"""Download the tutorial index and the forum pages it links to (stdlib only).

Run from the project root:  python3 -I scripts/scrape.py
"""
import html
import json
import re
import time
import urllib.request
from pathlib import Path

BASE = "https://lespetitsmalins.forumactif.com"
INDEX = "/t1176-encyclopedie-des-tutos-de-couture-en-tout-genre"
RAW = Path("raw")
PAGES = RAW / "pages"
POSTS = RAW / "posts"
CATEGORIES = [
    ("adultos", "VÊTEMENTS POUR ADULTES"),
    ("ninos", "VÊTEMENTS POUR ENFANTS"),
    ("bebes", "VÊTEMENTS POUR BÉBÉS"),
    ("disfraces", "DÉGUISEMENTS"),
    ("accesorios", "ACCESSOIRES DE MODE"),
    ("casa", "LA MAISON"),
]


def page_key(url):
    """'/t793p360-slug' -> ('t793', 360)."""
    m = re.search(r"/(t\d+)(?:p(\d+))?-", url)
    return m.group(1), int(m.group(2) or 0)


def fetch(topic, offset):
    name = f"{topic}p{offset}"
    path = PAGES / f"{name}.html"
    if not path.exists():
        url = f"{BASE}/{topic}p{offset}-x" if offset else f"{BASE}/{topic}-x"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            path.write_bytes(r.read())
        time.sleep(1)
    return name, path.read_text(encoding="utf-8", errors="replace")


def to_text(body):
    """Post HTML -> plain text with [IMG url] and [LINK url] markers in place."""
    def img(m):
        src = m.group(1)
        if "smiles" in src or "empty.gif" in src or "2img.net/i/fa" in src:
            return ""
        return f"\n[IMG {src}]\n"

    body = re.sub(r"<(script|style)\b.*?</\1>", "", body, flags=re.S)
    body = re.sub(r'<img\b[^>]*?\ssrc="([^"]+)"[^>]*>', img, body)
    body = re.sub(r'<a\b[^>]*?\shref="(/t\d+[^"]*|%s/t\d+[^"]*)"[^>]*>' % BASE,
                  r"[LINK \1] ", body)
    body = re.sub(r"<br\s*/?>|</(div|p|li|tr|dd|dt)>", "\n", body)
    text = html.unescape(re.sub(r"<[^>]+>", "", body))
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n\s*(\n\s*)*", "\n\n", text).strip()


def parse_posts(page):
    posts = []
    for chunk in re.split(r'(?=<tr class="post post--\d+)', page)[1:]:
        pid = re.match(r'<tr class="post post--(\d+)', chunk).group(1)
        author = re.search(r'<span class="name">.*?<strong>(.*?)</strong>', chunk, re.S)
        date = re.search(r'icon_minitime\.gif"[^>]*/>(.*?)</span>', chunk, re.S)
        start = chunk.find('<div class="postbody">')
        if start < 0:
            continue
        end = chunk.find('<div class="clear"></div>', start)
        posts.append({
            "id": int(pid),
            "author": re.sub(r"<[^>]+>", "", author.group(1)) if author else "?",
            "date": html.unescape(date.group(1)) if date else "",
            "text": to_text(chunk[start:end if end > 0 else None]),
        })
    return posts


def parse_index(text):
    entries, cat = [], None
    for line in text.splitlines():
        line = line.strip()
        for key, title in CATEGORIES:
            if line.startswith(title):
                cat = key
        m = re.search(r"(?:\[LINK (\S+)\]|\[url=(\S+))\s*(.+)", line)
        if not (cat and m):
            continue
        url = (m.group(1) or m.group(2)).replace(BASE, "")
        label = m.group(3).replace("[url]", "").strip()
        am = re.search(r"\(\s*[Pp]ar\s+([^)]+)\)\s*$", label)
        author = am.group(1).strip() if am else "MamieMinette"
        if am:
            label = label[:am.start()].strip()
        entries.append({"cat": cat, "title_fr": label, "author": author,
                        "url": BASE + url, "page": "%sp%d" % page_key(url)})
    return entries


def main():
    PAGES.mkdir(parents=True, exist_ok=True)
    POSTS.mkdir(parents=True, exist_ok=True)
    topic, offset = page_key(INDEX)
    _, index_html = fetch(topic, offset)
    entries = parse_index(parse_posts(index_html)[0]["text"])
    (RAW / "index.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")

    wanted = sorted({page_key(e["url"]) for e in entries})
    wanted = sorted(set(wanted) | {(t, o + 15) for t, o in wanted}
                    | {("t986", 105)})  # earlier page with the shirt patterns
    for topic, offset in wanted:
        try:
            name, page = fetch(topic, offset)
        except OSError as err:
            print("FAIL", topic, offset, err)
            continue
        posts = parse_posts(page)
        (POSTS / f"{name}.json").write_text(
            json.dumps(posts, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, len(posts))
    print("entries:", len(entries))


if __name__ == "__main__":
    main()
