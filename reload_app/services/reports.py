"""Real filtered data exports; no sample substitution or delivery claims."""

from io import BytesIO
from datetime import date
import json
from pathlib import Path
from html import escape
from reload_app.web.context import actor, workspace_id
from reload_app.database.connection import connect
from reload_app.database.activity import record
from .projects import export_csv
from .report_content import build_report

MIMES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "csv": "text/csv",
    "json": "application/json",
}


def report_lines(rows, filters, analysis=None):
    lines = []
    for part in build_report(rows, filters, analysis):
        lines.append(part["title"])
        lines.extend(part["paragraphs"])
        for row in part["rows"]:
            lines.append(
                "; ".join(
                    f"{name}: {str(value).replace(chr(10), ', ')}"
                    for name, value in zip(part["headers"], row)
                )
            )
        lines.append("")
    return lines


def column_ratios(count):
    return {
        5: [0.07, 0.34, 0.16, 0.20, 0.23],
        3: [0.12, 0.58, 0.30],
        4: [0.34, 0.34, 0.16, 0.16],
    }.get(count, [1 / count] * count)


def word_document(parts):
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
    for name, size in [("Normal", 12), ("Title", 18), ("Heading 1", 15)]:
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn("w:" + attr), None)
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            fonts.set(qn("w:" + attr), "Times New Roman")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.line_spacing = 1.1
        style.paragraph_format.space_after = Pt(4)
        if name == "Heading 1":
            style.paragraph_format.space_before = Pt(12)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    for index, part in enumerate(parts):
        doc.add_heading(part["title"], 0 if index == 0 else 1)
        for line_index, line in enumerate(part["paragraphs"]):
            para = doc.add_paragraph(line)
            para.paragraph_format.widow_control = True
            if part["title"].startswith("Рекомендации по заказу"):
                para.paragraph_format.keep_with_next = (
                    line_index < len(part["paragraphs"]) - 1
                )
        if part["rows"]:
            table = doc.add_table(rows=1, cols=len(part["headers"]))
            table.style = "Table Grid"
            table.autofit = False
            ratios = column_ratios(len(part["headers"]))
            for col, (title, ratio) in enumerate(zip(part["headers"], ratios)):
                table.columns[col].width = Inches(6.5 * ratio)
                table.rows[0].cells[col].text = title
            repeat = OxmlElement("w:tblHeader")
            table.rows[0]._tr.get_or_add_trPr().append(repeat)
            for row in part["rows"]:
                cells = table.add_row().cells
                for col, value in enumerate(row):
                    cells[col].text = str(value)
                    cells[col].width = Inches(6.5 * ratios[col])
            for r_index, row in enumerate(table.rows):
                cant = OxmlElement("w:cantSplit")
                row._tr.get_or_add_trPr().append(cant)
                for c_index, cell in enumerate(row.cells):
                    for para in cell.paragraphs:
                        para.paragraph_format.space_after = Pt(4)
                        para.paragraph_format.space_before = Pt(4)
                        for run in para.runs:
                            run.font.name = "Times New Roman"
                            run.font.size = Pt(10.5)
                            run.bold = r_index == 0
                        if c_index == len(row.cells) - 1:
                            para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    if r_index == 0:
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:fill"), "EDEDED")
                        cell._tc.get_or_add_tcPr().append(shade)
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Страница ")
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


def pdf_document(parts):
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        KeepTogether,
    )
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.pagesizes import letter

    font = Path(__file__).resolve().parents[1] / "desktop/assets/Manrope-Regular.ttf"
    if "ManropeReload" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("ManropeReload", str(font)))
    body = ParagraphStyle(
        "body", fontName="ManropeReload", fontSize=10, leading=14, spaceAfter=6
    )
    heading = ParagraphStyle(
        "heading",
        parent=body,
        fontSize=14,
        leading=19,
        spaceBefore=12,
        spaceAfter=8,
        keepWithNext=True,
    )
    title = ParagraphStyle(
        "title", parent=heading, fontSize=18, leading=23, spaceBefore=0
    )
    cell_style = ParagraphStyle(
        "cell", parent=body, fontSize=8.5, leading=12, spaceAfter=0
    )

    def para(text, style=body):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)

    stream = BytesIO()
    story = []
    for index, part in enumerate(parts):
        block = [
            para(part["title"], title if index == 0 else heading),
            *[para(line) for line in part["paragraphs"]],
        ]
        if part["title"].startswith("Рекомендации по заказу"):
            story.append(KeepTogether(block))
        else:
            story.extend(block)
        if part["rows"]:
            data = [[para(v, cell_style) for v in part["headers"]]] + [
                [para(v, cell_style) for v in row] for row in part["rows"]
            ]
            widths = [468 * r for r in column_ratios(len(part["headers"]))]
            table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDEDED")),
                        (
                            "ROWBACKGROUNDS",
                            (0, 1),
                            (-1, -1),
                            [colors.white, colors.HexColor("#FAFAFA")],
                        ),
                        (
                            "LINEBELOW",
                            (0, 0),
                            (-1, -1),
                            0.4,
                            colors.HexColor("#D9D9D9"),
                        ),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("ManropeReload", 8)
        canvas.drawRightString(540, 36, f"Страница {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(
        stream,
        pagesize=letter,
        rightMargin=72,
        leftMargin=72,
        topMargin=54,
        bottomMargin=54,
        title="RELOAD — отчёт по заказам",
        author=(actor.get() or {}).get("name", "RELOAD"),
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()


def generate(format, rows, filters="", analysis=None):
    if format not in MIMES:
        raise ValueError("Выберите формат отчёта.")
    parts = build_report(rows, filters, analysis)
    if format == "csv":
        content = export_csv(rows)
    elif format == "json":
        content = json.dumps(
            {
                "date": str(date.today()),
                "filters": filters,
                "orders": rows,
                "analysis": analysis,
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        ).encode()
    elif format == "docx":
        content = word_document(parts)
    else:
        content = pdf_document(parts)
    with connect() as c:
        record(c, "Экспорт", "Отчёт", detail=f"{format.upper()} · {len(rows)} заказов")
    return content, "RELOAD_report." + format, MIMES[format]


def send_report(delivery_id, recipient, subject, attachment):
    from .mail import send_message, mail_settings
    from .accounts import email_address

    mail_settings()
    email_address(recipient)
    if (
        not isinstance(subject, str)
        or not 1 <= len(subject.strip()) <= 160
        or "\n" in subject
        or "\r" in subject
    ):
        raise ValueError("Тема должна содержать от 1 до 160 символов в одной строке.")
    with connect() as c:
        row = c.execute(
            "INSERT INTO mail_deliveries(id,workspace_id,state) VALUES(%s,%s,'sending') ON CONFLICT(id) DO UPDATE SET state='sending' WHERE mail_deliveries.state='failed' AND mail_deliveries.workspace_id=EXCLUDED.workspace_id RETURNING id",
            (delivery_id, workspace_id()),
        ).fetchone()
        if not row:
            raise ValueError(
                "Эта отправка уже запускалась. Проверьте результат перед созданием новой."
            )
    try:
        send_message(recipient, subject, "Отчёт RELOAD во вложении.", attachment)
    except Exception as error:
        state = "unknown" if getattr(error, "delivery_uncertain", True) else "failed"
        with connect() as c:
            c.execute(
                "UPDATE mail_deliveries SET state=%s WHERE id=%s AND workspace_id=%s",
                (state, delivery_id, workspace_id()),
            )
            record(c, "Ошибка отправки", "Отчёт")
        raise
    with connect() as c:
        c.execute(
            "UPDATE mail_deliveries SET state='sent' WHERE id=%s AND workspace_id=%s",
            (delivery_id, workspace_id()),
        )
        record(
            c,
            "Отправка",
            "Отчёт",
            detail="Почтовый сервер принял письмо; доставка получателю не подтверждена",
        )
