#!/usr/bin/env python3
"""Build the Creative Works section from creative/chapters.json.

The site has no build step for its academic pages; this script only writes
files under creative/ and assets/creative/. Two jobs:

  1. Import artwork (once per chapter, needs Pillow):
       python3 scripts/build_creative.py --import <slug> <dir-with-master-pages>
     Reads each page's "source" file from <dir>, writes web copies
     assets/creative/<slug>/pNN-1080.webp and pNN-2160.webp (never upscaled),
     the cover card, and the Open Graph preview image.

  2. Render HTML (every time chapters.json changes, standard library only):
       python3 scripts/build_creative.py
     Writes creative/index.html, creative/comics/index.html and
     creative/comics/<slug>/index.html for every chapter whose status is
     "published". Draft chapters are skipped and never linked.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "creative" / "chapters.json"
ASSETS = ROOT / "assets" / "creative"
SITE = "https://eliashossain001.github.io"
FONT = ROOT / "scripts" / "fonts" / "CormorantGaramond[wght].ttf"
FONT_IT = ROOT / "scripts" / "fonts" / "CormorantGaramond-Italic[wght].ttf"
ASSET_VERSION = "10"  # bump to bust caches of creative.css / reader.js
WIDTHS = (1080, 2160)

e = html.escape


# ----------------------------------------------------------------- data ----
def load() -> dict:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    seen = set()
    for ch in data["chapters"]:
        for key in ("number", "title", "slug", "status", "synopsis", "pages"):
            if key not in ch:
                sys.exit(f"chapters.json: chapter {ch.get('slug', '?')} is missing '{key}'")
        if ch["slug"] in seen:
            sys.exit(f"chapters.json: duplicate slug {ch['slug']}")
        seen.add(ch["slug"])
    data["chapters"].sort(key=lambda c: c["number"])
    return data


def published(data: dict) -> list[dict]:
    return [c for c in data["chapters"] if c["status"] == "published"]


def num(ch: dict) -> str:
    return f"{ch['number']:02d}"


def nice_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return d.strftime("%B %Y")


def webp_size(path: Path) -> tuple[int, int]:
    """Width/height of a WebP file without Pillow (VP8, VP8L and VP8X)."""
    b = path.read_bytes()[:40]
    kind = b[12:16]
    if kind == b"VP8 ":
        w, h = struct.unpack("<HH", b[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if kind == b"VP8L":
        v = int.from_bytes(b[21:25], "little")
        return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1
    raise ValueError(f"unrecognised WebP: {path}")


def jpeg_size(path: Path) -> tuple[int, int]:
    """(width, height) of a baseline/progressive JPEG, standard library only."""
    b = path.read_bytes()
    i = 2
    while i < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", b[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    raise ValueError(f"no SOF marker in {path}")


def share_image(ch: dict) -> dict:
    """The chapter's social preview: its own poster when it has one, else the generated 1200x630 card."""
    base = f"{SITE}/assets/creative/{ch['slug']}"
    if ch.get("share"):
        f = ASSETS / ch["slug"] / "og-poster.jpg"
        w, h = jpeg_size(f)
        return {"url": f"{base}/og-poster.jpg", "w": w, "h": h, "alt": ch["share"].get("alt", "")}
    return {"url": f"{base}/og.jpg", "w": 1200, "h": 630, "alt": ch.get("cover", {}).get("alt", "")}


def page_files(ch: dict) -> list[dict]:
    out = []
    for i, p in enumerate(ch["pages"], 1):
        stem = f"p{i:02d}"
        big = ASSETS / ch["slug"] / f"{stem}-{WIDTHS[1]}.webp"
        if not big.exists():
            sys.exit(f"missing {big.relative_to(ROOT)}: run --import {ch['slug']} <dir> first")
        w, h = webp_size(big)
        sw = webp_size(ASSETS / ch["slug"] / f"{stem}-{WIDTHS[0]}.webp")[0]
        base = f"/assets/creative/{ch['slug']}/{stem}"
        srcset = (f"{base}-{WIDTHS[0]}.webp {sw}w, {base}-{WIDTHS[1]}.webp {w}w" if sw < w
                  else f"{base}-{WIDTHS[0]}.webp {sw}w")   # small master: one real size only
        out.append({"n": i, "alt": p.get("alt", ""), "w": w, "h": h, "srcset": srcset,
                    "small": f"{base}-{WIDTHS[0]}.webp", "large": f"{base}-{WIDTHS[1]}.webp",
                    "thumb": f"{base}-thumb.webp"})
    return out


# --------------------------------------------------------------- images ----
def import_art(data: dict, slug: str, src: Path) -> None:
    from PIL import Image, ImageOps

    ch = next((c for c in data["chapters"] if c["slug"] == slug), None)
    if ch is None:
        sys.exit(f"no chapter with slug {slug} in chapters.json")
    out = ASSETS / slug
    out.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(ch["pages"], 1):
        im = Image.open(src / p["source"])
        im = ImageOps.exif_transpose(im).convert("RGB")
        for w in WIDTHS:
            # never upscale: a smaller master is stored at its own size
            tw = min(w, im.width)
            r = im if tw == im.width else im.resize((tw, round(im.height * tw / im.width)), Image.LANCZOS)
            q = 90 if w == WIDTHS[1] else 88
            r.save(out / f"p{i:02d}-{w}.webp", "WEBP", quality=q, method=6)
        im.resize((240, round(im.height * 240 / im.width)), Image.LANCZOS).save(
            out / f"p{i:02d}-thumb.webp", "WEBP", quality=80, method=6)
        print(f"  page {i}: {p['source']} {im.width}x{im.height}")

    cov = ch.get("cover", {})
    if cov.get("file"):
        full = Image.open(src / cov["file"]).convert("RGB")
    else:
        full = Image.open(src / ch["pages"][cov.get("from_page", 1) - 1]["source"]).convert("RGB")
    # card: the whole cover page, untouched (the landing grid shows it in a 3:4 frame)
    for w in (600, 1200):
        tw = min(w, full.width)
        full.resize((tw, round(full.height * tw / full.width)), Image.LANCZOS).save(
            out / f"card-{w}.webp", "WEBP", quality=88, method=6)
    # wide crop used for the share image
    art = full.crop(tuple(cov["box"])) if cov.get("box") else full
    for w in (800, 1600):
        tw = min(w, art.width)
        art.resize((tw, round(art.height * tw / art.width)), Image.LANCZOS).save(
            out / f"cover-{w}.webp", "WEBP", quality=88, method=6)
    print(f"  card, cover written to {out.relative_to(ROOT)}")
    if ch.get("share"):
        poster = ImageOps.exif_transpose(Image.open(src / ch["share"]["file"])).convert("RGB")
        poster.save(out / "facebook-teaser.webp", "WEBP", quality=92, method=6)   # full size, for download/sharing
        tw = min(1200, poster.width)
        poster.resize((tw, round(poster.height * tw / poster.width)), Image.LANCZOS).save(
            out / "og-poster.jpg", "JPEG", quality=90, optimize=True, progressive=True)
        print(f"  share poster written ({poster.width}x{poster.height})")


def share_images(data: dict) -> None:
    """Share cards carry the chapter number, so rebuild them on every build."""
    try:
        from PIL import Image
    except ImportError:
        print("  (Pillow not installed: share images not refreshed)")
        return
    for ch in published(data):
        src = ASSETS / ch["slug"] / "cover-1600.webp"
        if src.exists():
            og_card(Image.open(src).convert("RGB"), ASSETS / ch["slug"] / "og.jpg",
                    kicker=data["series"]["title"].upper(), line=f"Chapter {num(ch)}",
                    title=ch["title"], byline=data["series"]["creator"])
    series_og(data)
    print("  share images refreshed")


def og_card(art, dest: Path, kicker: str, line: str, title: str, byline: str) -> None:
    """1200x630 share card: artwork right, set type left on black."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 630
    card = Image.new("RGB", (W, H), (10, 10, 10))
    aw = 640
    a = art.copy()
    scale = max(aw / a.width, H / a.height)
    a = a.resize((round(a.width * scale), round(a.height * scale)), Image.LANCZOS)
    ox = (a.width - aw) // 4  # bias left so a subject left of centre clears the fade
    a = a.crop((ox, (a.height - H) // 2, ox + aw, (a.height - H) // 2 + H))
    card.paste(a, (W - aw, 0))
    # soft edge where type meets artwork
    fade = Image.new("L", (160, H))
    for x in range(160):
        fade.paste(int(255 * (1 - x / 159)), (x, 0, x + 1, H))
    card.paste(Image.new("RGB", (160, H), (10, 10, 10)), (W - aw, 0), fade)

    def font(path, size, weight):
        f = ImageFont.truetype(str(path), size)
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
        return f

    d = ImageDraw.Draw(card)
    x, ink, dim = 64, (238, 234, 226), (150, 146, 140)
    d.text((x, 78), kicker, font=font(FONT, 20, 600), fill=dim, spacing=4)
    d.text((x, 150), line, font=font(FONT_IT, 34, 400), fill=dim)
    tf = font(FONT, 64, 500)
    words, lines, cur = title.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=tf) > 560 and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    lines.append(cur)
    y = 210
    for ln in lines:
        d.text((x, y), ln, font=tf, fill=ink)
        y += 74
    d.line((x, y + 26, x + 56, y + 26), fill=dim, width=1)
    d.text((x, y + 44), byline, font=font(FONT, 28, 500), fill=ink)
    card.save(dest, "JPEG", quality=88, optimize=True, progressive=True)


def series_og(data: dict) -> None:
    pubs = published(data)
    if not pubs:
        return
    from PIL import Image

    lead = pubs[0]   # the series' first chapter fronts the series card
    art = Image.open(ASSETS / lead["slug"] / "cover-1600.webp").convert("RGB")
    s = data["series"]
    og_card(art, ASSETS / "og-series.jpg", kicker="CREATIVE WORKS", line=s["tagline"],
            title=s["title"], byline=s["creator"])


# ----------------------------------------------------------------- html ----
def head(title: str, desc: str, url: str, image: str, og_type: str, extra: str = "",
         iw: int = 1200, ih: int = 630, ialt: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}" />
<meta name="author" content="Elias Hossain" />
<link rel="canonical" href="{e(url)}" />
<meta name="theme-color" content="#0b0b0b" />
<meta property="og:type" content="{og_type}" />
<meta property="og:site_name" content="Elias Hossain · Creative Works" />
<meta property="og:title" content="{e(title)}" />
<meta property="og:description" content="{e(desc)}" />
<meta property="og:url" content="{e(url)}" />
<meta property="og:image" content="{e(image)}" />
<meta property="og:image:width" content="{iw}" />
<meta property="og:image:height" content="{ih}" />
{f'<meta property="og:image:alt" content="{e(ialt)}" />' if ialt else ''}
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{e(title)}" />
<meta name="twitter:description" content="{e(desc)}" />
<meta name="twitter:image" content="{e(image)}" />
{f'<meta name="twitter:image:alt" content="{e(ialt)}" />' if ialt else ''}
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;1,400;1,500&family=Inter:wght@400;500&display=swap" rel="stylesheet" />
<link rel="stylesheet" href="/assets/creative/creative.css?v={ASSET_VERSION}" />
{extra}</head>
"""


def site_bar(current_series: bool) -> str:
    mark = ('<span class="cw-mark">Creative Works</span>' if current_series
            else '<a class="cw-mark" href="/creative/">Creative Works</a>')
    return f"""<header class="cw-bar">
  {mark}
  <a class="cw-home" href="/"><span class="cw-home-n">Elias Hossain <span aria-hidden="true">&middot;</span> </span>Academic site</a>
</header>
"""


def footer(data: dict) -> str:
    return f"""<footer class="cw-foot">
  <p>{e(data['series']['copyright'])}</p>
  <p><a href="/">Return to Elias Hossain&rsquo;s academic website</a></p>
</footer>
"""


def themes(ch: dict) -> str:
    if not ch.get("themes"):
        return ""
    items = "".join(f"<li>{e(t)}</li>" for t in ch["themes"])
    return f'<ul class="cw-themes" aria-label="Themes">{items}</ul>'


def card_img(ch: dict) -> dict:
    base = f"/assets/creative/{ch['slug']}"
    big = ASSETS / ch["slug"] / "card-1200.webp"
    if not big.exists():
        sys.exit(f"missing {big.relative_to(ROOT)}: run --import {ch['slug']} <dir> first")
    w, h = webp_size(big)
    sw = webp_size(ASSETS / ch["slug"] / "card-600.webp")[0]
    srcset = f"{base}/card-600.webp {sw}w" + (f", {base}/card-1200.webp {w}w" if sw < w else "")
    return {"src": f"{base}/card-600.webp", "srcset": srcset, "w": w, "h": h}


def render_series(data: dict) -> str:
    s, pubs = data["series"], published(data)
    url = f"{SITE}/creative/"
    out = [head(f"{s['title']} · Creative Works · Elias Hossain", s["description"], url,
                f"{SITE}/assets/creative/og-series.jpg", "website",
                ialt=f"{s['title']}, a graphic novel series by {s['creator']}.")]
    out.append('<body class="cw">\n<a class="cw-skip" href="#main">Skip to content</a>\n')
    out.append(site_bar(True))
    out.append(f"""<main id="main">
<section class="cw-hero">
  <p class="cw-eyebrow">An independent series by {e(s['creator'])}</p>
  <h1>{e(s['title'])}</h1>
  <p class="cw-tagline">{e(s['tagline'])}</p>
  <p class="cw-lede">{e(s['description'])}</p>
</section>
""")
    if pubs:
        k = len(pubs)
        count = f"{k} chapter{'s' if k != 1 else ''} published"
        cards = []
        for idx, ch in enumerate(pubs):
            link = f"/creative/comics/{ch['slug']}/"
            img = card_img(ch)
            cov = ch.get("cover", {})
            n = len(ch["pages"])
            cards.append(f"""  <li class="cw-card">
    <div class="cw-card-art">
      <img src="{img['src']}" srcset="{img['srcset']}" sizes="(max-width: 760px) 92vw, 540px"
           width="{img['w']}" height="{img['h']}" alt="{e(cov.get('alt', ''))}" {'loading="lazy" ' if idx >= 2 else ''}decoding="async" />
    </div>
    <div class="cw-card-body">
      <p class="cw-card-meta"><span class="cw-card-n">Chapter {num(ch)}</span><span>{n} pages</span></p>
      <h3><a class="cw-card-link" href="{link}"><span class="cw-vh">Read Chapter {num(ch)}: </span>{e(ch['title'])}</a></h3>
      <p class="cw-card-syn">{e(ch['synopsis'])}</p>
      {themes(ch)}
      <span class="cw-btn cw-card-btn" aria-hidden="true">Read Chapter {num(ch)} <span>&rarr;</span></span>
    </div>
  </li>
""")
        cols = "cw-grid-3" if k >= 3 else "cw-grid-2" if k == 2 else "cw-grid-1"
        out.append(f"""<section class="cw-chapters" aria-labelledby="chapters-h">
  <header class="cw-chapters-head">
    <h2 id="chapters-h">The Chapters</h2>
    <p class="cw-count">{count}</p>
  </header>
  <ol class="cw-grid {cols}">
{''.join(cards)}  </ol>
</section>
""")
    closing = s.get("closing", "")
    out.append(f"""<section class="cw-closing" aria-label="Closing">
  {f'<p class="cw-closing-q">{e(closing)}</p>' if closing else ''}
  <p class="cw-more">{e(s['more_to_come'])}</p>
  <p class="cw-byline">A series by {e(s['creator'])}</p>
</section>
</main>
""")
    out.append(footer(data))
    out.append("</body>\n</html>\n")
    return "".join(out)


def render_chapter(data: dict, ch: dict, nxt: dict | None, prv: dict | None) -> str:
    s = data["series"]
    pages = page_files(ch)
    share = share_image(ch)
    cov = ch.get("cover", {})
    has_cover = bool(cov.get("file"))
    cover_attr = ' data-cover=""' if has_cover else ""
    n = len(pages)
    url = f"{SITE}/creative/comics/{ch['slug']}/"
    title = f"{ch['title']} · Chapter {num(ch)} · {s['title']}"
    ld = {
        "@context": "https://schema.org", "@type": "ComicIssue",
        "name": ch["title"], "issueNumber": ch["number"], "url": url,
        "datePublished": ch["published"], "description": ch["synopsis"],
        "numberOfPages": n, "image": share["url"],
        "author": {"@type": "Person", "name": s["creator"], "url": f"{SITE}/"},
        "isPartOf": {"@type": "ComicSeries", "name": s["title"], "url": f"{SITE}/creative/"},
        "keywords": ", ".join(ch.get("themes", [])),
    }
    if ch.get("genre"):
        ld["genre"] = ch["genre"]
    extra = (f'<meta property="article:author" content="{e(s["creator"])}" />\n'
             f'<meta property="article:published_time" content="{ch["published"]}" />\n'
             f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
             f'<link rel="preload" as="image" href="{pages[0]["small"]}" />\n')
    out = [head(title, ch["synopsis"], url, share["url"], "article", extra, share["w"], share["h"], share["alt"])]
    out.append(f'<body class="cw cw-reading" data-slug="{e(ch["slug"])}" data-pages="{n}" '
               f'data-title="{e(ch["title"])}"{cover_attr} data-share-text="{e(ch["title"] + " · " + s["title"] + " by " + s["creator"])}">\n')
    out.append('<a class="cw-skip" href="#reader">Skip to the comic</a>\n')
    out.append(f"""<header class="rd-bar">
  <a class="rd-back" href="/creative/"><span aria-hidden="true">&larr;</span> <span class="rd-back-t">All chapters</span></a>
  <p class="rd-title"><span class="rd-title-s">{e(s['title'])}</span><span class="rd-title-sep rd-title-s" aria-hidden="true">&middot;</span><span class="rd-title-n">Chapter {num(ch)}</span><span class="rd-title-sep" aria-hidden="true">&middot;</span><span class="rd-title-t">{e(ch['title'])}</span></p>
  <span class="rd-bar-end" aria-hidden="true"></span>
</header>
""")
    note = ""
    if ch.get("author_note"):
        note = f'<div class="rd-note"><h2>Author&rsquo;s note</h2><p>{e(ch["author_note"])}</p></div>'
    cover_fig = ""
    if has_cover:
        cw, chh = webp_size(ASSETS / ch["slug"] / "cover-1600.webp")
        cover_fig = (f'<figure class="rd-cover"><img src="/assets/creative/{ch["slug"]}/cover-1600.webp" width="{cw}" height="{chh}" '
                     f'alt="{e(cov.get("alt", ""))}" decoding="async" fetchpriority="high" draggable="false" /></figure>\n  ')
    out.append(f"""<main id="reader" class="rd" tabindex="-1" aria-label="{e(ch['title'])}, comic reader">
<section class="rd-card rd-intro{' rd-has-cover' if has_cover else ''}" data-slide="0" aria-labelledby="ch-title">
  {cover_fig}<div class="rd-card-in">
    <p class="cw-eyebrow">{e(s['title'])}</p>
    <p class="rd-chapter">Chapter {num(ch)}</p>
    <h1 id="ch-title">{e(ch['title'])}</h1>
    <p class="cw-synopsis">{e(ch['synopsis'])}</p>
    {themes(ch)}
    <p class="rd-byline">By {e(s['creator'])} <span aria-hidden="true">&middot;</span> {nice_date(ch['published'])} <span aria-hidden="true">&middot;</span> {n} pages</p>
    <div class="rd-start"><button type="button" class="cw-btn rd-begin">Begin reading <span aria-hidden="true">&darr;</span></button></div>
  </div>
</section>
""")
    for p in pages:
        eager = 'fetchpriority="high"' if p["n"] == 1 else 'loading="lazy"'
        out.append(f"""<figure class="rd-page" data-slide="{p['n']}" id="page-{p['n']}">
  <img src="{p['small']}" srcset="{p['srcset']}"
       sizes="(max-width: 960px) 100vw, 900px" width="{p['w']}" height="{p['h']}"
       alt="Page {p['n']} of {n}. {e(p['alt'])}" decoding="async" {eager} draggable="false" />
</figure>
""")
    q = f'<p class="rd-question">&ldquo;{e(ch["closing_question"])}&rdquo;</p>' if ch.get("closing_question") else ""
    nav = []
    if nxt:
        nav.append(f'<a class="cw-btn" href="/creative/comics/{nxt["slug"]}/">Next: Chapter {num(nxt)} <span aria-hidden="true">&rarr;</span></a>')
    nav.append('<button type="button" class="cw-btn cw-btn-ghost rd-again">Read again</button>')
    nav.append('<button type="button" class="cw-btn cw-btn-ghost rd-share">Share chapter</button>')
    nav.append('<a class="cw-btn cw-btn-ghost" href="/creative/">All chapters</a>')
    more = "" if nxt else f'<p class="cw-more">{e(s["more_to_come"])}</p>'
    prev_link = (f'<p class="rd-prevch"><a href="/creative/comics/{prv["slug"]}/">&larr; Chapter {num(prv)}, {e(prv["title"])}</a></p>'
                 if prv else "")
    out.append(f"""<section class="rd-card rd-end" data-slide="{n + 1}" aria-labelledby="end-h">
  <div class="rd-card-in">
    <p class="rd-chapter" id="end-h">End of Chapter {num(ch)}</p>
    {q}
    <span class="rd-rule" aria-hidden="true"></span>
    <p class="rd-endtitle">{e(ch['title'])}</p>
    {note}
    <div class="rd-start">{''.join(nav)}</div>
    {more}
    {prev_link}
    <p class="rd-credits">Created by {e(s['creator'])}.{(' ' + e(ch['credits'])) if ch.get('credits') else ''}</p>
    <p class="rd-copy">{e(s['copyright'])}</p>
    <p class="rd-copy"><a href="/">Elias Hossain &middot; Academic site</a></p>
  </div>
</section>
</main>
<button type="button" class="rd-arrow rd-prev" aria-label="Previous page"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button>
<button type="button" class="rd-arrow rd-next" aria-label="Next page"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></button>
""")
    thumbs = "".join(
        f'<li><button type="button" data-go="{p["n"]}" aria-label="Go to page {p["n"]}">'
        f'<img src="{p["thumb"]}" width="120" height="{round(120 * p["h"] / p["w"])}" alt="" loading="lazy" />'
        f'<span>{p["n"]}</span></button></li>'
        for p in pages)
    out.append(f"""<div class="rd-strip" id="rd-strip" hidden>
  <ol aria-label="Pages">{thumbs}<li><button type="button" data-go="{n + 1}" aria-label="Go to the end of the chapter" class="rd-strip-end"><span>End</span></button></li></ol>
</div>
<div class="rd-toolbar" role="toolbar" aria-label="Reading controls">
  <span class="rd-count" aria-hidden="true">1 / {n}</span>
  <div class="rd-track" role="slider" tabindex="0" aria-label="Reading progress" aria-valuemin="1" aria-valuemax="{n}" aria-valuenow="1" aria-valuetext="Page 1 of {n}">
    <span class="rd-track-fill"></span>{''.join(f'<i style="left:{100 * k / n:.4f}%"></i>' for k in range(1, n))}
  </div>
  <button type="button" class="rd-icon rd-thumbs" aria-label="Show page thumbnails" aria-expanded="false" aria-controls="rd-strip" title="Pages (T)"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5" width="4.5" height="14" rx=".5"/><rect x="9.75" y="5" width="4.5" height="14" rx=".5"/><rect x="16" y="5" width="4.5" height="14" rx=".5"/></svg></button>
  <button type="button" class="rd-icon rd-zoom-out" aria-label="Zoom out" title="Zoom out (&minus;)"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M8 11h6M16 16l4.5 4.5"/></svg></button>
  <button type="button" class="rd-icon rd-zoom-in" aria-label="Zoom in" title="Zoom in (+)"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M8 11h6M11 8v6M16 16l4.5 4.5"/></svg></button>
  <div class="rd-modes" role="group" aria-label="Reading mode">
    <button type="button" data-mode="page" aria-pressed="false" title="One page at a time">Page</button>
    <button type="button" data-mode="scroll" aria-pressed="false" title="Continuous vertical scroll">Scroll</button>
  </div>
  <button type="button" class="rd-icon rd-fs" aria-label="Enter fullscreen" title="Fullscreen (F)"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg></button>
</div>
<p class="rd-live" aria-live="polite" role="status"></p>
<div class="rd-toast" role="status" hidden></div>
<script src="/assets/creative/reader.js?v={ASSET_VERSION}" defer></script>
</body>
</html>
""")
    return "".join(out)


REDIRECT = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<title>Creative Works · Elias Hossain</title>
<meta http-equiv="refresh" content="0; url=/creative/" />
<link rel="canonical" href="https://eliashossain001.github.io/creative/" />
</head><body><p><a href="/creative/">Creative Works</a></p></body></html>
"""


def build(data: dict) -> None:
    pubs = published(data)
    (ROOT / "creative" / "index.html").write_text(render_series(data), encoding="utf-8")
    (ROOT / "creative" / "comics").mkdir(parents=True, exist_ok=True)
    (ROOT / "creative" / "comics" / "index.html").write_text(REDIRECT, encoding="utf-8")
    for i, ch in enumerate(pubs):
        d = ROOT / "creative" / "comics" / ch["slug"]
        d.mkdir(parents=True, exist_ok=True)
        nxt = pubs[i + 1] if i + 1 < len(pubs) else None
        prv = pubs[i - 1] if i > 0 else None
        (d / "index.html").write_text(render_chapter(data, ch, nxt, prv), encoding="utf-8")
        print(f"  wrote creative/comics/{ch['slug']}/index.html ({len(ch['pages'])} pages)")
    print("  wrote creative/index.html")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--import", dest="imp", nargs=2, metavar=("SLUG", "SOURCE_DIR"),
                    help="optimise a chapter's master pages into assets/creative/<slug>/")
    a = ap.parse_args()
    data = load()
    if a.imp:
        import_art(data, a.imp[0], Path(a.imp[1]).expanduser())
    build(data)
    share_images(data)


if __name__ == "__main__":
    main()
