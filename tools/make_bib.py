"""Build paper/latex/refs.bib from paper/references_status.md.

Bibliographic fields come from the verified reference text; full author names come from
Crossref (DOI), the arXiv API (arXiv id) or the MANUAL table below. Network answers are cached in
results/bib_cache.json so that the build is repeatable offline.

Usage: python3 tools/make_bib.py
"""
import json
import os
import re
import time
import urllib.parse
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "paper", "references_status.md")
OUT = os.path.join(ROOT, "paper", "latex", "refs.bib")
CACHE = os.path.join(ROOT, "results", "bib_cache.json")
ACCESSED = "Accessed 8 December 2026"

# Entries without a DOI or arXiv id, and documentation pages (split from grouped rows).
MANUAL = {
    "Nguyen2013": dict(type="inproceedings", author="Nguyen, Hiep and Shen, Zhiming and Gu, Xiaohui and Subbiah, Sethuraman and Wilkes, John"),
    "Venkataraman2016": dict(type="inproceedings", author="Venkataraman, Shivaram and Yang, Zongheng and Franklin, Michael and Recht, Benjamin and Stoica, Ion"),
    "Databricks2018": dict(type="misc", author="Chockalingam, Prakash and Liang, Eric and Das, Tathagata and Stephan, Jean-Yves",
                           howpublished="Databricks blog, 2 May 2018",
                           url="https://www.databricks.com/blog/2018/05/02/introducing-databricks-optimized-auto-scaling.html"),
    "Reiss2011": dict(type="techreport", author="Reiss, Charles and Wilkes, John and Hellerstein, Joseph L.",
                      title="Google cluster-usage traces: format + schema", institution="Google Inc.",
                      year="2011", note="Revised 2014", url="https://github.com/google/cluster-data"),
}
DOCS = {
    "HPA-docs": dict(title="Horizontal Pod Autoscaling", author="{The Kubernetes Authors}", year="2026",
                     howpublished="Kubernetes documentation",
                     url="https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/"),
    "KEDA-docs": dict(title="ScaledObject specification", author="{KEDA Authors}", year="2026",
                      howpublished="KEDA documentation, version 2.18",
                      url="https://keda.sh/docs/2.18/reference/scaledobject-spec/"),
    "AWS-docs": dict(title="Predictive scaling for {Amazon EC2 Auto Scaling}", author="{Amazon Web Services}", year="2026",
                     howpublished="Amazon EC2 Auto Scaling User Guide",
                     url="https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-predictive-scaling.html"),
    "EMR-docs": dict(title="Using managed scaling in {Amazon EMR}", author="{Amazon Web Services}", year="2026",
                     howpublished="Amazon EMR Management Guide",
                     url="https://docs.aws.amazon.com/emr/latest/ManagementGuide/emr-managed-scaling.html"),
    "Dataproc-docs": dict(title="Autoscale {Dataproc} clusters", author="{Google Cloud}", year="2026",
                          howpublished="Dataproc documentation",
                          url="https://docs.cloud.google.com/dataproc/docs/concepts/configuring-clusters/autoscaling"),
    "Spark-docs": dict(title="Job scheduling: dynamic resource allocation", author="{The Apache Software Foundation}",
                       year="2026", howpublished="Apache Spark 3.5 documentation",
                       url="https://spark.apache.org/docs/latest/job-scheduling.html"),
}
CONF = r"NeurIPS|ICML|ICLR|ICRA|NSDI|OSDI|ATC|ICAC|EuroSys|SoCC|ASPLOS|HPCA|ICDE|CLOUD|CNSM|NOMS|IGCC|CCGrid|MASCOTS|CloudCom|IPCCC|WI-IAT"
BOOKTITLE = {
    "NeurIPS 34": "Advances in Neural Information Processing Systems 34 (NeurIPS 2021)",
    "NeurIPS 36": "Advances in Neural Information Processing Systems 36 (NeurIPS 2023)",
    "ICML 2022": "Proceedings of the 39th International Conference on Machine Learning (ICML 2022)",
    "ICML 2023": "Proceedings of the 40th International Conference on Machine Learning (ICML 2023)",
    "ICML 2024": "Proceedings of the 41st International Conference on Machine Learning (ICML 2024)",
    "ICLR 2024": "The Twelfth International Conference on Learning Representations (ICLR 2024)",
    "NSDI '16": "13th USENIX Symposium on Networked Systems Design and Implementation (NSDI 16)",
    "NSDI '24": "21st USENIX Symposium on Networked Systems Design and Implementation (NSDI 24)",
    "OSDI '20": "14th USENIX Symposium on Operating Systems Design and Implementation (OSDI 20)",
    "USENIX ATC '20": "2020 USENIX Annual Technical Conference (USENIX ATC 20)",
    "ICAC '13": "10th International Conference on Autonomic Computing (ICAC 13)",
    "ACM SoCC 2011": "Proceedings of the 2nd ACM Symposium on Cloud Computing (SoCC '11)",
    "ACM SoCC 2022": "Proceedings of the 13th Symposium on Cloud Computing (SoCC '22)",
    "ACM SoCC 2023": "Proceedings of the 2023 ACM Symposium on Cloud Computing (SoCC '23)",
    "ASPLOS '21": "Proceedings of the 26th ACM International Conference on Architectural Support for Programming Languages and Operating Systems (ASPLOS '21)",
    "CCGrid 2013": "13th IEEE/ACM International Symposium on Cluster, Cloud, and Grid Computing (CCGrid 2013)",
    "CNSM 2010": "2010 International Conference on Network and Service Management (CNSM)",
    "EuroSys '12": "Proceedings of the 7th ACM European Conference on Computer Systems (EuroSys '12)",
    "EuroSys 2020": "Proceedings of the Fifteenth European Conference on Computer Systems (EuroSys '20)",
    "HPCA 2025": "2025 IEEE International Symposium on High Performance Computer Architecture (HPCA)",
    "ICDE 2022": "2022 IEEE 38th International Conference on Data Engineering (ICDE)",
    "ICDE 2024": "2024 IEEE 40th International Conference on Data Engineering (ICDE)",
    "ICRA 2024": "2024 IEEE International Conference on Robotics and Automation (ICRA)",
    "IEEE CLOUD 2011": "2011 IEEE 4th International Conference on Cloud Computing (CLOUD)",
    "IEEE CloudCom 2017": "2017 IEEE International Conference on Cloud Computing Technology and Science (CloudCom)",
    "IEEE IPCCC 2021": "2021 IEEE International Performance, Computing, and Communications Conference (IPCCC)",
    "IEEE NOMS 2012": "2012 IEEE Network Operations and Management Symposium (NOMS)",
    "IEEE/WIC WI-IAT 2025": "2025 IEEE/WIC International Conference on Web Intelligence and Intelligent Agent Technology (WI-IAT)",
    "IGCC 2011": "2011 International Green Computing Conference and Workshops (IGCC)",
    "MASCOTS 2020": "28th International Symposium on Modeling, Analysis, and Simulation of Computer and Telecommunication Systems (MASCOTS)",
}
PUBLISHER = {k: "USENIX Association" for k in ("ICAC '13", "NSDI '16", "NSDI '24", "OSDI '20", "USENIX ATC '20")}
JOURNAL = {"J. Grid Computing": "Journal of Grid Computing", "IEEE TCC": "IEEE Transactions on Cloud Computing",
           "IEEE TPDS": "IEEE Transactions on Parallel and Distributed Systems", "ACM TOCS": "ACM Transactions on Computer Systems",
           "FGCS": "Future Generation Computer Systems", "ACM TAAS": "ACM Transactions on Autonomous and Adaptive Systems",
           "PVLDB": "Proceedings of the VLDB Endowment", "POM": "Production and Operations Management",
           "MSOM": "Manufacturing \\& Service Operations Management",
           "ACM TOMPECS": "ACM Transactions on Modeling and Performance Evaluation of Computing Systems",
           "ACM TOIT": "ACM Transactions on Internet Technology", "JMLR": "Journal of Machine Learning Research",
           "TMLR": "Transactions on Machine Learning Research", "IEEE Trans. Signal Processing": "IEEE Transactions on Signal Processing",
           "AAAI": "Proceedings of the AAAI Conference on Artificial Intelligence"}
PROPER = {"Kubernetes", "Google", "Spark", "Apache", "Alibaba", "Lyapunov", "Erlang", "Markov", "Databricks",
          "Amazon", "Microsoft", "SIPP", "PID", "Markovian", "PRedictive", "ReSource",
          "Mt/G/∞", "GI/G/m", "M/G/m/m+r", "M/M/k/setup", "Kubernetes,"}


def cache():
    return json.load(open(CACHE)) if os.path.exists(CACHE) else {}


def get(url, c):
    if url not in c:
        req = urllib.request.Request(url, headers={"User-Agent": "refcheck/1.0 (academic bibliography build)"})
        for attempt in range(6):
            try:
                c[url] = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
                break
            except urllib.error.HTTPError as err:
                if err.code != 429 or attempt == 5:
                    raise
                time.sleep(5 * 2 ** attempt)
        json.dump(c, open(CACHE, "w"), indent=0)
        time.sleep(1.0)
    return c[url]


def crossref_authors(doi, c):
    m = json.loads(get("https://api.crossref.org/works/" + urllib.parse.quote(doi), c))["message"]
    return [f"{a.get('family', '')}, {a.get('given', '')}".strip(", ") if a.get("given") else "{" + a.get("name", a.get("family", "")) + "}"
            for a in m.get("author", [])], m


def arxiv_authors(aid, c):
    x = get("https://export.arxiv.org/api/query?id_list=" + aid, c)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    names = [e.text.strip() for e in ET.fromstring(x).findall("a:entry/a:author/a:name", ns)]
    out = []
    for n in names:
        parts = n.split()
        out.append(f"{parts[-1]}, {' '.join(parts[:-1])}")
    return out


ACCENT = {"\u0301": "'", "\u0300": "`", "\u0302": "^", "\u0303": "~", "\u0308": '"', "\u030c": "v", "\u0327": "c",
          "\u0304": "=", "\u0306": "u", "\u030a": "r"}
SPECIAL = {"ø": "{\\o}", "Ø": "{\\O}", "ł": "{\\l}", "Ł": "{\\L}", "ß": "{\\ss}", "å": "{\\aa}", "æ": "{\\ae}"}


def ascii_tex(s):
    """Replace accented letters by TeX accents so that BibTeX never splits a UTF-8 sequence."""
    import unicodedata
    out = []
    for ch in s:
        if ord(ch) < 128:
            out.append(ch)
        elif ch in SPECIAL:
            out.append(SPECIAL[ch])
        else:
            d = unicodedata.normalize("NFD", ch)
            if len(d) == 2 and d[1] in ACCENT:
                base = "\\i" if d[0] == "i" else d[0]
                out.append("{\\" + ACCENT[d[1]] + (" " if ACCENT[d[1]].isalpha() else "") + base + "}")
            else:
                out.append(ch)
    return "".join(out)


def protect(title):
    words = []
    for w in title.split(" "):
        core = w.strip(":,.()")
        segs = core.split("-")
        if (core in PROPER or any(any(ch.isupper() for ch in g[1:]) or (len(g) > 1 and g.isupper()) for g in segs)
                or re.search(r"\d", core)):
            words.append("{" + w + "}")
        else:
            words.append(w)
    return " ".join(words).replace("&", "\\&").replace("Mt/G/∞", "$M_t/G/\\infty$")


def tex(s):
    return (s.replace("–", "--").replace("—", "---").replace("’", "'").replace("&", "\\&")
            .replace("\\\\&", "\\&"))


def parse(key, ref):
    ref = re.sub(r"\s*\[(?:link|HPA|KEDA|AWS|Meta|EMR|Dataproc)\]\([^)]*\),?", "", ref).strip()
    m = re.match(r"(.+?) \((\d{4})[^)]*\)\. (.+)$", ref)
    if not m:
        raise ValueError(key)
    year, rest = m.group(2), m.group(3)
    doi = re.search(r"DOI (10\.\S+?)[.;]?(?:\s|$)", rest)
    arx = re.search(r"arXiv:(\d{4}\.\d{4,5})", rest)
    venue = re.search(r"\*([^*]+)\*([^.;]*)", rest)
    title = re.split(r"(?<=[.?]) \*|\. (?:arXiv|DOI|Databricks|Technical)", rest)[0]
    title = title.rstrip(".")
    e = dict(year=year, title=title)
    if doi:
        e["doi"] = doi.group(1).rstrip(".")
    if arx:
        e["eprint"], e["archivePrefix"] = arx.group(1), "arXiv"
    if venue:
        v, det = venue.group(1).strip(), venue.group(2).strip().lstrip(",").strip()
        pages = re.search(r"(?:^|[,:]\s*)(\d+)–(\d+)$", det) or re.search(r"(\d+)–(\d+)", det)
        if pages:
            e["pages"] = f"{pages.group(1)}--{pages.group(2)}"
        vol = re.match(r"(\d+)(?:\((\d+)\))?", det)
        art = re.search(r"Art\. (\d+)", det)
        pmlr = re.search(r"PMLR (\d+):(\d+)–(\d+)", det)
        if re.search(CONF, v) or v in BOOKTITLE:
            e["type"] = "inproceedings"
            e["booktitle"] = BOOKTITLE.get(v, v)
            if v in PUBLISHER:
                e["publisher"], e["address"] = PUBLISHER[v], "Berkeley, CA"
            if pmlr:
                e["series"], e["volume"] = "Proceedings of Machine Learning Research", pmlr.group(1)
                e["pages"] = f"{pmlr.group(2)}--{pmlr.group(3)}"
            if art:
                e["note"] = f"Article {art.group(1)}"
        else:
            e["type"] = "article"
            e["journal"] = JOURNAL.get(v, v)
            if vol:
                e["volume"] = vol.group(1)
                if vol.group(2):
                    e["number"] = vol.group(2)
            if art:
                e["pages"] = art.group(1)
            if e["journal"].startswith("Applied Sciences") or e["journal"] == "Electronics":
                e["pages"] = det.split(":")[-1]
    else:
        e["type"] = "misc"
        if arx:
            e["note"] = "Preprint"
    return e


def fmt(key, e):
    t = e.pop("type")
    lines = [f"@{t}{{{key},"]
    for k in ["author", "title", "journal", "booktitle", "series", "volume", "number", "pages", "publisher",
              "address", "institution", "howpublished", "year", "doi", "eprint", "archivePrefix", "url", "note"]:
        if k in e and e[k]:
            v = e[k] if k in ("url", "doi", "eprint") else ascii_tex(tex(e[k]))
            if k == "title" and t != "misc":
                v = protect(v)
            lines.append(f"  {k:<13}= {{{v}}},")
    return "\n".join(lines) + "\n}\n"


def main():
    c = cache()
    out = ["% Generated by tools/make_bib.py from paper/references_status.md. Do not edit by hand.\n"]
    for line in open(SRC, encoding="utf-8"):
        cells = [x.strip() for x in line.strip().strip("|").split(" | ")]
        if not line.startswith("| ") or len(cells) < 3 or cells[0] in ("Key",) or cells[0].startswith("---"):
            continue
        key, ref = cells[0], cells[1]
        if key in DOCS:
            continue
        e = parse(key, ref)
        if key in MANUAL:
            e.update(MANUAL[key])
        elif "doi" in e:
            authors, m = crossref_authors(e["doi"], c)
            e["author"] = " and ".join(authors).replace("Candes, Emmanuel", "Candès, Emmanuel")
        elif "eprint" in e:
            e["author"] = " and ".join(arxiv_authors(e["eprint"], c))
        else:
            raise SystemExit(f"no author source for {key}")
        if e.get("type") == "misc" and "eprint" in e:
            e["url"] = f"https://arxiv.org/abs/{e['eprint']}"
        out.append(fmt(key, e))
    for key, d in DOCS.items():
        e = dict(type="misc", note=ACCESSED, **d)
        out.append(fmt(key, e))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(out))
    json.dump(c, open(CACHE, "w"), indent=0)
    print("wrote", OUT, len(out) - 1, "entries")


if __name__ == "__main__":
    main()
