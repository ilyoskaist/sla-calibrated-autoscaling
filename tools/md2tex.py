"""One-off conversion of the Markdown drafts to LaTeX section files for the sn-jnl template.

The output in paper/latex/sections/ is a starting point that is then edited by hand (equations,
theorem environments); after that the .tex files are the source of the manuscript.

Usage: python3 tools/md2tex.py [name ...]     (default: all parts)
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD = os.path.join(ROOT, "paper")
OUT = os.path.join(ROOT, "paper", "latex", "sections")
PARTS = ["introduction", "related_work", "methods", "results", "discussion",
         "appendix_a", "appendix_b", "appendix_c"]

GREEK = {"ε": r"\varepsilon", "η": r"\eta", "α": r"\alpha", "τ": r"\tau", "σ": r"\sigma", "μ": r"\mu",
         "λ": r"\lambda", "ρ": r"\rho", "δ": r"\delta", "β": r"\beta", "γ": r"\gamma", "Σ": r"\Sigma",
         "Δ": r"\Delta", "ℓ": r"\ell"}
MATHSYM = {"±": r"\pm", "≤": r"\le", "≥": r"\ge", "×": r"\times", "·": r"\cdot", "∈": r"\in",
           "→": r"\to", "≡": r"\equiv", "√": r"\sqrt", "⌈": r"\lceil", "⌉": r"\rceil"}
SUP = {"⁻": "-", "¹": "1", "²": "2", "⁴": "4", "⁵": "5", "⁹": "9"}


def math_token(tok):
    """Translate one Unicode math fragment to TeX (without the dollars)."""
    t = tok.replace("−", "-").replace("…", r"\dots ")
    t = re.sub(r"(\w)̂", r"\\hat{\1}", t)
    t = re.sub(r"(\w)̄", r"\\bar{\1}", t)
    t = t.replace("ŷ", r"\hat{y}")
    t = re.sub(r"[⁻¹²⁴⁵⁹]+", lambda m: "^{" + "".join(SUP[c] for c in m.group(0)) + "}", t)
    for k, v in {**GREEK, **MATHSYM}.items():
        t = t.replace(k, v + (" " if v[-1].isalpha() else ""))
    t = re.sub(r"\\hat\{(\\\w+) \}", r"\\hat{\1}", t)
    t = re.sub(r"\\bar\{(\\\w+) \}", r"\\bar{\1}", t)
    return t.strip()


# A "math run": identifiers with sub/superscripts, Greek letters, operators between them.
ATOM = r"(?:[A-Za-zΑ-ωℓ][̂̄]?(?:_\{[^}\s]+\}|_[A-Za-z0-9]+)?(?:\^\{[^}]+\})?[⁻¹²⁴⁵⁹]*|ŷ(?:_\w+)?|[εηατσμλρδβγΣΔℓ][̂̄]?(?:_\{[^}\s]+\}|_[A-Za-z0-9]+)?)"
HAS_MATH = re.compile(r"[εηατσμλρδβγΣΔℓ±≤≥×·∈→≡√⌈⌉̂̄ŷ⁻¹²⁴⁵⁹]|\b[A-Za-z]_[\w{]")


def inline(text):
    """Escape a prose fragment and wrap its mathematical parts in $...$."""
    out = []
    # split code spans, keep them verbatim
    for i, part in enumerate(re.split(r"(`[^`]+`)", text)):
        if i % 2:
            out.append(r"\texttt{" + escape(part[1:-1]) + "}")
            continue
        out.append(prose(part))
    return "".join(out)


def escape(s):
    s = s.replace("\\", r"\textbackslash{}")
    for a, b in [("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("$", r"\$"), ("{", r"\{"), ("}", r"\}"),
                 ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}")]:
        s = s.replace(a, b)
    return s


def prose(s):
    # mark math runs: a run is a maximal span of tokens containing a math character or x_y
    tokens = re.split(r"(\s+)", s)
    res, run = [], []

    def flush():
        if run:
            tail = []
            while run and run[-1].isspace():
                tail.insert(0, run.pop())
            m = "".join(run)
            lead = re.match(r"^[(\[]*", m).group(0)
            trail = re.search(r"[).,;:\]]*$", m).group(0)
            core = m[len(lead):len(m) - len(trail)] if trail else m[len(lead):]
            # keep balanced parentheses inside the math
            while trail.startswith(")") and core.count("(") > core.count(")"):
                core, trail = core + ")", trail[1:]
            while lead.endswith("(") and core.count(")") > core.count("("):
                core, lead = "(" + core, lead[:-1]
            res.append(text_fix(lead) + "$" + math_token(core) + "$" + text_fix(trail) + "".join(tail))
            run.clear()

    for tok in tokens:
        if tok.isspace():
            (run if run else res).append(tok)
            continue
        is_math = bool(HAS_MATH.search(tok)) or (run and re.fullmatch(r"[-+=<>/−]|[(\[]?[0-9.]+[)\],.;:]*|\(?\w\)?", tok) is not None
                                                 and not re.fullmatch(r"[A-Za-z]{2,}[.,;:]?", tok))
        if is_math and tok not in ("—", "–"):
            run.append(tok)
        else:
            if run and re.fullmatch(r"[0-9.]+[,.;:]?", "".join(run).strip()):
                res.append(text_fix("".join(run)))
                run.clear()
            flush()
            res.append(text_fix(tok))
    flush()
    return "".join(res)


def text_fix(s):
    s = escape(s)
    s = s.replace("—", "---").replace("–", "--").replace("…", r"\dots{}").replace("−", "-")
    s = s.replace("’", "'").replace("“", "``").replace("”", "''")
    s = re.sub(r"(\d) \\%", r"\1\\,\\%", s)
    return s


def cites(text):
    def rep(m):
        body = m.group(1)
        if ", " in body and not re.search(r";", body) and re.match(r"[A-Z][\w-]+\d{4}[a-z]?, ", body):
            key, extra = body.split(", ", 1)
            return f"\\cite[{extra}]{{{key}}}"
        keys = [k.strip() for k in body.split(";")]
        keys = sum([[k, "Dataproc-docs"] if k == "EMR-docs" else [k] for k in keys], [])
        return "\\cite{" + ",".join(keys) + "}"
    return re.sub(r"\[((?:[A-Z][\w-]*\d{4}[a-z]?|[A-Za-z]+-docs)(?:[;,][^\]]*)?)\]", rep, text)


def xrefs(text):
    text = re.sub(r"\bSections? (\d+\.\d+|\d+)(?=\b)", lambda m: m.group(0).split()[0] + "~\\ref{sec:" + m.group(1) + "}", text)
    text = re.sub(r"\b(\d+\.\d+) and (\d+\.\d+)\b", lambda m: f"\\ref{{sec:{m.group(1)}}} and \\ref{{sec:{m.group(2)}}}"
                  if "Section" in text else m.group(0), text)
    text = re.sub(r"\bAppendix ([A-C])(?:\.(\d))?", lambda m: "Appendix~\\ref{app:" + m.group(1) + (("." + m.group(2)) if m.group(2) else "") + "}", text)
    text = re.sub(r"\bTables? ([1-6]|[BC]\d)\b", lambda m: m.group(0).split()[0] + "~\\ref{tab:" + m.group(1) + "}", text)
    text = re.sub(r"\bFigs?\. ([1-6])\b", lambda m: m.group(0).split()[0] + "~\\ref{fig:" + m.group(1) + "}", text)
    return text


def protect_refs(s):
    """Swap \\cite / \\ref commands for placeholders so that escaping leaves them alone."""
    store = []

    def keep(m):
        store.append(m.group(0))
        return f"@@{len(store) - 1}@@"
    s = re.sub(r"\\(?:cite|ref)(?:\[[^\]]*\])?\{[^}]*\}|~|\$[^$]+\$", keep, s)
    return s, store


def restore(s, store):
    return re.sub(r"@@(\d+)@@", lambda m: store[int(m.group(1))], s)


def convert_inline(s):
    s = s.replace("*t*\\*", "$t^*$")
    s, store = protect_refs(xrefs(cites(s)))
    # emphasis
    parts = re.split(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)", s)
    out = []
    for p in parts:
        if p.startswith("**"):
            out.append(r"\textbf{" + inline(p[2:-2]) + "}")
        elif p.startswith("*") and len(p) > 2:
            out.append(r"\emph{" + inline(p[1:-1]) + "}")
        else:
            out.append(inline(p))
    s = "".join(out)
    s = re.sub(r"\$(\s*)\$", r"\1", s)          # merge adjacent math runs
    s = re.sub(r"\(TODO[^)]*\)|TODO-check", lambda m: r"\todo{" + m.group(0).strip("()") + "}", s)
    s = restore(s, store)
    s = re.sub(r"\\_(?=\d)", "_", s)
    s = re.sub(r"(\d)\$ \\%", r"\1\\,\\%$", s)
    s = re.sub(r"(\d) \\%", r"\1\\,\\%", s)
    s = re.sub(r"\$[^$]*\$", lambda m: re.sub(r"  +", " ", m.group(0)), s)
    s = re.sub(r"([-\d.]+) \$\\pm ([\d.]+)(\\,\\%)?\$", r"$\1 \\pm \2$\3", s)
    return s


def table(caption, rows, label):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    head, body = cells[0], cells[2:]
    ncol = len(head)
    num = [all(re.match(r"^[−\-+]?[\d.]+|^—$|^–$|^[−\-+]?[\d.]+ ±", r[j]) for r in body if j < len(r)) for j in range(ncol)]
    spec = "@{}" + "".join("r" if n else "l" for n in num) + "@{}"
    lines = [r"\begin{table}[htbp]", r"\caption{" + convert_inline(caption) + "}\\label{tab:" + label + "}",
             r"\footnotesize", r"\begin{tabular}{" + spec + "}", r"\toprule",
             " & ".join(convert_inline(h) for h in head) + r" \\", r"\midrule"]
    for r in body:
        lines.append(" & ".join(convert_inline(c) for c in r) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def convert(name):
    src = open(os.path.join(MD, name + ".md"), encoding="utf-8").read()
    src = re.sub(r"(?ms)^Draft[.,].*?\n\n", "", src)
    src = re.sub(r"(?m)^---\s*$", "", src)
    blocks = re.split(r"\n\s*\n", src.strip())
    out = []
    i = 0
    appendix = name.startswith("appendix")
    while i < len(blocks):
        b = blocks[i].rstrip()
        m = re.match(r"^(#+)\s+(?:Appendix ([A-C])\s+|(\d+(?:\.\d+)?|[A-C]\.\d)\s+)?(.*)$", b)
        if m and "\n" not in b:
            level = len(m.group(1))
            num = m.group(2) or m.group(3)
            cmd = "section" if level == 1 else "subsection" if level == 2 else "subsubsection"
            lab = ("app:" if appendix else "sec:") + (num or re.sub(r"\W+", "-", m.group(4).lower()))
            out.append(f"\\{cmd}{{{convert_inline(m.group(4))}}}\\label{{{lab}}}")
        elif re.match(r"^\*\*Table ([0-9A-C]+)\.?\*\*", b):
            lab = re.match(r"^\*\*Table ([0-9A-C]+)", b).group(1)
            lines = b.split("\n")
            cap = [l for l in lines if not l.startswith("|")]
            rows = [l for l in lines if l.startswith("|")]
            if not rows and i + 1 < len(blocks) and blocks[i + 1].startswith("|"):
                i += 1
                rows = blocks[i].split("\n")
            caption = re.sub(r"^\*\*Table [0-9A-C]+\.?\*\*\s*", "", " ".join(cap))
            out.append(table(caption, rows, lab))
        elif re.match(r"^\*\*Fig\. (\d)\*\* \(`(\w+)`\)\.", b):
            m2 = re.match(r"^\*\*Fig\. (\d)\*\* \(`(\w+)`\)\.\s*(.*)$", b, re.S)
            out.append("\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=\\textwidth]{" + m2.group(2) + "}\n"
                       "\\caption{" + convert_inline(" ".join(m2.group(3).split())) + "}\\label{fig:" + m2.group(1) + "}\n\\end{figure}")
        elif all(l.startswith("    ") or not l.strip() for l in b.split("\n")):
            eqs = [l.strip() for l in b.split("\n") if l.strip()]
            body = []
            for e in eqs:
                n = re.search(r"\s\((\d+)\)\s*$", e)
                core = e[:n.start()] if n else e
                body.append((math_token(core), n.group(1) if n else None))
            if len(body) == 1:
                tex, n = body[0]
                out.append("\\begin{equation" + ("" if n else "*") + "}\n" + tex + (f"\\label{{eq:{n}}}" if n else "") +
                           "\n\\end{equation" + ("" if n else "*") + "}")
            else:
                out.append("\\begin{align}\n" + " \\\\\n".join(t + (f"\\label{{eq:{n}}}" if n else " \\nonumber") for t, n in body) + "\n\\end{align}")
        elif re.match(r"^\s*(?:[-*]|\d+\.)\s", b):
            items = re.split(r"\n(?=\s*(?:[-*]|\d+\.)\s)", b)
            env = "enumerate" if re.match(r"^\s*\d+\.", b) else "itemize"
            out.append(f"\\begin{{{env}}}\n" + "\n".join("\\item " + convert_inline(" ".join(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", it).split()))
                                                         for it in items) + f"\n\\end{{{env}}}")
        elif b.startswith("|"):
            out.append("% TABLE WITHOUT CAPTION\n" + table("", b.split("\n"), "x"))
        else:
            out.append(convert_inline(" ".join(b.split())))
        i += 1
    tex = "\n\n".join(out) + "\n"
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, name + ".tex"), "w", encoding="utf-8").write(
        f"% Converted from paper/{name}.md; edited by hand afterwards.\n\n" + tex)
    print("wrote", name)


if __name__ == "__main__":
    for n in sys.argv[1:] or PARTS:
        convert(n)
