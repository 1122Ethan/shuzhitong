"""把 03-实现流程与功能说明（交接版）.md 渲染成 docx（图、表、列表齐全），再转 PDF。"""
import re, sys, os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

SRC = sys.argv[1]
OUT = sys.argv[2]
BASE = os.path.dirname(os.path.abspath(SRC))

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.0)
sec.top_margin = sec.bottom_margin = Cm(2.0)

FONT = "微软雅黑"
st = doc.styles["Normal"]
st.font.name = FONT
st.font.size = Pt(10)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.35

for name, size, color in [("Heading 1", 20, "1F2937"), ("Heading 2", 14, "2F5BEA"), ("Heading 3", 11.5, "374151")]:
    s = doc.styles[name]
    s.font.name = FONT
    s.font.size = Pt(size)
    s.font.bold = True
    s.font.color.rgb = RGBColor.from_string(color)
    s.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    s.paragraph_format.space_before = Pt(12)
    s.paragraph_format.space_after = Pt(6)

def shade(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:fill"), hex_color)
    tcPr.append(el)

def add_inline(paragraph, text, size=None, bold_all=False):
    """处理 **粗体** 与 `代码`"""
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = paragraph.add_run(part[2:-2]); r.bold = True
        elif part.startswith("`") and part.endswith("`"):
            r = paragraph.add_run(part[1:-1]); r.font.name = "Consolas"
            r.font.size = Pt((size or 10) - 1)
            r.font.color.rgb = RGBColor.from_string("B91C1C")
        else:
            r = paragraph.add_run(part)
        if size: r.font.size = Pt(size)
        if bold_all: r.bold = True

lines = open(SRC, encoding="utf-8").read().split("\n")
i = 0
while i < len(lines):
    line = lines[i].rstrip()

    if not line.strip():
        i += 1; continue

    if line.startswith("---"):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single"); bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1"); bottom.set(qn("w:color"), "C7D2FE")
        pbdr.append(bottom); pPr.append(pbdr)
        i += 1; continue

    m = re.match(r"^(#{1,4})\s+(.*)$", line)
    if m:
        level = len(m.group(1))
        text = m.group(2).strip()
        if level == 1:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.bold = True; r.font.size = Pt(22)
            r.font.name = FONT
            r.font.color.rgb = RGBColor.from_string("111827")
            p.paragraph_format.space_after = Pt(10)
        else:
            doc.add_heading(text, level=min(level - 1, 3))
        i += 1; continue

    if line.startswith("!["):
        m = re.match(r"!\[(.*?)\]\((.*?)\)", line)
        if m:
            alt, path = m.group(1), m.group(2)
            img = os.path.join(BASE, path.replace("./", ""))
            if os.path.exists(img):
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(img, width=Cm(16.6))
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = cap.add_run(alt)
                r.font.size = Pt(9); r.italic = True
                r.font.color.rgb = RGBColor.from_string("6B7280")
            else:
                doc.add_paragraph(f"[缺图：{path}]")
        i += 1; continue

    # 表格
    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
            i += 1
        rows = [r for r in rows if not re.match(r"^[\s:\-|]+$", "|".join(r))]
        if rows:
            ncol = max(len(r) for r in rows)
            table = doc.add_table(rows=0, cols=ncol)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, row in enumerate(rows):
                cells = table.add_row().cells
                for ci in range(ncol):
                    txt = row[ci] if ci < len(row) else ""
                    cell = cells[ci]
                    cell.text = ""
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(1)
                    add_inline(p, txt, size=8.5, bold_all=(ri == 0))
                    if ri == 0:
                        shade(cell, "EEF2FF")
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        continue

    if line.startswith(">"):
        text = line.lstrip("> ").strip()
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        r = p.add_run(text)
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor.from_string("6B7280")
        i += 1; continue

    m = re.match(r"^(\d+)\.\s+(.*)$", line)
    if m:
        p = doc.add_paragraph(style="List Number")
        add_inline(p, m.group(2))
        i += 1; continue

    if line.startswith("- "):
        p = doc.add_paragraph(style="List Bullet")
        add_inline(p, line[2:])
        i += 1; continue

    p = doc.add_paragraph()
    add_inline(p, line)
    i += 1

doc.save(OUT)
print("docx saved:", OUT)
