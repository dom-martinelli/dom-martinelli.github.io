"""Build the Figure brand lab: every matplotlib PNG on a public card, recolorable in the browser.

    uv run --no-project --with pillow --with numpy python scripts/brand_lab.py <out_dir>

Writes <out_dir>/index.html, <out_dir>/data.json and <out_dir>/f/<n>.png (downscaled copies).
Publish the folder as an Artifact. Nothing in the repo changes, so the lab cannot drift:
rerun it whenever cards or figures change.

How the recolor works (the page does the per-pixel part):
  every pixel of a matplotlib PNG is, to a close approximation, a blend between two
  "nodes": the background, the ink (text and axes), or one of a handful of flat key
  colors. This script finds those nodes per figure. The page fits each unique pixel
  color to the nearest node-to-node line, remembers where on the line it sits, and
  re-blends with whatever new node colors you pick. Antialiased edges and light tints
  follow their parent color for free.
"""
import json, re, sys, shutil
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]).resolve()
MAXW = 1000
HOUSE = {"#3D7BB8": "blue", "#C4545C": "red", "#00918A": "teal", "#B87C14": "gold", "#7B62A8": "purple"}


def hx(c):
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c)


def is_mpl(p):
    head = p.read_bytes()[:8000]
    return re.search(rb"Matplotlib version ?([0-9.]+)", head)


def headline(note):
    m = re.match(r"\s*\*\*(.+?)\*\*\s*(.*)", note or "", re.S)
    return (m.group(1).strip(), m.group(2).strip()) if m else ("", (note or "").strip())


def analyse(arr):
    h, w, _ = arr.shape
    px = arr.reshape(-1, 3).astype(np.int32)
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]]).astype(np.int32)
    bcodes, bcounts = np.unique((border[:, 0] << 16) | (border[:, 1] << 8) | border[:, 2], return_counts=True)
    b = int(bcodes[bcounts.argmax()]); bg = np.array([b >> 16, (b >> 8) & 255, b & 255])
    codes = (px[:, 0] << 16) | (px[:, 1] << 8) | px[:, 2]
    ucodes, ucounts = np.unique(codes, return_counts=True)
    ucol = np.stack([ucodes >> 16, (ucodes >> 8) & 255, ucodes & 255], 1)
    chroma = ucol.max(1) - ucol.min(1)
    lum = ucol @ np.array([0.299, 0.587, 0.114])
    total = len(px)
    # ink: the most common dark, low-chroma color
    dark = (chroma < 24) & (lum < 120)
    ink = ucol[dark][ucounts[dark].argmax()] if dark.any() else np.array([34, 34, 34])
    # keys: chromatic colors, most frequent first. A color close to a key adds its pixels to
    # that key; a color that is a blend along an existing line (antialiasing, a wash) is
    # absorbed unless it is common enough to be a fill of its own.
    cand = np.where(chroma > 34)[0]
    cand = cand[np.argsort(-ucounts[cand])][:6000]
    keys = []
    def on_line(c):
        nodes = [bg.astype(float), ink.astype(float)] + [k["c"].astype(float) for k in keys]
        for i in range(len(nodes)):
            for j in range(max(i + 1, 2), len(nodes)):
                A, B = nodes[i], nodes[j]; d = B - A; a = np.dot(c - A, d) / max(np.dot(d, d), 1)
                if 0 <= a <= 1 and np.linalg.norm(A + a * d - c) < 16:
                    return True
        return False
    for i in cand:
        c = ucol[i].astype(float); n = int(ucounts[i])
        near = next((k for k in keys if np.abs(c - k["c"]).sum() < 42), None)
        if near is not None:
            near["n"] += n; continue
        if len(keys) >= 12 or n < max(25, total * 0.00015):
            continue
        if on_line(c) and n < total * 0.004:
            continue
        keys.append({"c": ucol[i].copy(), "n": n})
    keys = [k for k in keys if k["n"] >= max(80, total * 0.0004)]
    # tints: a key that is a blend of the background and a stronger key follows that key
    for k in keys:
        best = None
        for j, K in enumerate(keys):
            if K is k or np.abs(K["c"] - bg).sum() <= np.abs(k["c"] - bg).sum():
                continue
            d = (K["c"] - bg).astype(float); a = float(np.dot(k["c"] - bg, d) / max(np.dot(d, d), 1))
            r = float(np.linalg.norm(bg + a * d - k["c"]))
            if 0.08 < a < 0.88 and r < 14 and (best is None or r < best[0]):
                best = (r, j, a)
        if best:
            k["p"], k["a"] = best[1], round(best[2], 3)
    chromatic_px = int(ucounts[chroma > 34].sum())
    return bg, ink, keys, chromatic_px / total


def main():
    figs = []
    for f in sorted((ROOT / "content").glob("*.json")):
        if f.name.startswith("_"):
            continue
        d = json.loads(f.read_text())
        if not d.get("public") or d.get("hidden"):
            continue
        for fig in d.get("figures") or []:
            src = fig.get("src") or fig.get("file")
            if src and (ROOT / src).exists():
                figs.append((d, src, fig.get("note", "")))
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "f").mkdir(parents=True)
    out, skipped = [], []
    for d, src, note in figs:
        p = ROOT / src
        if not is_mpl(p):
            skipped.append({"slug": d["slug"], "src": src})
            continue
        im = Image.open(p)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA"); base = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(base, im)
        im = im.convert("RGB")
        if im.width > MAXW:
            im = im.resize((MAXW, round(im.height * MAXW / im.width)), Image.LANCZOS)
        n = len(out)
        im.save(OUT / "f" / f"{n}.png", optimize=True)
        bg, ink, keys, chroma_share = analyse(np.asarray(im))
        head, cap = headline(note)
        out.append({"i": n, "slug": d["slug"], "project": d.get("title", d["slug"]), "src": src,
                    "w": im.width, "h": im.height, "head": head, "cap": cap,
                    "ack": d.get("acknowledgement", ""),
                    "bg": hx(bg), "ink": hx(ink), "chroma": round(chroma_share, 3),
                    "keys": [{"c": hx(k["c"]), "n": k["n"], **({"p": k["p"], "a": k["a"]} if "p" in k else {})} for k in keys]})
    # global families: base (non-tint) keys across all figures, clustered by color
    fams = []
    for f in out:
        for k in f["keys"]:
            if "p" in k:
                continue
            c = np.array([int(k["c"][i:i + 2], 16) for i in (1, 3, 5)])
            w = k["n"] / (f["w"] * f["h"])
            j = next((j for j, F in enumerate(fams) if np.abs(F["c"] - c).sum() < 54), None)
            if j is None:
                fams.append({"c": c, "w": 0.0, "figs": set()}); j = len(fams) - 1
            fams[j]["w"] += w; fams[j]["figs"].add(f["i"]); k["f"] = j
    order = sorted(range(len(fams)), key=lambda i: -len(fams[i]["figs"]) - fams[i]["w"])
    remap = {old: new for new, old in enumerate(order)}
    for f in out:
        for k in f["keys"]:
            if "f" in k:
                k["f"] = remap[k["f"]]
    families = [{"c": hx(fams[i]["c"]), "figs": len(fams[i]["figs"])} for i in order]
    data = {"figures": out, "families": families, "skipped": skipped, "house": HOUSE}
    (OUT / "data.json").write_text(json.dumps(data, separators=(",", ":")))
    html = (ROOT / "scripts" / "brand_lab_template.html").read_text()
    (OUT / "index.html").write_text(html)
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"{len(out)} matplotlib figures, {len(skipped)} skipped (not matplotlib), "
          f"{len(families)} color families, {size/1e6:.1f} MB -> {OUT}")


if __name__ == "__main__":
    main()
