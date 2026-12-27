"""Draw the map outlines once: python3 outlines.py countries-50m.json states-10m.json
Input: Natural Earth countries (npm world-atlas) and US Census states (npm us-atlas), both public domain, as TopoJSON.
Output: two SVG paths on a Mercator map 50,000 units wide. The page draws them itself, so no map company sees visitors."""
import json, math, pathlib, sys

OUT = pathlib.Path(__file__).resolve().parents[2] / "tools/data/patient-research/outlines.json"


def xy(lon, lat):
    lat = max(-84, min(84, lat))
    return (lon + 180) / 360 * 1000, 500 - 1000 / (2 * math.pi) * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def simplify(p, tol):
    """Douglas-Peucker on one shared border line, so neighbours still meet after points are dropped."""
    keep, stack = {0, len(p) - 1}, [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = p[a], p[b]
        dx, dy = x2 - x1, y2 - y1
        n, far, at = math.hypot(dx, dy), 0, None
        for i in range(a + 1, b):
            d = abs(dx * (y1 - p[i][1]) - (x1 - p[i][0]) * dy) / n if n else math.hypot(p[i][0] - x1, p[i][1] - y1)
            if d > far:
                far, at = d, i
        if far > tol:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [p[i] for i in sorted(keep)]


def path(file, name, tol, skip=()):
    t = json.load(open(file))
    (sx, sy), (tx, ty) = t["transform"]["scale"], t["transform"]["translate"]
    arcs = []
    for a in t["arcs"]:
        x = y = 0
        line = []
        for dx, dy in a:
            x, y = x + dx, y + dy
            line.append(xy(x * sx + tx, y * sy + ty))
        arcs.append(simplify(line, tol))
    out = []
    for g in t["objects"][name]["geometries"]:
        if g.get("properties", {}).get("name") in skip or not g.get("type"):
            continue
        for poly in [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]:
            for ring in poly:
                pts = []
                for i in ring:
                    part = arcs[i] if i >= 0 else arcs[~i][::-1]
                    pts += part[1:] if pts else part
                # Russia and Fiji cross the date line: let the shape run past the edge and draw it on both sides
                line, shift = [], 0
                for i, (x, y) in enumerate(pts):
                    if i and abs(x - pts[i - 1][0]) > 500:
                        shift += 1000 if x < pts[i - 1][0] else -1000
                    line.append((x + shift, y))
                xs = [x for x, _ in line]
                copies = [0] + ([-1000] if max(xs) > 1001 else []) + ([1000] if min(xs) < -1 else [])
                q = [(round(x * 50), round(y * 50)) for x, y in line]
                q = [p for i, p in enumerate(q) if not i or p != q[i - 1]]
                if len(q) < 4:
                    continue
                d = " ".join(f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in zip(q, q[1:-1])).replace(" -", "-") + "z"
                out += [f"M{q[0][0] + c * 50} {q[0][1]}l{d}" for c in copies]
    return "".join(out)


if __name__ == "__main__":
    OUT.write_text(json.dumps({"countries": path(sys.argv[1], "countries", .04, {"Antarctica"}), "states": path(sys.argv[2], "states", .015)}))
    print(OUT.stat().st_size, "bytes")
