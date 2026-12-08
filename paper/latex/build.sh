#!/bin/sh
# Build main.pdf from the LaTeX sources (run from paper/latex).
set -e
pdflatex -interaction=nonstopmode main.tex >/dev/null || true
bibtex main >/dev/null
pdflatex -interaction=nonstopmode main.tex >/dev/null || true
pdflatex -interaction=nonstopmode main.tex > build.log || true
grep -E "^!|undefined|Overfull" build.log || true
grep "Output written" build.log
