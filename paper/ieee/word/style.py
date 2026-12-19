import sys
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
d = Document(sys.argv[1])
for st in d.styles:
    try:
        f = st.font
    except Exception:
        continue
    if f is None: continue
    f.name = "Times New Roman"
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), "Times New Roman")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rf.get(qn(a)) is not None: del rf.attrib[qn(a)]
for name, size in (("Normal", 10), ("Body Text", 10), ("First Paragraph", 10), ("Compact", 8),
                   ("Heading 1", 11), ("Heading 2", 10), ("Image Caption", 9), ("Table Caption", 9)):
    m = [x for x in d.styles if x.name and x.name.lower() == name.lower()]
    if m:
        st = m[0]; st.font.size = Pt(size)
        if name.startswith("Heading"):
            st.font.bold = True; st.font.color.rgb = None
            st.font.italic = (name == "Heading 2")
# borders for tables
for t in d.tables:
    tblPr = t._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "bottom", "insideH"):
        e = OxmlElement("w:" + side); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "000000")
        b.append(e)
    tblPr.append(b)
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for r in p.runs: r.font.size = Pt(8)
# margins
for s in d.sections:
    s.left_margin = s.right_margin = Pt(54); s.top_margin = s.bottom_margin = Pt(54)
# numbered lists as 1), 2), ... (IEEE style)
from docx.oxml.ns import qn
for lt in d.part.numbering_part.element.iter(qn("w:lvlText")):
    v = lt.get(qn("w:val"))
    if v and v.endswith(".") and v.startswith("%"):
        lt.set(qn("w:val"), v[:-1] + ")")
d.save(sys.argv[2])
