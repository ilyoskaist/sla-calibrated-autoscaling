"""Assemble the Markdown drafts into one review PDF (pandoc -> HTML -> Chromium).

Usage: python paper/build_pdf.py     ->  paper/draft.pdf
This is a reading copy; the submission version will be typeset with the Springer LaTeX template.
"""
import datetime
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = ["abstract.md", "introduction.md", "related_work.md", "methods.md", "results.md", "discussion.md",
         "appendix_a.md", "appendix_b.md", "appendix_c.md"]
TITLE = "Tuning-Free Predictive Autoscaling for Waiting-Time Service Levels in Cloud Clusters"


def clean(text):
    text = re.sub(r"(?ms)^Draft[.,].*?\n\n", "", text)             # drafting notes at the top of a file
    text = re.sub(r"(?m)^---\s*$", "", text)
    text = re.sub(r"(?m)^\*\*(Fig\. \d+)\*\* \(`(\w+)`\)\.",       # figure before its caption
                  lambda m: f"![](figures/{m.group(2)}.png)\n\n**{m.group(1)}.**", text)
    text = re.sub(r"\((TODO[^)]*)\)", r'<span class="todo">(\1)</span>', text)
    text = re.sub(r"(?m)^(TODO:.*(?:\n(?!\n).*)*)", r'<span class="todo">\1</span>', text)
    return text.strip()


def references():
    rows = []
    for line in open(os.path.join(HERE, "references_status.md"), encoding="utf-8"):
        c = [x.strip() for x in line.strip().strip("|").split(" | ")]
        if line.startswith("| ") and len(c) >= 3 and c[0] != "Key" and not c[0].startswith("---"):
            ref = re.sub(r"\s*\[(?:link|HPA|KEDA|AWS|EMR|Dataproc)\]\([^)]*\),?", "", c[1])
            ref = (ref.replace("ҳужжатлари", "documentation").replace(" ва б.", " et al.")
                   .replace("Apache Spark documentation", "Apache Spark documentation"))
            rows.append(f"- **[{c[0]}]** {ref}")
    return "# References\n\nWorking list; every entry is still to be checked against the publisher page.\n\n" + "\n".join(rows)


body = [f"% {TITLE}\n% \n% Draft for internal review, {datetime.date.today():%d %B %Y}"]
for p in PARTS:
    body.append(clean(open(os.path.join(HERE, p), encoding="utf-8").read()))
body.append(references())
md = os.path.join(HERE, "_draft.md")
open(md, "w", encoding="utf-8").write("\n\n".join(body))
css = """
@page { size: A4; margin: 22mm 20mm; }
body { font-family: 'Noto Serif','DejaVu Serif',Georgia,serif; font-size: 10.5pt; line-height: 1.45; color: #191919;
       max-width: none; text-align: justify; hyphens: auto; }
h1 { font-size: 15pt; margin-top: 1.6em; page-break-after: avoid; text-align: left; }
h1.title { font-size: 19pt; text-align: center; margin-top: 0; }
p.author { text-align: center; color: #666; }
h2 { font-size: 12pt; margin-top: 1.3em; page-break-after: avoid; text-align: left; }
img { display: block; max-width: 88%; max-height: 105mm; margin: 1.2em auto 0.3em; }
table { border-collapse: collapse; font-size: 8.3pt; margin: 0.8em auto; text-align: left; page-break-inside: avoid; }
th, td { border-top: 0.5pt solid #c2c2c2; padding: 2.5pt 5pt; vertical-align: top; }
th { border-top: 1pt solid #191919; border-bottom: 1pt solid #191919; }
pre { font-size: 9pt; background: #f4f6f8; padding: 6pt 8pt; white-space: pre-wrap; text-align: left; }
code { font-size: 9pt; }
.todo { background: #fff3c4; }
li { text-align: left; }
"""
open(os.path.join(HERE, "_draft.css"), "w").write(css)
html = os.path.join(HERE, "_draft.html")
subprocess.run(["pandoc", md, "-f", "markdown+pipe_tables-yaml_metadata_block", "-s", "--metadata", "lang=en",
                "-c", "_draft.css", "-o", html], check=True, cwd=HERE)
js = f"""
const {{ chromium }} = require('playwright');
(async () => {{
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://{html}'); await p.waitForLoadState('networkidle');
  await p.pdf({{ path: '{os.path.join(HERE, "draft.pdf")}', format: 'A4', printBackground: true, displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#666"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
    margin: {{ top: '22mm', bottom: '22mm', left: '20mm', right: '20mm' }} }});
  await b.close();
}})();
"""
subprocess.run(["node", "-e", js], check=True, cwd=HERE)
for f in ("_draft.md", "_draft.html", "_draft.css"):
    os.remove(os.path.join(HERE, f))
print("written", os.path.join(HERE, "draft.pdf"))
