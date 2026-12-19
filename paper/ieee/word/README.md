Word version of the IEEE Access manuscript, derived from the flattened LaTeX file.

1. Build the IEEE version (`../build.sh`) and the single-file .tex with its `main.bbl`.
2. `python3 to_pandoc.py <single.tex> ../main.aux <main.bbl> pd.tex` — resolves section,
   equation, table, figure, theorem and citation numbers from the pdfLaTeX build.
3. `pandoc pd.tex -f latex -t docx --resource-path=.:<figures>:<bio> -o draft.docx`
4. `python3 style.py draft.docx Khujayarov_IEEE_Access.docx` — Times New Roman, table rules, margins.

## Word file in the official IEEE Access Word template

Download `Access_Word_Template.docx` from the IEEE Access author pages, then

    python3 to_pandoc.py <single_file.tex> main.aux main.bbl pd.tex
    pandoc pd.tex -f latex -t docx --resource-path=.:../../figures:../bio -o content.docx
    python3 build_tpl.py Access_Word_Template.docx content.docx Khujayarov_IEEE_Access.docx

`build_tpl.py` keeps the template's first page (logo, DOP/DOI lines, title, authors,
affiliations, abstract, index terms), its styles, running header and footers (with page
fields), and puts the body in two columns with full-width figures and tables.
