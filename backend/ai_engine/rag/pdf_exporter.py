from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer
)

from ai_engine.rag.document_loader import BACKEND_DIR
from ai_engine.rag.report_generator import validate_investigation_report


REPORT_DIR = BACKEND_DIR / "storage" / "reports"


def _paragraph_text(value):
    return escape(str(value)).replace("\n", "<br/>")


def _register_report_font():
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    if font_path.exists():
        if "FinSightArial" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(
                TTFont("FinSightArial", str(font_path))
            )
        return "FinSightArial"

    return "Helvetica"


def export_investigation_report(report, output_path=None):
    validate_investigation_report(report)

    if output_path is None:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        output_path = REPORT_DIR / f"investigation_report_{timestamp}.pdf"
    else:
        output_path = Path(output_path)
        if output_path.suffix.lower() != ".pdf":
            raise ValueError("Report output path must use the .pdf extension.")
        output_path.parent.mkdir(parents=True, exist_ok=True)

    font_name = _register_report_font()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="FinSightTitle",
        parent=styles["Title"],
        fontName=font_name,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#15324B"),
        spaceAfter=4 * mm
    ))
    styles.add(ParagraphStyle(
        name="FinSightSection",
        parent=styles["Heading2"],
        fontName=font_name,
        textColor=colors.HexColor("#15324B"),
        spaceBefore=4 * mm,
        spaceAfter=2 * mm
    ))
    styles.add(ParagraphStyle(
        name="FinSightBody",
        parent=styles["BodyText"],
        fontName=font_name,
        leading=14,
        spaceAfter=2 * mm
    ))

    def draw_page_number(canvas, document):
        canvas.saveState()
        canvas.setFont(font_name, 8)
        canvas.drawRightString(
            A4[0] - 18 * mm,
            12 * mm,
            f"Page {document.page}"
        )
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=report["report_title"],
        author="FinSight AI"
    )

    story = [
        Paragraph("FinSight AI", styles["FinSightTitle"]),
        Paragraph("INVESTIGATION REPORT", styles["FinSightTitle"]),
        Paragraph("Investigator Query", styles["FinSightSection"]),
        Paragraph(
            _paragraph_text(report["investigator_query"]),
            styles["FinSightBody"]
        ),
        Paragraph("AI Findings", styles["FinSightSection"]),
        Paragraph(
            _paragraph_text(report["ai_findings"]),
            styles["FinSightBody"]
        ),
        Paragraph("Supporting Evidence", styles["FinSightSection"])
    ]

    sources = report["supporting_sources"]
    if sources:
        for source in sources:
            similarity = source["similarity"]
            story.append(Paragraph(
                _paragraph_text(
                    f"{source['document']} | Page {source['page']} | "
                    f"Similarity: {similarity:.4f}"
                ),
                styles["FinSightBody"]
            ))
    else:
        story.append(Paragraph(
            "No supporting evidence retrieved.",
            styles["FinSightBody"]
        ))

    story.extend([
        Paragraph("Evidence Status", styles["FinSightSection"]),
        Paragraph(
            _paragraph_text(report["evidence_status"]),
            styles["FinSightBody"]
        ),
        Paragraph("Limitations", styles["FinSightSection"]),
        Paragraph(
            _paragraph_text(report["limitations"]),
            styles["FinSightBody"]
        ),
        Spacer(1, 2 * mm),
        Paragraph("Generated At", styles["FinSightSection"]),
        Paragraph(
            _paragraph_text(report["generated_at"]),
            styles["FinSightBody"]
        )
    ])

    document.build(
        story,
        onFirstPage=draw_page_number,
        onLaterPages=draw_page_number
    )
    return output_path
