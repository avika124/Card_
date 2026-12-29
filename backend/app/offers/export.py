"""An offer as a Word document or a PDF: the letter, the rates and fees table, the rewards
summary and notices, then an appendix listing every check, its result and its rule.

Until a reviewer approves the offer, every page is marked as a draft.
"""
import io
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Pt, RGBColor

RESULT = {"pass": "Passed", "fail": "Failed", "confirm": "To confirm"}
DISCLAIMER = ("Checked against the federal rules listed in the appendix. State law and the issuer's own policies "
              "are not checked. Decision support for qualified compliance staff, not legal advice.")
_RATE = re.compile(r"(\d+(?:\.\d+)?%(?: to \d+(?:\.\d+)?%)?)")
PURCHASE_RATE_POINTS = 16        # 12 CFR 1026.60(b)(1): the purchase rate in at least 16-point type


def _rows(section: dict) -> list:
    """The table section as rows: ("group", text) | ("parent", text) | ("row", label, text, key)."""
    rows, group, parent = [], None, None
    for block in section["blocks"]:
        if block["group"] != group:
            group, parent = block["group"], None
            rows.append(("group", group))
        if block["parent"] != parent:
            parent = block["parent"]
            if parent:
                rows.append(("parent", parent))
        rows.append(("row", block["label"], block["text"] or "[not entered]", block["key"]))
    return rows


def _footer(meta: dict) -> str:
    return (f"Template {meta['template_version']} · Rules {meta['rules_version']} · Generated {meta['generated']}. "
            + DISCLAIMER)


# ── Word ─────────────────────────────────────────────────────────────────────

def _run(paragraph, text, size=10.5, bold=False, italic=False, color=None):
    run = paragraph.add_run(text)
    run.font.size, run.font.bold, run.font.italic = Pt(size), bold, italic
    run.font.name = "Calibri"
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    return run


def docx(document: dict, checks: list, meta: dict) -> bytes:
    doc = Document()
    for section in doc.sections:
        _run(section.header.paragraphs[0], meta["status_line"], size=9, bold=True,
             color="1F6347" if meta["approved"] else "B42318")
        _run(section.footer.paragraphs[0], _footer(meta), size=7.5, color="666666")

    _run(doc.add_paragraph(), document["name"], size=20, bold=True)
    _run(doc.add_paragraph(), document["issuer"], size=11, color="555555")
    for section in document["sections"]:
        if section["key"] == "table":
            _run(doc.add_paragraph(), "Rates and Fees", size=14, bold=True)
            table = doc.add_table(rows=0, cols=2)
            table.style = "Table Grid"
            for row in _rows(section):
                cells = table.add_row().cells
                if row[0] in ("group", "parent"):
                    merged = cells[0].merge(cells[1])
                    _run(merged.paragraphs[0], row[1], size=11 if row[0] == "group" else 10.5, bold=True)
                    continue
                _run(cells[0].paragraphs[0], row[1], bold=True)
                if row[3] == "t_purchase_apr":
                    for index, part in enumerate(_RATE.split(row[2])):
                        if part:
                            _run(cells[1].paragraphs[0], part, size=PURCHASE_RATE_POINTS if index % 2 else 10.5,
                                 bold=bool(index % 2))
                else:
                    _run(cells[1].paragraphs[0], row[2])
            doc.add_paragraph()
            continue
        if section["key"] in ("rewards", "notices"):
            _run(doc.add_paragraph(), section["title"], size=14, bold=True)
        for block in section["blocks"]:
            if block["text"]:
                _run(doc.add_paragraph(), block["text"], size=15 if block["key"] == "headline" else 10.5,
                     bold=block["key"] == "headline")

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    _run(doc.add_paragraph(), "Appendix: checks", size=14, bold=True)
    counts = meta["summary"]
    _run(doc.add_paragraph(), f"{counts['pass']} passed, {counts['fail']} failed, {counts['confirm']} for a person to "
                              f"confirm.", size=10.5)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, heading in zip(table.rows[0].cells, ("Check", "Result", "Detail", "Rule"), strict=True):
        _run(cell.paragraphs[0], heading, size=9, bold=True)
    for check in checks:
        cells = table.add_row().cells
        for cell, text in zip(cells, (check["label"], RESULT[check["status"]], check["detail"], check["citation"]), strict=True):
            _run(cell.paragraphs[0], text, size=9, bold=text == "Failed")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# ── PDF ──────────────────────────────────────────────────────────────────────

def pdf(document: dict, checks: list, meta: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def style(name, size=10, leading=None, bold=False, color="#1c1b18", after=6):
        return ParagraphStyle(name, fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size,
                              leading=leading or size * 1.35, textColor=colors.HexColor(color), spaceAfter=after)
    body = style("body")
    heading, title = style("heading", 14, bold=True, after=8), style("title", 20, bold=True, after=2)
    cell_bold = style("cell-bold", 10, bold=True, after=0)
    cell = style("cell", 10, after=0)
    grid = [("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#8a877f")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]

    def paragraph(text, look=body):
        return Paragraph(escape(text), look)

    story = [paragraph(document["name"], title), paragraph(document["issuer"], style("issuer", 11, color="#555555", after=14))]
    for section in document["sections"]:
        if section["key"] == "table":
            story.append(paragraph("Rates and Fees", heading))
            data, spans = [], []
            for row in _rows(section):
                if row[0] in ("group", "parent"):
                    spans += [("SPAN", (0, len(data)), (1, len(data))),
                              ("BACKGROUND", (0, len(data)), (1, len(data)),
                               colors.HexColor("#e9e6dc" if row[0] == "group" else "#f5f2ea"))]
                    data.append([paragraph(row[1], cell_bold), ""])
                    continue
                text = escape(row[2])
                if row[3] == "t_purchase_apr":
                    text = _RATE.sub(rf'<font name="Helvetica-Bold" size="{PURCHASE_RATE_POINTS}">\1</font>', text)
                    value = Paragraph(text, style("rate", 10, leading=PURCHASE_RATE_POINTS * 1.3, after=0))
                else:
                    value = Paragraph(text, cell)
                data.append([paragraph(row[1], cell_bold), value])
            story += [Table(data, colWidths=[2.1 * inch, 4.9 * inch], style=TableStyle(grid + spans), repeatRows=0),
                      Spacer(1, 12)]
            continue
        if section["key"] in ("rewards", "notices"):
            story.append(paragraph(section["title"], heading))
        for block in section["blocks"]:
            if block["text"]:
                story.append(paragraph(block["text"], style("headline", 15, bold=True, after=8)
                                       if block["key"] == "headline" else body))

    counts = meta["summary"]
    story += [PageBreak(), paragraph("Appendix: checks", heading),
              paragraph(f"{counts['pass']} passed, {counts['fail']} failed, {counts['confirm']} for a person to confirm.")]
    tiny, tiny_bold = style("tiny", 8, after=0), style("tiny-bold", 8, bold=True, after=0)
    data = [[paragraph(text, tiny_bold) for text in ("Check", "Result", "Detail", "Rule")]]
    for check in checks:
        data.append([paragraph(check["label"], tiny),
                     paragraph(RESULT[check["status"]], tiny_bold if check["status"] == "fail" else tiny),
                     paragraph(check["detail"], tiny), paragraph(check["citation"], tiny)])
    story.append(Table(data, colWidths=[1.7 * inch, 0.75 * inch, 3.0 * inch, 1.55 * inch], repeatRows=1,
                       style=TableStyle(grid + [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9e6dc"))])))

    def furniture(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 9)
        canvas.setFillColor(colors.HexColor("#1f6347" if meta["approved"] else "#b42318"))
        canvas.drawString(0.75 * inch, letter[1] - 0.5 * inch, meta["status_line"])
        canvas.restoreState()
        footer = Paragraph(escape(_footer(meta)), style("footer", 7, color="#666666", after=0))
        _, height = footer.wrap(letter[0] - 1.5 * inch, inch)
        footer.drawOn(canvas, 0.75 * inch, 0.45 * inch)

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch, topMargin=0.85 * inch,
                      bottomMargin=0.9 * inch, title=document["name"], author=document["issuer"]
                      ).build(story, onFirstPage=furniture, onLaterPages=furniture)
    return out.getvalue()
