"""
build.py — generates the site from content/*.json.

    python3 build.py

Writes index.html and projects/<slug>.html. No dependencies. Edit the JSON,
rerun, push. Tab order and the home copy live in content/_site.json.

Per-project fields the pages use:
  title, tab, status, line        plain title + one fragment, no sentence
  skills, tools, data             lists, shown first on tile and page
  question                        one sentence, the only full sentence up top
  did                             what was actually done, step by step
  found                           results, only where they are cleared to show
  so_what                         the decision a reader could make from this
  calls                           judgment calls, notes voice: "x over y. why"
  broke                           what failed or had to be redone
  tried                           one rejected approach, only if documented
  figures [{file, note, dark, interactive}]  note sits in the margin; interactive = path of a tools/ page the still opens
  embed                           path of a tools/ page shown whole inside the project page;
                                  figures marked "tile_only" then appear on the home tile only
  links [{label, url}]
  interactive                     url of a live tool; the tile's picture opens it and the
                                  project lands under "Tools you can use"

Home-page images come from assets/thumb/ (scripts/make_thumbs.py) when present.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUT_PROJECTS = ROOT / "projects"
OUT_TOOLS = ROOT / "tools"


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)


def cap(s: str) -> str:
    """A figure note, escaped, with **a leading headline** rendered bold.

    The house rule is that a figure's title lives in the card text and never in
    the PNG, so notes are written as "**Headline.** then the caption". Escaping
    alone left the asterisks on the page.
    """
    return BOLD.sub(r"<strong>\1</strong>", esc(s))


def plain(s: str) -> str:
    """The same note with the markup removed, for an alt attribute."""
    return esc(BOLD.sub(r"\1", s or ""))


def load():
    site = json.loads((CONTENT / "_site.json").read_text())
    projects = []
    for p in sorted(CONTENT.glob("*.json")):
        if p.name.startswith("_"):
            continue
        # iCloud leaves "<name> 2.json" copies behind. They are not cards and
        # must never become one; build.py is where that gets caught.
        if re.search(r" \d+$", p.stem):
            print(f"  ! skipping duplicate file: {p.name}")
            continue
        d = json.loads(p.read_text())
        # Private by default. A card ships ONLY when it is explicitly
        # flipped Public in the Studio, which is exactly what the Studio
        # has always claimed it does. Absent or false means not published.
        if d.get("hidden") or not d.get("public"):
            continue
        projects.append(d)
    order = {s: i for i, s in enumerate(site.get("order", []))}
    projects.sort(key=lambda d: (order.get(d["slug"], 999), d["title"]))
    return site, projects


def head(title: str, desc: str, depth: int) -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<link rel="stylesheet" href="{up}assets/style.css">
<script src="{up}assets/lightbox.js" defer></script>
</head>
<body>
"""


def site_header(site, depth: int) -> str:
    up = "../" * depth
    links = (f'<a href="{up}gallery.html">Figures</a>'
             '') + "".join(
        f'<a href="{esc(l["url"])}">{esc(l["label"])}</a>' for l in site.get("elsewhere", []))
    return f"""<header class="top wrap">
  <a class="name" href="{up}index.html">{esc(site["name"])}</a>
  <nav class="elsewhere">{links}</nav>
</header>
"""


def status_label(status: str) -> str:
    if not status:
        return ""
    return f'<span class="status status-{esc(status.replace(" ", "-"))}">{esc(status)}</span>'


def thumb(rel: str) -> str:
    """The small WebP from scripts/make_thumbs.py when it exists, else the original."""
    t = Path("assets/thumb") / Path(rel).with_suffix(".webp")
    return str(t) if (ROOT / t).exists() else rel


def target(url: str, up: str) -> str:
    return url if url.startswith("http") else f"{up}{url}"


def figure_panel(fig, depth: int, cls="panel", link=True, small=False) -> str:
    up = "../" * depth
    if fig.get("dark"):
        cls += " panel-dark"   # a screenshot of a dark UI, not a figure on paper
    src = f'{up}{esc(fig["file"])}'
    shown = f'{up}{esc(thumb(fig["file"]))}' if small else src
    img = f'<img src="{shown}" alt="{plain(fig.get("note", ""))}" loading="lazy" decoding="async">'
    # tiles are already links to the project page; everywhere else a figure
    # opens full size, in a lightbox with JS and as the raw file without
    inner = img if not link else f'<a class="zoom" href="{src}">{img}</a>'
    if fig.get("interactive"):
        # a still of an interactive page: say so on the image, and open the page, not the file
        cls += " panel-live"
        badge = '<span class="live-badge">&#9654; open the interactive version</span>'
        href = esc(target(fig["interactive"], up))
        inner = img + badge if not link else f'<a href="{href}">{img}{badge}</a>'
    return f'<div class="{cls}">{inner}</div>'


def chips(items, cls="tags"):
    return f'<ul class="{cls}">' + "".join(f"<li>{esc(t)}</li>" for t in items) + "</ul>"


def tile(p, wide: bool) -> str:
    figs = p.get("figures") or []
    # no figure, no empty picture frame: the tile becomes text only
    live = p.get("interactive")
    art = figure_panel(dict(figs[0], interactive=live) if live else figs[0], 0, link=bool(live), small=True) if figs else ""
    cls = "tile" + (" tile-wide" if wide and figs else "") + ("" if figs else " tile-text")
    skills = " · ".join(esc(s) for s in (p.get("skills") or [])[:4])
    if live and figs:
        # two links side by side: the picture opens the tool, the text opens the write-up
        return f"""<div class="{cls}">
  {art}
  <a class="tile-body" href="projects/{esc(p['slug'])}.html">
    <div class="tile-top"><h3>{esc(p['title'])}</h3>{status_label(p.get('status', ''))}</div>
    <p class="skills">{skills}</p>
    {chips((p.get('tools') or [])[:4])}
  </a>
</div>"""
    return f"""<a class="{cls}" href="projects/{esc(p['slug'])}.html">
  {art}
  <div class="tile-body">
    <div class="tile-top"><h3>{esc(p['title'])}</h3>{status_label(p.get('status', ''))}</div>
    <p class="skills">{skills}</p>
    {chips((p.get('tools') or [])[:4])}
  </div>
</a>"""


def papers_section(live=frozenset()) -> str:
    """Published papers as a strip of figure cards, drafts as a short list. Figures are
    cropped unmodified from the open-access PDFs; a paper without an open licence gets none."""
    f = CONTENT / "_publications.json"
    if not f.exists():
        return ""
    data = json.loads(f.read_text())
    cards = []
    for p in data.get("published", []):
        url = f"https://doi.org/{p['doi']}"
        art = (f'<div class="panel"><img src="{esc(thumb(p["figure"]))}" alt="{plain(p["figure_note"])}" loading="lazy" decoding="async"></div>'
               if p.get("figure") else f'<div class="panel paper-nofig"><span class="big">{esc(p.get("stat", ""))}</span><span>{esc(p.get("stat_note", ""))}</span></div>')
        lic = f' · {esc(p["licence"])}' if p.get("licence") else ""
        # Only link a project page that actually ships; a held-back card
        # would otherwise be a 404 advertised from the papers shelf.
        proj = (f' · <a href="projects/{esc(p["project"])}.html">project page</a>'
                if p.get("project") in live else "")
        cards.append(f"""<article class="paper">
  <a class="paper-link" href="{url}">{art}</a>
  <div class="paper-body">
    <h3><a href="{url}">{esc(p['title'])}</a></h3>
    <p class="paper-venue">{esc(p['venue'])}, {p['year']}{lic}{proj}</p>
    <p class="paper-note">{cap(p.get('figure_note', ''))}</p>
  </div>
</article>""")
    drafts = "".join(f"<li><b>{esc(d['title'])}</b> &middot; {esc(d['note'])}</li>" for d in data.get("in_progress", []))
    return (f'<section class="shelf" id="papers"><h2>Papers<span class="count">{len(cards)}</span></h2>'
            f'<p class="papers-lede">first-author, peer-reviewed. figures are the papers\' own, shown under their open licences.</p>'
            f'<div class="papers">{"".join(cards)}</div>'
            + (f'<div class="drafts"><span class="margin-note">in progress</span><ul>{drafts}</ul></div>' if drafts else "")
            + '</section>')


GROUPS = [("analyses", "Projects"), ("planned", "Planned"),
          ("earlier", "Earlier work")]


def group(p) -> str:
    if p["tab"] == "earlier":
        return "earlier"
    # A card whose paper is already on the Papers shelf would otherwise appear
    # twice on the homepage. "paper_only" keeps the project page (the Papers
    # shelf links to it) and drops the duplicate tile from the grid below.
    if p.get("paper_only"):
        return "paper_only"
    # A live tool and a written analysis are both work, and the card already says
    # which it is: the status pill reads "live" and the picture carries an
    # open-the-interactive-version badge. Splitting them into two shelves added a
    # division without adding information. Asked for three times; removed 10 Nov.
    return "planned" if p.get("status") == "planned" else "analyses"


def build_index(site, projects):
    tabs = [{"id": g, "label": label} for g, label in GROUPS if any(group(p) == g for p in projects)]
    ordered = ([{"id": "papers", "label": "Papers"}]
               + tabs)
    jump = " · ".join(f'<a href="#{esc(t["id"])}">{esc(t["label"])}</a>' for t in ordered)
    sections = {}
    for t in tabs:
        # projects with a figure first, so every section opens on an image
        # The "featured" number sets a card's position at the top of its shelf.
        items = sorted((p for p in projects if group(p) == t["id"]),
                       key=lambda p: (p.get("featured", 99), not p.get("figures")))
        tiles = "".join(tile(p, wide=(i == 0)) for i, p in enumerate(items))
        sections[t["id"]] = (
            f'<section class="shelf" id="{esc(t["id"])}"><h2>{esc(t["label"])}'
            f'<span class="count">{len(items)}</span></h2><div class="grid">{tiles}</div></section>')
    rest_html = list(sections.values())
    works = "".join(f"<li>{esc(w)}</li>" for w in site.get("works_with", []))
    body = f"""{site_header(site, 0)}
<main class="wrap">
  <section class="hero">
    <h1>{esc(site['name'])}</h1>
    <p class="affil">{esc(site['affiliation'])}</p>
    <div class="works"><span class="margin-note">works with</span><ul>{works}</ul></div>
    <p class="hero-archive"><a href="#papers">six first-author papers &rarr;</a></p>
  </section>
  <nav class="jump" aria-label="Subjects">{jump}</nav>
  {papers_section({p["slug"] for p in projects})}
  {''.join(rest_html)}
</main>
<footer class="wrap foot">{esc(site.get('footer', ''))}</footer>
</body>
</html>
"""
    (ROOT / "index.html").write_text(head(site["title"], site["affiliation"], 0) + body)


def ack_block(text) -> str:
    """Data-use acknowledgement. Some sources require this in anything published
    from them, so it renders as its own block rather than a line in a list."""
    if not text:
        return ""
    return f'<section class="ack"><span class="margin-note">data use</span><p>{esc(text)}</p></section>'


def row(label, inner):
    """One annotated row: a lowercase serif note in the margin, content beside it."""
    if not inner:
        return ""
    return f'<div class="row"><div class="margin-note">{esc(label)}</div><div class="row-body">{inner}</div></div>'


def ul(items):
    # a bare string is iterable, so a field written as "text" instead of
    # ["text"] used to render one bullet per character. tests/checks catches it
    # at authoring time; this line keeps it off the page either way.
    if isinstance(items, str):
        items = [items]
    items = [i for i in (items or []) if i]
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>" if items else ""


def embed_block(p) -> str:
    """A tools/ page shown whole inside its project page. The frame grows with
    its content, so the reader scrolls one page and never a box inside a page."""
    if not p.get("embed"):
        return ""
    return (f'<iframe class="embed" src="../{esc(p["embed"])}?embed" title="{esc(p["title"])}"></iframe>'
            "<script>(()=>{const f=document.querySelector('iframe.embed'),"
            "fit=()=>{f.style.height=f.contentDocument.querySelector('main').offsetHeight+'px'},"
            "on=()=>{new ResizeObserver(fit).observe(f.contentDocument.querySelector('main'));fit()};"
            "f.contentDocument?.querySelector('main')?on():f.addEventListener('load',on)})()</script>")


def build_project(site, p, tab_label):
    depth = 1
    links = list(p.get("links") or [])
    if p.get("host_file"):
        src = ROOT / p["host_file"]
        if src.exists():
            links.insert(0, {"label": "open it", "url": f"../{p['host_file']}"})
    link_html = "".join(
        f'<a class="btn{" btn-primary" if i == 0 else ""}" href="{esc(l["url"])}">{esc(l["label"])}</a>'
        for i, l in enumerate(links))
    spec = "".join(
        f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in (
            ("skills", " · ".join(esc(s) for s in p.get("skills") or [])),
            ("tools", chips(p.get("tools") or [])),
            ("data", " · ".join(esc(s) for s in p.get("data") or [])),
            ("status", status_label(p.get("status", ""))),
        ) if v)
    figs = "".join(
        f'<figure class="fig">{figure_panel(f, depth)}'
        f'<figcaption class="margin-note">{cap(f.get("note", ""))}</figcaption></figure>'
        for f in (p.get("figures") or []) if not (p.get("embed") and f.get("tile_only")))
    live = embed_block(p)
    body = f"""{site_header(site, depth)}
<main class="wrap article">
  <a class="back" href="../index.html#{group(p)}">&larr; {esc(tab_label)}</a>
  <h1>{esc(p['title'])}</h1>
  <p class="line">{esc(p.get('line', ''))}</p>
  <dl class="spec">{spec}</dl>
  {f'<div class="actions">{link_html}</div>' if link_html else ''}
  {row('question', f"<p>{esc(p['question'])}</p>" if p.get('question') else '')}
  {f'<div class="figs">{figs}</div>' if figs else ''}{live}
  {row('what i did', ul(p.get('did')))}
  {row('what is in here', ul(p.get('items')))}
  {row('planned', ul(p.get('planned')))}
  {row('what came out', ul(p.get('found')))}{row('cost per 1,000 screened', ul(p.get('cost_per_1000')))}
  {row('calls made', ul(p.get('calls')))}
  {row('what broke', ul(p.get('broke')))}
  {row('what i tried', f"<p>{esc(p['tried'])}</p>" if p.get('tried') else '')}
  {row('so what', ul(p.get('so_what')))}
  {row('not shown', ul(p.get('not_shown')))}
  {ack_block(p.get('acknowledgement'))}
</main>
<footer class="wrap foot">{esc(site.get('footer', ''))}</footer>
</body>
</html>
"""
    OUT_PROJECTS.mkdir(exist_ok=True)
    (OUT_PROJECTS / f"{p['slug']}.html").write_text(
        head(f"{p['title']} · {site['name']}", p.get("line", ""), depth) + body)


def build_gallery(site):
    """Every matplotlib figure, one page. Files live in gallery/ under stable
    names, so regenerating a figure overwrites it and this page follows."""
    f = CONTENT / "_gallery.json"
    if not f.exists():
        return
    data = json.loads(f.read_text())
    figs = data["figures"]
    by_slug = {}
    titles = {p["slug"]: p["title"] for p in load()[1]}
    # Only gallery figures whose project actually ships. A held-back card
    # must not leak through the figure page or link to a page that is gone.
    figs = [f for f in figs if f["slug"] in titles]
    for fig in figs:
        by_slug.setdefault(fig["slug"], []).append(fig)

    blocks = []
    for slug, items in by_slug.items():
        cards = "".join(
            f'<figure class="gcard"><div class="panel"><a class="zoom" href="{esc(i["file"])}">'
            f'<img src="{esc(i["file"])}" alt="{plain(i["note"])}" loading="lazy"></a></div>'
            f'<figcaption><span class="margin-note">{cap(i["note"])}</span>'
            f'<span class="gmeta mono">{esc(i["file"].split("/")[-1])} · rebuilt {esc(i["rebuilt"])}</span>'
            f'</figcaption></figure>' for i in items)
        blocks.append(
            f'<section class="gsection"><h2>{esc(titles.get(slug, slug))}'
            f'<a class="gto" href="projects/{esc(slug)}.html">the project &rarr;</a></h2>'
            f'<div class="ggrid">{cards}</div></section>')

    body = f"""{site_header(site, 0)}
<main class="wrap article" style="max-width:1120px">
  <a class="back" href="index.html">&larr; projects</a>
  <h1>Figures</h1>
  <p class="line">every figure on the site, {len(figs)} of them. click any one for full size</p>
  <div class="row">
    <div class="margin-note">how this stays current</div>
    <div class="row-body"><p>Each file sits in <code>gallery/</code> under a fixed name.
    Rerun the figure scripts, run <code>scripts/sync_gallery.py</code>, and every figure here is
    overwritten in place, so the page never drifts from what the code produces.
    Palette and marks come from <code>figstyle.py</code>, version {esc(data["version"])}:
    pastel fills, strokes derived in CIELAB, transparency set by how crowded each point is.</p></div>
  </div>
  {''.join(blocks)}
</main>
<footer class="wrap foot">{esc(site.get('footer', ''))}</footer>
</body>
</html>
"""
    (ROOT / "gallery.html").write_text(
        head(f"Figures · {site['name']}", f"{len(figs)} matplotlib figures", 0) + body)


def build_archive(site):
    """Every notebook on the machine, bucketed, with an honest provenance mark.
    Generated by scripts/inventory_notebooks.py; rerun it to refresh."""
    f = CONTENT / "_archive.json"
    if not f.exists():
        return
    data = json.loads(f.read_text())
    rows, counts = data["rows"], data["counts"]
    mine = sum(c["mine"] for c in counts.values())
    third = sum(c["third party"] for c in counts.values())
    unclear = sum(c["unclear"] for c in counts.values())

    order = sorted(counts, key=lambda b: -sum(counts[b].values()))
    chips = "".join(
        f'<button class="fchip" data-bucket="{esc(b)}">{esc(b)}'
        f'<span class="count">{sum(counts[b].values())}</span></button>' for b in order)
    body_rows = "".join(
        f'<tr data-bucket="{esc(r["bucket"])}" data-prov="{esc(r["provenance"])}">'
        f'<td>{esc(r["name"])}{" <span class=stub>stub</span>" if r.get("stub") else ""}</td>'
        f'<td class="mono">{esc(r["date"])}</td>'
        f'<td class="mono num">{r.get("cells", 0)}</td>'
        f'<td><span class="prov prov-{esc(r["provenance"].replace(" ", "-"))}">{esc(r["provenance"])}</span></td>'
        f'<td class="mono path">{esc(r["path"])}</td></tr>' for r in rows)

    body = f"""{site_header(site, 0)}
<main class="wrap article" style="max-width:1120px">
  <a class="back" href="index.html">&larr; projects</a>
  <h1>Notebook archive</h1>
  <p class="line">every jupyter notebook on my machine, {len(rows)} of them, bucketed and marked</p>
  <div class="row">
    <div class="margin-note">why this is here</div>
    <div class="row-body"><p>My files are scattered across this machine, a Google Drive, two OneDrive
    accounts and iCloud, going back to 2021. Rather than pretend the project pages are the whole record,
    this is the whole record: what I wrote, what I downloaded to learn from, and what I cannot tell
    apart without opening it.
    {mine} look like mine, {third} are clearly someone else's teaching material, {unclear} are unclear.
    The marks come from a script, not from me reading {len(rows)} files, so treat them as a first pass.</p></div>
  </div>
  <div class="filters">
    <input id="q" type="search" placeholder="filter by name or path" aria-label="filter">
    <button class="fchip on" data-bucket="all">all<span class="count">{len(rows)}</span></button>
    {chips}
  </div>
  <div class="tablewrap"><table class="archive">
    <thead><tr><th>notebook</th><th>last touched</th><th>cells</th><th>looks like</th><th>where it lives</th></tr></thead>
    <tbody>{body_rows}</tbody>
  </table></div>
  <p class="foot-note margin-note">generated {esc(data["generated"])} by scripts/inventory_notebooks.py. paths only, no notebook contents.</p>
</main>
<footer class="wrap foot">{esc(site.get('footer', ''))}</footer>
<script src="assets/archive.js"></script>
</body>
</html>
"""
    (ROOT / "archive.html").write_text(
        head(f"Notebook archive · {site['name']}",
             f"{len(rows)} notebooks on my machine, bucketed and marked by provenance", 0) + body)


def main():
    site, projects = load()
    labels = {t["id"]: t["label"] for t in site["tabs"]}
    unknown = [p["slug"] for p in projects if p["tab"] not in labels]
    if unknown:
        raise SystemExit(f"projects with an unknown tab: {unknown}")
    build_index(site, projects)
    # build_archive(site)  # held back: lists local paths for 248 notebooks
    build_gallery(site)
    for p in projects:
        build_project(site, p, dict(GROUPS).get(group(p), "Papers"))

    # Prune orphans. A card held back in the Studio must not keep serving
    # the page from the last build it was in: the file has to leave the
    # repo, or "private" only means "unlinked from the index".
    keep = {f"{p['slug']}.html" for p in projects}
    pruned = 0
    pages = ROOT / "projects"
    if pages.is_dir():
        for stale in sorted(pages.glob("*.html")):
            if stale.name not in keep:
                stale.unlink()
                pruned += 1
    write_order(projects)
    print(f"built index + {len(projects)} project pages"
          + (f", pruned {pruned} orphaned" if pruned else ""))


def write_order(projects) -> None:
    """Write ORDER.md: the homepage order as this build actually produced it.

    Every snapshot of the card order drifts, because the sessions that edit
    the cards do not know the snapshot exists. This file cannot drift: it is
    regenerated from the same list that writes index.html, every build. If it
    disagrees with the page, the build did not run.
    """
    lines = ["# Card order on the homepage",
             "",
             "Generated by `build.py`. Do not edit by hand: edit the cards and rebuild.",
             "",
             "Order inside a shelf comes from `featured` in `content/<slug>.json`:"
             " lower number first, then cards with figures, then the rest.",
             "To move a card, change its `featured` number and run `python3 build.py`.",
             ""]
    for gid, label in GROUPS:
        items = sorted((p for p in projects if group(p) == gid),
                       key=lambda p: (p.get("featured", 99), not p.get("figures")))
        if not items:
            continue
        lines += [f"## {label}", ""]
        for i, p in enumerate(items, 1):
            feat = p.get("featured")
            pin = f"featured {feat}" if feat is not None else "unpinned"
            flags = [pin, p.get("status", "?")]
            if not p.get("public"):
                flags.append("not public")
            n = len(p.get("figures", []))
            flags.append(f"{n} figure{'s' if n != 1 else ''}")
            lines.append(f"{i}. **{p['slug']}** — {p.get('title','')}  "
                         f"\n   <sub>{' · '.join(flags)}</sub>")
        lines.append("")
    (ROOT / "ORDER.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
