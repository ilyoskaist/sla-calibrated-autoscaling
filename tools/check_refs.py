"""Check every cited reference against Crossref (DOI) and the arXiv API.

Reads paper/references_status.md (one row per citation key), looks up each DOI on Crossref and
each arXiv id on export.arxiv.org; entries with neither are searched on Crossref by title.
Writes results/refcheck.json with the metadata found and the differences to the cited text.
Usage: python tools/check_refs.py
"""
import difflib
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "sla-paper-refcheck/1.0"}


def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except Exception as e:                 # retry transient failures
            err = e
            time.sleep(2 * (k + 1))
    raise err


def crossref(doi):
    m = json.loads(get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))["message"]
    return {"title": (m.get("title") or [""])[0], "authors": [a.get("family", a.get("name", "")) for a in m.get("author", [])],
            "year": (m.get("issued", {}).get("date-parts") or [[None]])[0][0], "venue": (m.get("container-title") or [""])[0],
            "volume": m.get("volume"), "issue": m.get("issue"), "pages": m.get("page"), "doi": m.get("DOI"),
            "type": m.get("type")}


def crossref_search(title, author):
    q = urllib.parse.urlencode({"query.bibliographic": title, "query.author": author, "rows": 3})
    items = json.loads(get("https://api.crossref.org/works?" + q))["message"]["items"]
    best = None
    for it in items:
        t = (it.get("title") or [""])[0]
        s = difflib.SequenceMatcher(None, t.lower(), title.lower()).ratio()
        if best is None or s > best[0]:
            best = (s, it.get("DOI"))
    return best


def arxiv(aid):
    x = ET.fromstring(get("https://export.arxiv.org/api/query?id_list=" + aid))
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    e = x.find("a:entry", ns)
    if e is None or e.find("a:title", ns) is None:
        return None
    t = " ".join(e.find("a:title", ns).text.split())
    au = [" ".join(a.find("a:name", ns).text.split()) for a in e.findall("a:author", ns)]
    jr = e.find("x:journal_ref", ns)
    dd = e.find("x:doi", ns)
    return {"title": t, "authors": [a.split()[-1] for a in au], "full_authors": au,
            "published": e.find("a:published", ns).text[:10], "journal_ref": jr.text if jr is not None else None,
            "doi": dd.text if dd is not None else None}


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


rows = []
for line in open(os.path.join(ROOT, "paper", "references_status.md"), encoding="utf-8"):
    c = [x.strip() for x in line.strip().strip("|").split(" | ")]
    if line.startswith("| ") and len(c) >= 3 and c[0] not in ("Key",) and not c[0].startswith("---"):
        rows.append((c[0], c[1]))

out = {}
for key, ref in rows:
    text = re.sub(r"\[[^\]]*\]\([^)]*\)", "", ref)
    doi = re.search(r"DOI\s*(10\.\d{4,9}/[^\s;,]+?)(?:[.;,]?\s|[.;,]?$)", text)
    ax = re.search(r"arXiv:(\d{4}\.\d{4,5})", text)
    tm = re.search(r"\(\d{4}[^)]*\)\.\s*(.+?)\.\s", text)
    title = tm.group(1).strip("*") if tm else ""
    first = re.split(r"[ ,]", text.strip())[0]
    r = {"cited": text.strip(), "title_cited": title}
    try:
        if doi:
            r["crossref"] = crossref(doi.group(1).rstrip("."))
        if ax:
            r["arxiv"] = arxiv(ax.group(1))
        if not doi and title and not key.endswith("-docs"):
            s = crossref_search(title, first)
            if s and s[0] > 0.85:
                r["search_doi"] = s[1]
                r["crossref"] = crossref(s[1])
    except Exception as e:
        r["error"] = repr(e)
    found = r.get("crossref") or r.get("arxiv")
    if found and title:
        r["title_match"] = round(difflib.SequenceMatcher(None, norm(found["title"]), norm(title)).ratio(), 2)
        r["first_author_match"] = norm(first) in [norm(a) for a in found["authors"][:1]] or norm(first) in norm(" ".join(found["authors"]))
    out[key] = r
    time.sleep(0.3)
    print(key, "doi" if doi else "", "arxiv" if ax else "", r.get("title_match"), r.get("error", ""), flush=True)
json.dump(out, open(os.path.join(ROOT, "results", "refcheck.json"), "w"), indent=1, ensure_ascii=False)
