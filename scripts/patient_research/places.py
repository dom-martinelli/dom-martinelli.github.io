"""Weekly check of tools/data/patient-research/places.json, the hand-checked list of university study pages.

An entry gets a `gone` date, and leaves the map, only when its server answers "not found" (404 or 410).
Every other failure changes nothing: many hospital sites refuse scripts. A page that comes back is shown again.
"""
import datetime as dt, json, pathlib, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

FILE = pathlib.Path(__file__).resolve().parents[2] / "tools/data/patient-research/places.json"


def status(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (patient-research-watch)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except Exception as e:
        return getattr(e, "code", 0)


def main():
    data = json.loads(FILE.read_text())
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(status, [p["u"] for p in data]))
    for p, code in zip(data, codes):
        if code in (404, 410):
            p.setdefault("gone", dt.date.today().isoformat())
            print("not found:", p["n"], p["u"])
        elif code == 200:
            p.pop("gone", None)
    FILE.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in data) + "\n]\n")
    print(len(data), "pages,", codes.count(200), "answered,", sum("gone" in p for p in data), "not found,", sum(c not in (200, 404, 410) for c in codes), "refused or slow")


if __name__ == "__main__":
    main()
