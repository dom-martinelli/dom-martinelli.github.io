"""Weekly check of tools/data/patient-research/projects.json, the hand-written list of ongoing projects.

Each project has a `find` phrase copied from its source page. If the phrase is gone, the project may have
ended or changed, so the entry gets a `moved` date and the site says so until someone rereads the page.
A page that can't be reached changes nothing: many sites refuse scripts.

Usage: python3 projects.py            after rereading a page, set its `checked` date and delete `moved`
"""
import datetime as dt, html, json, pathlib, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

FILE = pathlib.Path(__file__).resolve().parents[2] / "tools/data/patient-research/projects.json"


def plain(s):
    s = html.unescape(re.sub(r"(?s)<(script|style)\b.*?</\1>|<[^>]+>", " ", s))
    return re.sub(r"[\W_]+", " ", s).lower().strip()


def page(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (patient-research-watch)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return plain(r.read().decode("utf-8", "replace"))
    except Exception as e:
        # Only "not found" counts as gone. Anything else is a page we could not read.
        return "" if getattr(e, "code", 0) in (404, 410) else None


def main():
    data = json.loads(FILE.read_text())
    urls = sorted({p["url"] for p in data})
    with ThreadPoolExecutor(6) as pool:
        text = dict(zip(urls, pool.map(page, urls)))
    for p in data:
        t = text[p["url"]]
        if t is None:
            print("could not read", p["url"], file=sys.stderr)
        elif plain(p["find"]) in t:
            p.pop("moved", None)
        elif "moved" not in p:
            p["moved"] = dt.date.today().isoformat()
            print("changed:", p["name"], p["url"])
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print(len(data), "projects,", sum("moved" in p for p in data), "to reread,", sum(t is None for t in text.values()), "pages unreadable")


if __name__ == "__main__":
    main()
