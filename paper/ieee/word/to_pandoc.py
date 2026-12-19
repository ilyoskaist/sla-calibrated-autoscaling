"""Turn the flattened IEEE manuscript into LaTeX that pandoc converts well to DOCX.
Numbers of sections, equations, figures, tables, theorems and citations are taken from the
pdfLaTeX build (main.aux), so the Word file uses the same numbering as the PDF."""
import re, sys

src, aux_path, bbl_path, out = sys.argv[1:5]
s = open(src).read()
aux = open(aux_path).read()
labels = {k: re.sub(r"\\mbox\s*\{([^}]*)\}", r"\1", v) for k, v in
          re.findall(r"\\newlabel\{([^}]*)\}\{\{((?:[^{}]|\{[^{}]*\})*)\}", aux)}
cites = dict(re.findall(r"\\bibcite\{([^}]*)\}\{([^}]*)\}", aux))

body = s[s.index(r"\maketitle") + len(r"\maketitle"):s.index(r"\EOD")]

# --- references to labels and citations
body = re.sub(r"\\eqref\{([^}]*)\}", lambda m: "(" + labels[m.group(1)] + ")", body)
body = re.sub(r"\\ref\{([^}]*)\}", lambda m: labels[m.group(1)], body)
def cite(m):
    opt, keys = m.group(1), [k.strip() for k in m.group(2).split(",")]
    nums = [cites[k] for k in keys]
    if opt:
        return "[" + nums[0] + ", " + opt + "]"
    ns = sorted(set(int(n) for n in nums)); out = []; i = 0
    while i < len(ns):                      # compress runs of three or more, as the cite package does
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1: j += 1
        out += ["[%d]–[%d]" % (ns[i], ns[j])] if j - i >= 2 else ["[%d]" % n for n in ns[i:j + 1]]
        i = j + 1
    return ", ".join(out)
body = re.sub(r"\\cite(?:\[([^\]]*)\])?\{([^}]*)\}", cite, body)

# --- headings with their numbers
in_app = [False]
def head(m):
    cmd, title, lab = m.group(1), m.group(2), m.group(3)
    num = labels.get(lab, "")
    if cmd == "section":
        pre = ("APPENDIX " + num + ". ") if lab.startswith("app:") else (num + ". ")
        return "\\section*{" + pre + title + "}"
    return "\\subsection*{" + num.split("-")[-1] + ". " + title + "}"
body = re.sub(r"\\(section|subsection)\{((?:[^{}]|\{[^{}]*\})*)\}\\label\{([^}]*)\}", head, body)
body = body.replace(r"\appendices", "")

# --- equations: number them as in the PDF
eq = [0]
def equation(m):
    eq[0] += 1
    inner = re.sub(r"\\label\{[^}]*\}", "", m.group(1)).strip()
    return "\\[\n" + inner + " \\qquad (" + str(eq[0]) + ")\n\\]"
body = re.sub(r"\\begin\{equation\}(.*?)\\end\{equation\}", equation, body, flags=re.S)
body = re.sub(r"\\begin\{equation\*\}(.*?)\\end\{equation\*\}", r"\\[\1\\]", body, flags=re.S)

# --- theorem-like environments
counters = {}
names = {"theorem": "Theorem", "lemma": "Lemma", "corollary": "Corollary", "remark": "Remark",
         "assumption": "Assumption"}
def thm(m):
    env, opt, rest = m.group(1), m.group(2), m.group(3)
    counters[env] = counters.get(env, 0) + 1
    n = ("A" if env == "assumption" else "") + str(counters[env])
    lab = re.match(r"\s*\\label\{([^}]*)\}", rest)
    if lab:
        assert labels[lab.group(1)] == n, (lab.group(1), labels[lab.group(1)], n)
        rest = rest[lab.end():]
    t = "\\textbf{" + names[env] + " " + n + "}" + (" (" + opt + ")" if opt else "") + "\\textbf{.} "
    style = "\\emph{" if env in ("theorem", "lemma", "corollary") else "{"
    return "\n\n" + t + style + rest.strip() + "}\n\n"
body = re.sub(r"\\begin\{(theorem|lemma|corollary|remark|assumption)\}(?:\[([^\]]*)\])?(.*?)\\end\{\1\}",
              thm, body, flags=re.S)
body = re.sub(r"\\begin\{proof\}(.*?)\\end\{proof\}",
              lambda m: "\n\n\\emph{Proof.} " + m.group(1).strip() + " $\\square$\n\n", body, flags=re.S)

# --- floats
def float_env(m):
    kind, inner = m.group(1), m.group(2)
    lab = re.search(r"\\label\{([^}]*)\}", inner)
    n = labels[lab.group(1)] if lab else ""
    inner = re.sub(r"\\label\{[^}]*\}", "", inner)
    pre = ("Fig. " + n + ". ") if kind == "figure" else ("TABLE " + n + ". ")
    inner = inner.replace("\\caption{", "\\caption{" + pre, 1)
    inner = re.sub(r"\\includegraphics(\[[^\]]*\])?\{([^}]*)\}", r"\\includegraphics{\2.png}", inner)
    if kind == "table":
        # caption first, as its own paragraph, then the table
        cap = re.search(r"\\caption\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", inner)
        inner = inner[:cap.start()] + inner[cap.end():]
        return "\n\n\\textbf{" + cap.group(1).split(". ", 1)[0] + ".} " + cap.group(1).split(". ", 1)[1] + "\n\n" + inner + "\n\n"
    return "\\begin{figure}" + inner + "\\end{figure}"
body = re.sub(r"\\begin\{(figure|table)\*\}(?:\[[^\]]*\])?(.*?)\\end\{\1\*\}", float_env, body, flags=re.S)

def ncols(spec):
    spec = spec.replace("@{}", "")
    spec = re.sub(r">\{[^{}]*\}", "", spec)
    spec = re.sub(r"\*\{(\d+)\}\{([^{}]*(?:\{[^{}]*\})?)\}", lambda m: m.group(2) * int(m.group(1)), spec)
    spec = re.sub(r"p\{[^}]*\}", "l", spec)
    return len(re.findall(r"[lcrX]", spec))
def tab(m):
    return "\\begin{tabular}{" + "l" * ncols(m.group(1)) + "}"
body = re.sub(r"\\begin\{tabularx\}\{\\textwidth\}\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", tab, body)
body = re.sub(r"\\begin\{tabular\}\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", tab, body)
body = body.replace(r"\end{tabularx}", r"\end{tabular}")
for pat in (r"\\addlinespace", r"\\cmidrule(\([^)]*\))?\{[^}]*\}", r"\\footnotesize", r"\\setlength\{\\tabcolsep\}\{[^}]*\}",
            r"\\centering", r"\\noindent"):
    body = re.sub(pat, "", body)

# --- biographies
def bio(m):
    photo, name, text = m.group(1), m.group(2), m.group(3)
    img = re.search(r"\{([a-z_]+)\.jpg\}", photo).group(1)
    return ("\n\n\\begin{figure}\\includegraphics[width=1in]{" + img + ".jpg}\\end{figure}\n\n\\textbf{"
            + name.upper() + "} " + text.strip() + "\n\n")
body = re.sub(r"\\begin\{IEEEbiography\}\[(\{\\includegraphics.*?\})\]\{([^}]*)\}(.*?)\\end\{IEEEbiography\}",
              bio, body, flags=re.S)

# --- bibliography as numbered paragraphs
bbl = open(bbl_path).read()
items = re.findall(r"\\bibitem\{([^}]*)\}(.*?)(?=\\bibitem\{|\\end\{thebibliography\})", bbl, flags=re.S)
refs = []
for i, (key, t) in enumerate(items, 1):
    assert cites[key] == str(i)
    t = re.sub(r"\\BIBentry(ALT|STD)interwordspacing", "", t)
    t = t.replace(r"\newblock", " ")
    t = re.sub(r"\\url\{([^}]*)\}", r"\\url{\1}", t)
    t = re.sub(r"\s+", " ", t).strip()
    refs.append("[" + str(i) + "] " + t)
bib = "\\section*{REFERENCES}\n\n" + "\n\n".join(refs) + "\n\n"
body = re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", lambda m: bib, body, flags=re.S)
body = body.replace("\\hskip 1em plus 0.5em minus 0.4em\\relax", " ")   # IEEEtran bbl spacing

body = re.sub(r"\\multicolumn\{(\d+)\}\{(?:[^{}]|\{\})*\}", r"\\multicolumn{\1}{l}", body)

# --- simple math in tables as plain text (keeps Word table cells readable)
SUP = str.maketrans("0123456789-+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺")
def plain(m):
    t = m.group(1)
    t2 = re.sub(r"10\^\{([^}]*)\}", lambda k: "10" + k.group(1).translate(SUP), t)
    for a, b in ((r"\pm", "±"), (r"\cdot", " · "), (r"\varepsilon", "ε"), (r"\alpha", "α"), (r"\eta", "η"),
                 (r"\le", "≤"), (r"\times", "×"), (r"\hat\sigma", "σ̂"), (r"\tau", "τ"), (r"\mu", "μ"),
                 (r"\lambda", "λ"), (r"\,", " "), (r"{\le}", "≤"), (r"\;", " ")):
        t2 = t2.replace(a, b)
    t2 = t2.replace("{≤}", "≤").replace("{", "").replace("}", "")
    t2 = re.sub(r"(?<![\w.])-(?=\d)", "−", t2)   # minus sign, not hyphen
    t2 = re.sub(r" +", " ", t2).replace(" · ", " · ")
    if "\\" in t2 or "^" in t2 or "_" in t2:
        return m.group(0)
    return t2
def tabfix(m):
    return re.sub(r"\$([^$]*)\$", plain, m.group(0))
body = re.sub(r"\\begin\{tabular\}.*?\\end\{tabular\}", tabfix, body, flags=re.S)
body = re.sub(r"\\textbf\{TABLE [^}]*\}.*?\n\n", tabfix, body, flags=re.S)

# --- align* as one display per line (avoids alignment marks some viewers cannot show)
def split_align(m):
    lines = [l.replace("&", "").strip() for l in re.split(r"\\\\", m.group(1)) if l.strip()]
    return "\n".join("\\[ " + l + " \\]" for l in lines)
body = re.sub(r"\\begin\{align\*\}(.*?)\\end\{align\*\}", split_align, body, flags=re.S)

# --- math that texmath does not parse
for a in (r"\Bigl", r"\Bigr", r"\bigl", r"\bigr"):
    body = body.replace(a, "")
body = body.replace(r"3\,h}", "3 h}").replace(")^+", ")^{+}")
# --- front matter
ab = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", s, flags=re.S).group(1).strip()
kw = re.search(r"\\begin\{keywords\}(.*?)\\end\{keywords\}", s, flags=re.S).group(1).strip()
front = r"""\documentclass{article}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{url}
\begin{document}

\begin{center}
\textbf{Tuning-Free Predictive Autoscaling for Waiting-Time Service Levels in Cloud Clusters}
\end{center}

\begin{center}
ILYOS KHUJAYAROV\textsuperscript{1,2}, SHUKHRAT ISROILOV\textsuperscript{2}, ZAYNIDIN KARSHIYEV\textsuperscript{3}, AND MANNON OCHILOV\textsuperscript{1}
\end{center}

\textsuperscript{1}Department of Robotics and Intelligent Systems, Muhammad al-Khwarizmi Tashkent University of Information Technologies, Tashkent, Uzbekistan

\textsuperscript{2}Department of Computing Systems Engineering, Samarkand State University named after Sharof Rashidov, Samarkand 140104, Uzbekistan

\textsuperscript{3}Department of Artificial Intelligence, Muhammad al-Khwarizmi Tashkent University of Information Technologies, Tashkent, Uzbekistan

Corresponding authors: Ilyos Khujayarov (e-mail: i.khujayorov@tuit.uz), Shukhrat Isroilov (e-mail: sh\_isroilov84@samdu.uz), and Mannon Ochilov (e-mail: ochilov.mannon@tuit.uz).

This work was supported by the Agency for Innovative Development under the Ministry of Higher Education, Science and Innovation of the Republic of Uzbekistan under Grant AL-9224093980.

\textbf{ABSTRACT} """ + ab + r"""

\textbf{INDEX TERMS} """ + kw + "\n\n"
open(out, "w").write(front + body + "\n\\end{document}\n")
print("equations", eq[0], "refs", len(refs), counters)
