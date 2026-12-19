Word version of the IEEE Access manuscript, derived from the flattened LaTeX file.

1. Build the IEEE version (`../build.sh`) and the single-file .tex with its `main.bbl`.
2. `python3 to_pandoc.py <single.tex> ../main.aux <main.bbl> pd.tex` — resolves section,
   equation, table, figure, theorem and citation numbers from the pdfLaTeX build.
3. `pandoc pd.tex -f latex -t docx --resource-path=.:<figures>:<bio> -o draft.docx`
4. `python3 style.py draft.docx Khujayarov_IEEE_Access.docx` — Times New Roman, table rules, margins.
