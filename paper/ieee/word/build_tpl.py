"""Put the manuscript into the official IEEE Access Word template.

usage: build_tpl.py TEMPLATE.docx CONTENT.docx OUT.docx

CONTENT.docx is the pandoc conversion of the manuscript (to_pandoc.py + pandoc, no style.py).
The template supplies styles, page set-up, the first-page header (logo), running header,
footers and the front-matter paragraphs; the body comes from CONTENT.docx, restyled with the
template's paragraph styles.  Wide tables and figures go into one-column sections, as in the
two-column print layout.
"""
import copy, re, sys, zipfile
from lxml import etree

TPL, CONTENT, OUT = sys.argv[1:4]
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"w": W, "r": R, "wp": WP, "a": A, "m": M}
def q(t):
    p, n = t.split(":"); return "{%s}%s" % (NS[p], n)

zt = zipfile.ZipFile(TPL); zc = zipfile.ZipFile(CONTENT)
files = {n: zt.read(n) for n in zt.namelist()}
tdoc = etree.fromstring(files["word/document.xml"])
cdoc = etree.fromstring(zc.read("word/document.xml"))
tbody = tdoc.find(q("w:body")); cbody = cdoc.find(q("w:body"))

TITLE = "Tuning-Free Predictive Autoscaling for Waiting-Time Service Levels in Cloud Clusters"
RUNHEAD = "Khujayarov et al.: Tuning-Free Predictive Autoscaling"
YEAR = "2026"

def text(el):
    return "".join(t.text or "" for t in el.iter(q("w:t")))
def style(p):
    s = p.find("w:pPr/w:pStyle", NS); return s.get(q("w:val")) if s is not None else ""
def set_style(p, sid):
    ppr = p.find(q("w:pPr"))
    if ppr is None:
        ppr = etree.SubElement(p, q("w:pPr")); p.remove(ppr); p.insert(0, ppr)
    s = ppr.find(q("w:pStyle"))
    if s is None:
        s = etree.SubElement(ppr, q("w:pStyle")); ppr.remove(s); ppr.insert(0, s)
    s.set(q("w:val"), sid); return ppr
def no_numbering(ppr):
    """switch off the list numbering a template style would add"""
    old = ppr.find(q("w:numPr"))
    if old is not None: ppr.remove(old)
    num = etree.Element(q("w:numPr"))
    etree.SubElement(num, q("w:ilvl")).set(q("w:val"), "0")
    etree.SubElement(num, q("w:numId")).set(q("w:val"), "0")
    ppr.insert(1, num)
def run(t, rpr=None):
    r = etree.Element(q("w:r"))
    if rpr is not None: r.append(copy.deepcopy(rpr))
    e = etree.SubElement(r, q("w:t")); e.text = t
    e.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return r
def strip_prefix(p, pattern):
    """remove a leading pattern (e.g. 'Fig. 3. ') from the paragraph text, across runs"""
    full = text(p); m = re.match(pattern, full)
    if not m: return
    n = m.end()
    for t in p.iter(q("w:t")):
        if n <= 0: break
        k = min(n, len(t.text or "")); t.text = (t.text or "")[k:]; n -= k

# ---------------------------------------------------------------- relationships
def rels(xml):
    return {e.get("Id"): e for e in etree.fromstring(xml)}
trels_root = etree.fromstring(files["word/_rels/document.xml.rels"])
crels = rels(zc.read("word/_rels/document.xml.rels"))
rid_map = {}
def import_rel(old):
    if old in rid_map: return rid_map[old]
    e = crels[old]; new = "rIdC%d" % (len(rid_map) + 1)
    tgt = e.get("Target")
    if e.get("TargetMode") != "External":                     # media file: copy into the package
        name = "media/c%d_%s" % (len(rid_map) + 1, tgt.split("/")[-1])
        files["word/" + name] = zc.read("word/" + tgt.lstrip("/").replace("word/", ""))
        tgt = name
    n = etree.SubElement(trels_root, "{%s}Relationship" % PR)
    n.set("Id", new); n.set("Type", e.get("Type")); n.set("Target", tgt)
    if e.get("TargetMode"): n.set("TargetMode", e.get("TargetMode"))
    rid_map[old] = new; return new

# ---------------------------------------------------------------- numbering (pandoc lists)
tnum = etree.fromstring(files["word/numbering.xml"])
cnum = etree.fromstring(zc.read("word/numbering.xml"))
OFF = 500
first_num = tnum.find(q("w:num"))
for an in cnum.findall(q("w:abstractNum")):
    an = copy.deepcopy(an); an.set(q("w:abstractNumId"), str(int(an.get(q("w:abstractNumId"))) + OFF))
    for lt in an.iter(q("w:lvlText")):                         # IEEE style: 1), 2), ...
        v = lt.get(q("w:val"))
        if v and v.startswith("%") and v.endswith("."): lt.set(q("w:val"), v[:-1] + ")")
    first_num.addprevious(an)
for nm in cnum.findall(q("w:num")):
    nm = copy.deepcopy(nm); nm.set(q("w:numId"), str(int(nm.get(q("w:numId"))) + OFF))
    a = nm.find(q("w:abstractNumId")); a.set(q("w:val"), str(int(a.get(q("w:val"))) + OFF))
    tnum.append(nm)
files["word/numbering.xml"] = etree.tostring(tnum, xml_declaration=True, encoding="UTF-8", standalone=True)

# ---------------------------------------------------------------- section properties
tsects = [e for e in tbody.iter(q("w:sectPr"))]
sect_front = tsects[0]                                       # one column, logo header
base2 = copy.deepcopy(tsects[2])                             # two columns, running header
for e in base2.findall(q("w:headerReference")) + base2.findall(q("w:footerReference")):
    base2.remove(e)
def add_ref(sp, kind, typ, rid):
    e = etree.Element(q("w:%sReference" % kind)); e.set(q("w:type"), typ); e.set(q("r:id"), rid)
    sp.insert(0, e)
def sect(cols):
    sp = copy.deepcopy(base2)
    sp.find(q("w:cols")).attrib.clear()
    if cols == 2:
        sp.find(q("w:cols")).set(q("w:num"), "2")
    sp.find(q("w:cols")).set(q("w:space"), "400")
    for kind, typ, rid in (("footer", "even", "rIdFE"), ("footer", "default", "rIdFO"),
                           ("header", "even", "rIdHB"), ("header", "default", "rIdHB")):
        add_ref(sp, kind, typ, rid)
    return sp
def sect_par(cols):
    p = etree.Element(q("w:p")); ppr = etree.SubElement(p, q("w:pPr"))
    sp_ = etree.SubElement(ppr, q("w:spacing")); sp_.set(q("w:before"), "0"); sp_.set(q("w:after"), "0")
    sp_.set(q("w:line"), "20"); sp_.set(q("w:lineRule"), "exact")
    ppr.append(sect(cols)); return p

# headers and footers for the body pages
def part_xml(name): return etree.fromstring(files[name])
hdr = part_xml("word/header2.xml")
ts = list(hdr.iter(q("w:t")))
ts[0].text = RUNHEAD
for t in ts[1:]: t.text = ""
files["word/header_body.xml"] = etree.tostring(hdr, xml_declaration=True, encoding="UTF-8", standalone=True)
files["word/_rels/header_body.xml.rels"] = files["word/_rels/header2.xml.rels"]
def page_field(rpr):
    out = []
    for kind, extra in (("begin", None), (None, " PAGE "), ("separate", None), (None, "1"), ("end", None)):
        r = etree.Element(q("w:r"))
        if rpr is not None: r.append(copy.deepcopy(rpr))
        if kind:
            f = etree.SubElement(r, q("w:fldChar")); f.set(q("w:fldCharType"), kind)
        elif extra.strip() == "PAGE":
            it = etree.SubElement(r, q("w:instrText")); it.text = extra
            it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        else:
            t = etree.SubElement(r, q("w:t")); t.text = extra
        out.append(r)
    return out
def footer_with_page(src, dst):
    f = part_xml(src)
    for t in list(f.iter(q("w:t"))):
        if re.fullmatch(r"[1-9]", (t.text or "").strip()):
            r = t.getparent(); rpr = r.find(q("w:rPr"))
            for new in reversed(page_field(rpr)): r.addnext(new)
            r.remove(t)                                      # keeps a <w:tab/> in the same run
            if not [c for c in r if c.tag != q("w:rPr")]: r.getparent().remove(r)
        elif "VOLUME" in (t.text or ""):
            t.text = t.text.replace("2017", YEAR)
    files[dst] = etree.tostring(f, xml_declaration=True, encoding="UTF-8", standalone=True)
footer_with_page("word/footer1.xml", "word/footer_odd.xml")   # VOLUME ... <tab> page
footer_with_page("word/footer2.xml", "word/footer_even.xml")  # page <tab> VOLUME ...
footer_with_page("word/footer1.xml", "word/footer1.xml")      # first page
HT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
for rid, typ, tgt in (("rIdHB", "header", "header_body.xml"), ("rIdFO", "footer", "footer_odd.xml"),
                      ("rIdFE", "footer", "footer_even.xml")):
    n = etree.SubElement(trels_root, "{%s}Relationship" % PR)
    n.set("Id", rid); n.set("Type", HT + typ); n.set("Target", tgt)
ct = etree.fromstring(files["[Content_Types].xml"])
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
for name, typ in (("header_body.xml", "header"), ("footer_odd.xml", "footer"), ("footer_even.xml", "footer")):
    o = etree.SubElement(ct, "{%s}Override" % CT); o.set("PartName", "/word/" + name)
    o.set("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.%s+xml" % typ)
have = {e.get("Extension").lower() for e in ct if e.tag.endswith("Default")}
for ext, typ in (("png", "image/png"), ("jpg", "image/jpeg"), ("jpeg", "image/jpeg")):
    if ext not in have:
        d = etree.Element("{%s}Default" % CT); d.set("Extension", ext); d.set("ContentType", typ); ct.insert(0, d)
files["[Content_Types].xml"] = etree.tostring(ct, xml_declaration=True, encoding="UTF-8", standalone=True)
st = etree.fromstring(files["word/settings.xml"])
if st.find(q("w:evenAndOddHeaders")) is None:
    e = etree.Element(q("w:evenAndOddHeaders")); anchor = st.find(q("w:defaultTabStop"))
    (anchor.addprevious(e) if anchor is not None else st.insert(0, e))
for e in st.findall(q("w:attachedTemplate")): st.remove(e)
files["word/settings.xml"] = etree.tostring(st, xml_declaration=True, encoding="UTF-8", standalone=True)

# ---------------------------------------------------------------- front matter (template paragraphs)
tps = [e for e in tbody if e.tag in (q("w:p"), q("w:tbl"))]
front = [copy.deepcopy(p) for p in tps[:12]]
cps = list(cbody)
ctext = [text(e) for e in cps]
def find(prefix): return next(i for i, t in enumerate(ctext) if t.startswith(prefix))
abstract_p = cps[find("ABSTRACT")]; keywords = ctext[find("INDEX TERMS")][len("INDEX TERMS"):].strip()
corresp = ctext[find("Corresponding authors")]; funding = ctext[find("This work was supported")]
affil = [ctext[i][1:].strip() for i in range(len(ctext)) if re.match(r"[123]Department", ctext[i])]

def replace_runs(p, runs, keep_first=0):
    old = [r for r in p if r.tag in (q("w:r"), q("w:hyperlink"))]
    for r in old[keep_first:]: p.remove(r)
    for r in runs: p.append(r)
# DOI
ts_ = list(front[1].iter(q("w:t"))); full_ = "".join(t.text or "" for t in ts_)
ts_[0].text = full_.replace("ACCESS.2024.Doi Number", "ACCESS.%s.Doi Number" % YEAR)
for t in ts_[1:]: t.text = ""
# title
replace_runs(front[2], [run(TITLE)])
# authors
sup = etree.fromstring('<w:rPr xmlns:w="%s"><w:vertAlign w:val="superscript"/></w:rPr>' % W)
au = []
for i, (name, mark) in enumerate((("Ilyos Khujayarov", "1,2"), ("Shukhrat Isroilov", "2"),
                                  ("Zaynidin Karshiyev", "3"), ("Mannon Ochilov", "1"))):
    au += [run(("" if i == 0 else (", and " if i == 3 else ", ")) + name), run(mark, sup)]
replace_runs(front[3], au)
# affiliations: template paragraphs 4, 5 (no space) and 6 (last)
for k, p in zip((4, 5, 6), affil):
    rs = [r for r in front[k] if r.tag == q("w:r")]
    supr, txtr = rs[0].find(q("w:rPr")), rs[1].find(q("w:rPr"))
    replace_runs(front[k], [run(str(k - 3), supr), run(p, txtr)])
replace_runs(front[7], [run(corresp)])
replace_runs(front[8], [run(funding)])
# abstract: keep the bold ABSTRACT run and the space, then our text
abs_runs = [copy.deepcopy(r) for r in abstract_p if r.tag in (q("w:r"), q("m:oMath"))]
skip = len("ABSTRACT ")
for r in abs_runs:                                           # drop the leading "ABSTRACT " text
    for t in r.iter(q("w:t")):
        k = min(skip, len(t.text or "")); t.text = (t.text or "")[k:]; skip -= k
abs_runs = [r for r in abs_runs if r.tag == q("m:oMath") or text(r)]
replace_runs(front[9], abs_runs, keep_first=2)
replace_runs(front[10], [run(keywords)], keep_first=2)

# ---------------------------------------------------------------- body
start = next(i for i, e in enumerate(cps) if e.tag == q("w:p") and style(e) == "Heading1")
body = [e for e in cps[start:] if e.tag != q("w:sectPr")]
EMU_IN = 914400
FULL_W, COL_W = int(6.7 * EMU_IN), int(3.3 * EMU_IN)
MAX_H = int(7.0 * EMU_IN)

def fix_rids(el):
    for e in el.iter():
        for att in (q("r:embed"), q("r:id"), q("r:link")):
            v = e.get(att)
            if v and v in crels: e.set(att, import_rel(v))
def size_image(p, width):
    for ext in p.iter(q("wp:extent")):
        cx, cy = int(ext.get("cx")), int(ext.get("cy"))
        w = width; h = int(cy * w / cx)
        if h > MAX_H: h = MAX_H; w = int(cx * h / cy)
        ext.set("cx", str(w)); ext.set("cy", str(h))
        for e2 in p.iter(q("a:ext")):
            if e2.get("cx"): e2.set("cx", str(w)); e2.set("cy", str(h))
def table_cols(tbl):
    row = tbl.find(q("w:tr")); return len(row.findall(q("w:tc"))) if row is not None else 0
FULL_TW = 10040                                              # text width of the page, twips
def set_widths(tbl, total=FULL_TW):
    rows = tbl.findall(q("w:tr")); ncol = len(tbl.find(q("w:tblGrid")).findall(q("w:gridCol")))
    wts = [4] * ncol
    for tr in rows:
        c = 0
        for tc in tr.findall(q("w:tc")):
            span = tc.find("w:tcPr/w:gridSpan", NS); n = int(span.get(q("w:val"))) if span is not None else 1
            if n == 1 and c < ncol:
                t = text(tc); longest = max([len(x) for x in t.split()] + [0])
                wts[c] = max(wts[c], longest + 1, min(len(t), 26))
            c += n
    tot = sum(wts); tw = [int(total * w / tot) for w in wts]
    grid = tbl.find(q("w:tblGrid"))
    for g, w in zip(grid.findall(q("w:gridCol")), tw): g.set(q("w:w"), str(w))
    tp = tbl.find(q("w:tblPr"))
    for e in tp.findall(q("w:tblW")) + tp.findall(q("w:tblLayout")): tp.remove(e)
    e = etree.SubElement(tp, q("w:tblW")); e.set(q("w:w"), str(total)); e.set(q("w:type"), "dxa")
    e = etree.SubElement(tp, q("w:tblLayout")); e.set(q("w:type"), "fixed")
    for tr in rows:
        c = 0
        for tc in tr.findall(q("w:tc")):
            tcp = tc.find(q("w:tcPr"))
            if tcp is None: tcp = etree.Element(q("w:tcPr")); tc.insert(0, tcp)
            span = tcp.find(q("w:gridSpan")); n = int(span.get(q("w:val"))) if span is not None else 1
            for e in tcp.findall(q("w:tcW")): tcp.remove(e)
            e = etree.Element(q("w:tcW")); e.set(q("w:w"), str(sum(tw[c:c + n]))); e.set(q("w:type"), "dxa")
            tcp.insert(0, e); c += n
def style_table(tbl):
    set_widths(tbl)
    tp = tbl.find(q("w:tblPr"))
    for e in tp.findall(q("w:tblStyle")): tp.remove(e)
    b = tp.find(q("w:tblBorders"))
    if b is not None: tp.remove(b)
    b = etree.SubElement(tp, q("w:tblBorders"))
    for side in ("top", "bottom"):
        e = etree.SubElement(b, q("w:" + side)); e.set(q("w:val"), "single"); e.set(q("w:sz"), "8")
        e.set(q("w:space"), "0"); e.set(q("w:color"), "auto")
    rows = tbl.findall(q("w:tr"))
    if rows:                                                 # rule under the header row
        for tc in rows[0].findall(q("w:tc")):
            tcp = tc.find(q("w:tcPr"))
            if tcp is None: tcp = etree.SubElement(tc, q("w:tcPr")); tc.remove(tcp); tc.insert(0, tcp)
            bb = etree.SubElement(tcp, q("w:tcBorders")); e = etree.SubElement(bb, q("w:bottom"))
            e.set(q("w:val"), "single"); e.set(q("w:sz"), "4"); e.set(q("w:space"), "0"); e.set(q("w:color"), "auto")
    for p in tbl.iter(q("w:p")):
        ppr = set_style(p, "PARA")
        sp = etree.SubElement(ppr, q("w:spacing")); sp.set(q("w:before"), "0"); sp.set(q("w:after"), "0")
        ind = etree.SubElement(ppr, q("w:ind")); ind.set(q("w:firstLine"), "0")
        for r in p.iter(q("w:r")):
            rpr = r.find(q("w:rPr"))
            if rpr is None: rpr = etree.Element(q("w:rPr")); r.insert(0, rpr)
            for tag in ("w:sz", "w:szCs"):
                e = etree.SubElement(rpr, q(tag)); e.set(q("w:val"), "15")
    for e in tbl.iter(q("m:oMath")):                        # small math in tables
        pass
def anchor_photo(fig_p, target_p):
    """move the inline photo of fig_p into target_p as a left-floating picture, as in the template"""
    inline = next(fig_p.iter(q("wp:inline")))
    ext = inline.find(q("wp:extent")); cx, cy = int(ext.get("cx")), int(ext.get("cy"))
    w = EMU_IN; h = int(cy * w / cx)
    graphic = copy.deepcopy(inline.find(q("a:graphic")))
    for e2 in graphic.iter(q("a:ext")):
        if e2.get("cx"): e2.set("cx", str(w)); e2.set("cy", str(h))
    xml = ('<wp:anchor xmlns:wp="%s" distT="0" distB="0" distL="0" distR="114300" simplePos="0" '
           'relativeHeight="251660288" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
           '<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="column"><wp:posOffset>0</wp:posOffset>'
           '</wp:positionH><wp:positionV relativeFrom="paragraph"><wp:posOffset>25400</wp:posOffset>'
           '</wp:positionV><wp:extent cx="%d" cy="%d"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
           '<wp:wrapSquare wrapText="bothSides"/><wp:docPr id="%d" name="Photo %d"/>'
           '<wp:cNvGraphicFramePr/></wp:anchor>') % (WP, w, h, 9000 + id(fig_p) % 999, id(fig_p) % 999)
    anc = etree.fromstring(xml); anc.append(graphic)
    r = etree.Element(q("w:r")); d = etree.SubElement(r, q("w:drawing")); d.append(anc)
    ppr = target_p.find(q("w:pPr")); ppr.addnext(r)

out = []
in_refs = in_bios = False
i = 0
while i < len(body):
    e = body[i]
    if e.tag == q("w:tbl"):
        out.append(("tbl", e)); i += 1; continue
    if e.tag != q("w:p"):
        out.append(("other", e)); i += 1; continue
    s, t = style(e), text(e)
    if s == "Heading1":
        ppr = set_style(e, "H1"); no_numbering(ppr)
        for x in e.iter(q("w:t")): x.text = (x.text or "").upper()
        in_refs = t.strip().upper() == "REFERENCES"
        out.append(("p", e)); i += 1; continue
    if s == "Heading2":
        ppr = set_style(e, "H2Cont"); no_numbering(ppr)
        for x in e.iter(q("w:t")): x.text = (x.text or "").upper()
        out.append(("p", e)); i += 1; continue
    if s == "Figure":                                        # author photo: float into the bio
        in_bios = True
        bio = body[i + 1]; ppr = set_style(bio, "AUBios"); anchor_photo(e, bio)
        sp_ = etree.SubElement(ppr, q("w:spacing")); sp_.set(q("w:before"), "360")
        out.append(("p", bio)); i += 2
        while i < len(body) and body[i].tag == q("w:p") and style(body[i]) != "Figure":
            set_style(body[i], "AUBiosNoSpace"); out.append(("p", body[i])); i += 1
        continue
    if in_refs and re.match(r"\[\d+\]", t):
        set_style(e, "References"); strip_prefix(e, r"\[\d+\]\s*"); out.append(("p", e)); i += 1; continue
    if s == "CaptionedFigure":
        set_style(e, "FigureCaption"); out.append(("fig", e)); i += 1; continue
    if s == "ImageCaption":
        set_style(e, "FigCaption"); strip_prefix(e, r"Fig\.\s*\d+\.\s*"); out.append(("cap", e)); i += 1; continue
    if re.match(r"TABLE [A-Z]?\d+\.", t):
        set_style(e, "TableTitle"); out.append(("tcap", e)); i += 1; continue
    has_math = e.find(".//m:oMathPara", NS) is not None
    if has_math and not t.strip():
        ppr = set_style(e, "PARA"); jc = etree.SubElement(ppr, q("w:jc")); jc.set(q("w:val"), "center")
    elif s == "FirstParagraph" or e.find("w:pPr/w:numPr", NS) is not None:
        set_style(e, "PARA")
    else:
        set_style(e, "PARAIndent")
    if e.find(".//m:oMath", NS) is not None:                 # exact 12 pt would clip fractions
        ppr = e.find(q("w:pPr")); sp_ = etree.SubElement(ppr, q("w:spacing"))
        sp_.set(q("w:line"), "240"); sp_.set(q("w:lineRule"), "atLeast")
    np_ = e.find("w:pPr/w:numPr/w:numId", NS)
    if np_ is not None and np_.get(q("w:val")) != "0":
        np_.set(q("w:val"), str(int(np_.get(q("w:val"))) + OFF))
    out.append(("p", e)); i += 1

# group wide blocks (figure + caption, table caption + table) into one-column sections
final = []
k = 0
while k < len(out):
    kind, e = out[k]
    if kind == "fig" and k + 1 < len(out) and out[k + 1][0] == "cap":
        size_image(e, FULL_W)
        final += [sect_par(2), e, out[k + 1][1], sect_par(1)]; k += 2; continue
    if kind == "tcap" and k + 1 < len(out) and out[k + 1][0] == "tbl":
        tbl = out[k + 1][1]; style_table(tbl)
        final += [sect_par(2), e, tbl, sect_par(1)]
        k += 2; continue
    final.append(e); k += 1

for e in final: fix_rids(e)


# ---------------------------------------------------------------- schema order of property elements
ORDER = {
 "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
 "rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath",
 "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription",
 "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark",
}
def reorder(root):
    for tag, order in ORDER.items():
        rank = {n: k for k, n in enumerate(order.split())}
        for el in root.iter(q("w:" + tag)):
            kids = list(el)
            seen = {}
            for k in kids:                                   # keep the last of duplicated elements
                n = etree.QName(k).localname
                if n in seen and n not in ("tabs",): el.remove(seen[n])
                seen[n] = k
            kids = list(el)
            kids.sort(key=lambda k: rank.get(etree.QName(k).localname, 99))
            for k in kids: el.remove(k)
            for k in kids: el.append(k)

# ---------------------------------------------------------------- assemble
for e in list(tbody): tbody.remove(e)
fs = front[11].find(".//w:sectPr", NS)                       # first page: also give even-page parts
for kind, rid in (("footer", "rIdFE"), ("header", "rIdHB")):
    e = etree.Element(q("w:%sReference" % kind)); e.set(q("w:type"), "even"); e.set(q("r:id"), rid)
    last = [c for c in fs if c.tag in (q("w:headerReference"), q("w:footerReference"))]
    fs.insert(0, e)
fs[:] = sorted(fs, key=lambda c: 0 if c.tag == q("w:headerReference") else 1 if c.tag == q("w:footerReference") else 2)
for p in front: tbody.append(p)
for e in final: tbody.append(e)
tbody.append(sect(2))
reorder(tbody)
# the front section keeps the template's first-page header and footer
files["word/document.xml"] = etree.tostring(tdoc, xml_declaration=True, encoding="UTF-8", standalone=True)
docxml = files["word/document.xml"].decode()
for e in list(trels_root):                                    # drop the template's sample media
    t = e.get("Type").rsplit("/", 1)[-1]
    if t in ("image", "oleObject", "hyperlink") and ('"%s"' % e.get("Id")) not in docxml:
        tgt = e.get("Target")
        if e.get("TargetMode") != "External": files.pop("word/" + tgt, None)
        trels_root.remove(e)
files["word/_rels/document.xml.rels"] = etree.tostring(trels_root, xml_declaration=True, encoding="UTF-8", standalone=True)

core = files["docProps/core.xml"].decode()
core = re.sub(r"<dc:title>.*?</dc:title>|<dc:title/>", "<dc:title>%s</dc:title>" % TITLE, core)
core = re.sub(r"<dc:creator>.*?</dc:creator>", "<dc:creator>Ilyos Khujayarov</dc:creator>", core)
core = re.sub(r"<cp:lastModifiedBy>.*?</cp:lastModifiedBy>", "<cp:lastModifiedBy></cp:lastModifiedBy>", core)
import datetime
now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:00Z")
core = re.sub(r"(<dcterms:(?:created|modified)[^>]*>)[^<]*", lambda m: m.group(1) + now, core)
core = re.sub(r"<cp:revision>[^<]*</cp:revision>", "<cp:revision>1</cp:revision>", core)
files["docProps/core.xml"] = core.encode()

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for n in ["[Content_Types].xml"] + [n for n in files if n != "[Content_Types].xml"]:
        z.writestr(n, files[n])
print("ok", len(final), "body elements,", len(rid_map), "relations imported")
