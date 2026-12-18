"""Derive the IEEE Access section files from the master sources in ../latex/sections.

The text is maintained once, in ../latex/sections; this script adapts the float environments
to the two-column IEEE layout (every figure and table spans both columns) and writes the
result to ./sections. Run it before building (build.sh does).
"""
import os, re

SRC = os.path.join(os.path.dirname(__file__), "..", "latex", "sections")
DST = os.path.join(os.path.dirname(__file__), "sections")
os.makedirs(DST, exist_ok=True)

for name in sorted(os.listdir(SRC)):
    if not name.endswith(".tex") or name == "abstract.tex":
        continue
    s = open(os.path.join(SRC, name)).read()
    s = re.sub(r"\\begin\{figure\}(\[[^\]]*\])?", r"\\begin{figure*}[!t]", s)
    s = s.replace(r"\end{figure}", r"\end{figure*}")
    s = re.sub(r"\\begin\{table\}(\[[^\]]*\])?", r"\\begin{table*}[!t]", s)
    s = s.replace(r"\end{table}", r"\end{table*}")
    s = s.replace(r"\begin{sidewaystable}", r"\begin{table*}[!t]").replace(r"\end{sidewaystable}", r"\end{table*}")
    s = s.replace(r"{\textheight}", r"{\textwidth}")
    s = re.sub(r"^% Appendix .*\n", "", s, flags=re.M)
    open(os.path.join(DST, name), "w").write(s)
    print("wrote", name)
