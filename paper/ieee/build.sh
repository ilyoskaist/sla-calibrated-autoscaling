#!/bin/sh
# Build the IEEE Access version (run from paper/ieee).
set -e
python3 make_sections.py >/dev/null
pdflatex -interaction=nonstopmode main.tex >/dev/null || true
bibtex main >/dev/null || true
pdflatex -interaction=nonstopmode main.tex >/dev/null || true
pdflatex -interaction=nonstopmode main.tex > build.log || true
grep -E "^!|undefined|Overfull" build.log || true
grep "Output written" build.log
