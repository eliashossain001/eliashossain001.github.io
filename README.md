# eliashossain001.github.io

## Creative Works (`/creative/`)

A separate, monochrome section for the graphic-novel series *The Quiet Philosophy of Being Human*.
It shares nothing with the academic pages except the nav link, so editing one never affects the other.

| Path | What it is |
|---|---|
| `creative/chapters.json` | **Single source of truth**: series text plus one entry per chapter |
| `scripts/build_creative.py` | Optimises artwork and renders the HTML below from the JSON |
| `assets/creative/creative.css`, `reader.js` | Shared styles and the comic reader (hand-written, not generated) |
| `assets/creative/<slug>/` | Generated: `pNN-1080.webp` / `pNN-2160.webp`, `cover-*.webp`, `og.jpg` |
| `creative/index.html`, `creative/comics/<slug>/index.html` | Generated: do not edit by hand |

### Publishing a new chapter

1. Put the finished, lettered master pages (PNG/JPG, ideally 2160 px wide or more) in any folder.
2. Add an entry to `chapters` in `creative/chapters.json`. Copy an existing entry and change:
   `number` (the chapter's place in the series, not its publication order; renumbering is safe, slugs and URLs don't change), `title`, `slug` (URL-safe, e.g. `the-next-title`), `published` (YYYY-MM-DD), `synopsis`,
   `themes`, optional `author_note` / `closing_question` (shown on the end card; leave `""` to hide),
   `cover` (the landing card shows the whole cover page in a 3:4 frame: `{"file": "cover.png"}` for a separate cover file,
   or `{"from_page": 1}` to use a page; optional `"box": [x0, y0, x1, y1]` crops the wide share image),
   and `pages`: one `{"source": "<file name>", "alt": "<description incl. dialogue>"}` per page, **in reading order**.
   Set `"status": "draft"` to build it without linking it anywhere; `"published"` to show it.
3. Optimise the artwork and render the pages (needs Pillow):
   ```bash
   python3 scripts/build_creative.py --import <slug> /path/to/master/pages
   ```
   After a text-only edit of `chapters.json`, `python3 scripts/build_creative.py` (no Pillow needed) is enough.
4. Preview: `python3 -m http.server 8123 --directory .` → `http://127.0.0.1:8123/creative/`.
5. Commit `creative/`, `assets/creative/` and `chapters.json`, then push `main` (GitHub Pages serves it directly).

The landing page shows every published chapter as an equal cover card in series order ("The Chapters", with an
automatic published-chapter count; 1, 2 or 3 columns depending on how many there are), followed by the series'
`closing` line. Each chapter's end card links to the next and previous chapter. Every build also refreshes the share
images, which print the chapter number. If you change `creative.css` or `reader.js`, bump
`ASSET_VERSION` in the script and rebuild so browsers fetch the new files.

### Reader

Page View (default on desktop) and Scroll View (default on phones), switchable at any time and remembered.
Keys: `←`/`→` (also PageUp/PageDown, Space), `Home`/`End`, `F` fullscreen, `+`/`-`/`0` zoom; double-click to zoom.
Touch: swipe to turn pages in Page View; pinch or double-tap to zoom. Position is stored in `localStorage`;
`#page-N` links open a specific page. Scroll View works without JavaScript.
