"""
report_utils.py
===============
Utility functions for generating PDF and CSV expense reports.

Functions
---------
get_report_data(period, year, month, week)
    Fetch and compute all statistics for the selected period.

generate_pdf(report_data)
    Render a professional PDF report using ReportLab.
    Charts are rendered via matplotlib and embedded as inline images.

generate_csv(report_data)
    Render a CSV export using Python's built-in csv module.
"""

import io
import csv
import datetime
import calendar

import matplotlib
matplotlib.use("Agg")          # non-interactive backend (no GUI)
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, Image as RLImage, KeepTogether,
)
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics import renderPDF

from models import db, Expense

# ─────────────────────────────────────────────────────────────
#  Colour palette  (matches the web-app's dark theme in hex)
# ─────────────────────────────────────────────────────────────

CHART_COLORS = [
    "#58a6ff", "#3fb950", "#d29922", "#f85149",
    "#bc8cff", "#f0883e", "#39c5cf", "#e3b341",
]

PDF_COLORS = {
    "primary":    colors.HexColor("#2563eb"),
    "header_bg":  colors.HexColor("#1e293b"),
    "row_even":   colors.HexColor("#f1f5f9"),
    "row_odd":    colors.white,
    "text_dark":  colors.HexColor("#0f172a"),
    "text_muted": colors.HexColor("#64748b"),
    "accent":     colors.HexColor("#16a34a"),
    "danger":     colors.HexColor("#dc2626"),
    "border":     colors.HexColor("#cbd5e1"),
    "white":      colors.white,
}


# ─────────────────────────────────────────────────────────────
#  1.  Data Fetching
# ─────────────────────────────────────────────────────────────

def get_report_data(period: str, year: int, month: int = None, week: int = None) -> dict:
    """
    Fetch expense records from SQLite for the selected period and compute
    all statistics needed for the report.

    Parameters
    ----------
    period : "weekly" | "monthly" | "yearly"
    year   : int  (e.g. 2026)
    month  : int | None  (1-12, required for monthly)
    week   : int | None  (1-53 ISO week, required for weekly)

    Returns a dict with keys:
        period_label, start_date, end_date,
        expenses (list[Expense]),
        total, count, avg, top_category,
        category_totals (dict)
    """
    today = datetime.date.today()

    if period == "weekly":
        year  = year  or today.isocalendar()[0]
        week  = week  or today.isocalendar()[1]
        # ISO week → Monday … Sunday
        start = datetime.date.fromisocalendar(year, week, 1)
        end   = datetime.date.fromisocalendar(year, week, 7)
        label = f"Week {week:02d}, {year}  ({start.strftime('%d %b')} – {end.strftime('%d %b %Y')})"
        expenses = (
            Expense.query
            .filter(Expense.date >= start, Expense.date <= end)
            .order_by(Expense.date.desc())
            .all()
        )

    elif period == "monthly":
        year  = year  or today.year
        month = month or today.month
        last_day = calendar.monthrange(year, month)[1]
        start = datetime.date(year, month, 1)
        end   = datetime.date(year, month, last_day)
        label = f"{calendar.month_name[month]} {year}"
        expenses = (
            Expense.query
            .filter(
                db.extract("year",  Expense.date) == year,
                db.extract("month", Expense.date) == month,
            )
            .order_by(Expense.date.desc())
            .all()
        )

    else:  # yearly
        year  = year or today.year
        start = datetime.date(year, 1, 1)
        end   = datetime.date(year, 12, 31)
        label = str(year)
        expenses = (
            Expense.query
            .filter(db.extract("year", Expense.date) == year)
            .order_by(Expense.date.desc())
            .all()
        )

    # Compute statistics
    total = sum(e.amount for e in expenses)
    count = len(expenses)
    avg   = (total / count) if count else 0.0

    cat_totals: dict[str, float] = {}
    for e in expenses:
        cat_totals[e.category] = cat_totals.get(e.category, 0.0) + e.amount
    cat_totals = dict(sorted(cat_totals.items(), key=lambda x: -x[1]))

    top_category = max(cat_totals, key=cat_totals.get) if cat_totals else "—"

    return {
        "period":        period,
        "period_label":  label,
        "start_date":    start if period != "yearly" else datetime.date(year, 1, 1),
        "end_date":      end,
        "generated_at":  datetime.datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "expenses":      expenses,
        "total":         round(total, 2),
        "count":         count,
        "avg":           round(avg, 2),
        "top_category":  top_category,
        "category_totals": {k: round(v, 2) for k, v in cat_totals.items()},
    }


# ─────────────────────────────────────────────────────────────
#  2.  Matplotlib chart helpers
# ─────────────────────────────────────────────────────────────

def _pie_chart_bytes(cat_totals: dict) -> bytes | None:
    """Render a pie chart and return it as PNG bytes."""
    if not cat_totals:
        return None

    labels = list(cat_totals.keys())
    values = list(cat_totals.values())
    palette = CHART_COLORS[:len(labels)]

    fig, ax = plt.subplots(figsize=(6, 4), facecolor="white")
    wedges, _, autotexts = ax.pie(
        values,
        labels=None,
        colors=palette,
        autopct="%1.1f%%",
        startangle=140,
        pctdistance=0.78,
        wedgeprops=dict(linewidth=0.7, edgecolor="white"),
    )
    for at in autotexts:
        at.set_fontsize(8)
        at.set_color("white")

    patches = [mpatches.Patch(color=palette[i], label=labels[i]) for i in range(len(labels))]
    ax.legend(handles=patches, loc="center left", bbox_to_anchor=(1.0, 0.5),
              fontsize=8, frameon=False)
    ax.set_title("Category Breakdown", fontsize=11, fontweight="bold", pad=10)
    plt.tight_layout()

    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _bar_chart_bytes(cat_totals: dict) -> bytes | None:
    """Render a horizontal bar chart and return it as PNG bytes."""
    if not cat_totals:
        return None

    labels = list(cat_totals.keys())
    values = list(cat_totals.values())
    palette = CHART_COLORS[:len(labels)]

    fig, ax = plt.subplots(figsize=(6, max(2.5, len(labels) * 0.55)), facecolor="white")
    bars = ax.barh(labels, values, color=palette, edgecolor="white", linewidth=0.5, height=0.6)

    for bar, val in zip(bars, values):
        ax.text(bar.get_width() + max(values) * 0.01, bar.get_y() + bar.get_height() / 2,
                f"Rs {val:,.2f}", va="center", ha="left", fontsize=8, color="#334155")

    ax.set_xlabel("Amount (Rs)", fontsize=9, color="#64748b")
    ax.set_title("Spending by Category", fontsize=11, fontweight="bold")
    ax.invert_yaxis()
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="both", labelsize=8)
    ax.set_facecolor("#fafafa")
    fig.patch.set_facecolor("white")
    plt.tight_layout()

    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────
#  3.  PDF Generation
# ─────────────────────────────────────────────────────────────

def generate_pdf(data: dict) -> bytes:
    """
    Build a professional PDF report using ReportLab.

    Returns the PDF as raw bytes (ready to stream via Flask send_file).
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=1.8 * cm, bottomMargin=2 * cm,
        leftMargin=2 * cm,  rightMargin=2 * cm,
        title=f"Expense Report — {data['period_label']}",
        author="ExpenseTracker",
    )

    # ── Styles ──────────────────────────────────────────────
    base_styles = getSampleStyleSheet()

    h1 = ParagraphStyle("h1", parent=base_styles["Normal"],
                        fontSize=22, leading=26, fontName="Helvetica-Bold",
                        textColor=PDF_COLORS["white"],
                        alignment=TA_CENTER, spaceAfter=4)

    h2 = ParagraphStyle("h2", parent=base_styles["Normal"],
                        fontSize=13, fontName="Helvetica-Bold",
                        textColor=PDF_COLORS["text_dark"],
                        spaceBefore=14, spaceAfter=6)

    body = ParagraphStyle("body", parent=base_styles["Normal"],
                          fontSize=9, fontName="Helvetica",
                          textColor=PDF_COLORS["text_muted"], spaceAfter=4)

    caption = ParagraphStyle("caption", parent=base_styles["Normal"],
                             fontSize=8, fontName="Helvetica",
                             textColor=PDF_COLORS["text_muted"],
                             alignment=TA_CENTER, spaceAfter=8)

    story = []

    # ── Header Banner ────────────────────────────────────────
    header_table = Table(
        [[Paragraph("💸  ExpenseTracker — Expense Report", h1)]],
        colWidths=[doc.width],
    )
    header_table.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (-1, -1), PDF_COLORS["header_bg"]),
        ("ROWPADDING",  (0, 0), (-1, -1), 18),
        ("ROUNDEDCORNERS", [8]),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.4 * cm))

    # Period + generated date line
    period_info = Table([
        [
            Paragraph(f"<b>Period:</b>  {data['period_label']}", body),
            Paragraph(f"<b>Generated:</b>  {data['generated_at']}", body),
        ]
    ], colWidths=[doc.width / 2, doc.width / 2])
    period_info.setStyle(TableStyle([
        ("ALIGN",   (1, 0), (1, 0), "RIGHT"),
        ("VALIGN",  (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(period_info)
    story.append(HRFlowable(width="100%", thickness=1,
                             color=PDF_COLORS["border"], spaceAfter=10))

    # ── Summary Statistics ───────────────────────────────────
    story.append(Paragraph("Summary Statistics", h2))

    stat_style = ParagraphStyle("stat_val", parent=base_styles["Normal"],
                                fontSize=11, fontName="Helvetica-Bold",
                                textColor=PDF_COLORS["text_dark"], alignment=TA_CENTER)
    stat_lbl   = ParagraphStyle("stat_lbl", parent=base_styles["Normal"],
                                fontSize=8, fontName="Helvetica",
                                textColor=PDF_COLORS["text_muted"], alignment=TA_CENTER)

    stat_data = [
        [
            Paragraph(f"Rs {data['total']:,.2f}", stat_style),
            Paragraph(str(data["count"]),          stat_style),
            Paragraph(f"Rs {data['avg']:,.2f}",   stat_style),
            Paragraph(data["top_category"],         stat_style),
        ],
        [
            Paragraph("Total Expenses",       stat_lbl),
            Paragraph("Transactions",         stat_lbl),
            Paragraph("Average per Record",   stat_lbl),
            Paragraph("Highest Category",     stat_lbl),
        ],
    ]
    stat_table = Table(stat_data, colWidths=[doc.width / 4] * 4)
    stat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PDF_COLORS["row_even"]),
        ("ROWPADDING", (0, 0), (-1, -1), 14),
        ("ROUNDEDCORNERS", [6]),
        ("GRID",       (0, 0), (-1, -1), 0.5, PDF_COLORS["border"]),
        ("ALIGN",      (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(stat_table)
    story.append(Spacer(1, 0.5 * cm))

    # ── Category Breakdown Table ─────────────────────────────
    if data["category_totals"]:
        story.append(Paragraph("Category-wise Spending", h2))

        pct_total = data["total"] or 1
        cat_header = ["Category", "Amount (Rs)", "% of Total", "Transactions"]
        cat_rows = [cat_header]

        # Count per category
        cat_counts: dict[str, int] = {}
        for e in data["expenses"]:
            cat_counts[e.category] = cat_counts.get(e.category, 0) + 1

        for cat, amt in data["category_totals"].items():
            pct = amt / pct_total * 100
            cat_rows.append([
                cat,
                f"{amt:,.2f}",
                f"{pct:.1f}%",
                str(cat_counts.get(cat, 0)),
            ])

        # Totals row
        cat_rows.append(["TOTAL", f"{data['total']:,.2f}", "100%", str(data["count"])])

        cat_table = Table(cat_rows, colWidths=[6 * cm, 4 * cm, 3.5 * cm, 3.5 * cm])
        n = len(cat_rows)
        cat_table.setStyle(TableStyle([
            # Header row
            ("BACKGROUND",  (0, 0), (-1, 0), PDF_COLORS["header_bg"]),
            ("TEXTCOLOR",   (0, 0), (-1, 0), PDF_COLORS["white"]),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, 0), 9),
            ("ALIGN",       (0, 0), (-1, 0), "CENTER"),
            # Body rows — alternating
            *[("BACKGROUND", (0, i), (-1, i),
               PDF_COLORS["row_even"] if i % 2 == 0 else PDF_COLORS["row_odd"])
              for i in range(1, n - 1)],
            # Totals row
            ("BACKGROUND",  (0, n - 1), (-1, n - 1), colors.HexColor("#dbeafe")),
            ("FONTNAME",    (0, n - 1), (-1, n - 1), "Helvetica-Bold"),
            # General
            ("FONTSIZE",    (0, 1), (-1, -1), 9),
            ("ROWPADDING",  (0, 0), (-1, -1), 8),
            ("GRID",        (0, 0), (-1, -1), 0.4, PDF_COLORS["border"]),
            ("ALIGN",       (1, 1), (-1, -1), "CENTER"),
            ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(cat_table)
        story.append(Spacer(1, 0.5 * cm))

    # ── Charts ───────────────────────────────────────────────
    pie_bytes = _pie_chart_bytes(data["category_totals"])
    bar_bytes = _bar_chart_bytes(data["category_totals"])

    if pie_bytes and bar_bytes:
        story.append(Paragraph("Visual Analysis", h2))

        pie_img = RLImage(io.BytesIO(pie_bytes), width=8 * cm, height=5.5 * cm)
        bar_img = RLImage(io.BytesIO(bar_bytes), width=8.5 * cm, height=5.5 * cm)

        charts_table = Table(
            [[pie_img, bar_img]],
            colWidths=[doc.width / 2, doc.width / 2],
        )
        charts_table.setStyle(TableStyle([
            ("ALIGN",  (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(charts_table)
        story.append(Paragraph("Fig 1: Category Breakdown (Pie)          Fig 2: Spending by Category (Bar)",
                               caption))
        story.append(Spacer(1, 0.3 * cm))

    # ── Transaction Detail Table ─────────────────────────────
    if data["expenses"]:
        story.append(Paragraph("Transaction Details", h2))

        tx_header = ["Date", "Category", "Amount (Rs)", "Description"]
        tx_rows = [tx_header]
        for e in data["expenses"]:
            tx_rows.append([
                e.date.strftime("%d %b %Y"),
                e.category,
                f"{e.amount:,.2f}",
                (e.description or "")[:50],
            ])

        tx_table = Table(tx_rows, colWidths=[3 * cm, 3.5 * cm, 3.5 * cm, 7 * cm])
        nt = len(tx_rows)
        tx_table.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), PDF_COLORS["header_bg"]),
            ("TEXTCOLOR",   (0, 0), (-1, 0), PDF_COLORS["white"]),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, 0), 9),
            ("ALIGN",       (0, 0), (-1, 0), "CENTER"),
            *[("BACKGROUND", (0, i), (-1, i),
               PDF_COLORS["row_even"] if i % 2 == 0 else PDF_COLORS["row_odd"])
              for i in range(1, nt)],
            ("FONTSIZE",    (0, 1), (-1, -1), 8.5),
            ("ROWPADDING",  (0, 0), (-1, -1), 7),
            ("GRID",        (0, 0), (-1, -1), 0.4, PDF_COLORS["border"]),
            ("ALIGN",       (2, 1), (2, -1), "RIGHT"),
            ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(tx_table)

    # ── Footer note ──────────────────────────────────────────
    story.append(Spacer(1, 0.6 * cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=PDF_COLORS["border"]))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(
        f"This report was automatically generated by ExpenseTracker on {data['generated_at']}. "
        "All amounts are in Indian Rupees (Rs).",
        ParagraphStyle("footer", parent=base_styles["Normal"],
                       fontSize=7.5, fontName="Helvetica",
                       textColor=PDF_COLORS["text_muted"],
                       alignment=TA_CENTER),
    ))

    doc.build(story)
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────
#  4.  CSV Generation
# ─────────────────────────────────────────────────────────────

def generate_csv(data: dict) -> str:
    """
    Build a CSV export.

    Returns a UTF-8 string (ready to stream via Flask make_response).
    Columns: Date, Amount, Category, Description
    Last row: TOTAL summary.
    """
    output = io.StringIO()
    writer = csv.writer(output)

    # Header metadata block
    writer.writerow(["ExpenseTracker — Expense Report"])
    writer.writerow(["Period", data["period_label"]])
    writer.writerow(["Generated", data["generated_at"]])
    writer.writerow([])   # blank separator

    # Column headers
    writer.writerow(["Date", "Amount (Rs)", "Category", "Description"])

    # Data rows
    for e in data["expenses"]:
        writer.writerow([
            e.date.strftime("%Y-%m-%d"),
            f"{e.amount:.2f}",
            e.category,
            e.description or "",
        ])

    # Summary separator + total
    writer.writerow([])
    writer.writerow(["--- Summary ---", "", "", ""])
    writer.writerow(["Total Expenses",   f"{data['total']:.2f}", "", ""])
    writer.writerow(["Total Transactions", str(data["count"]), "", ""])
    writer.writerow(["Average Expense",   f"{data['avg']:.2f}", "", ""])
    writer.writerow(["Highest Category",  data["top_category"], "", ""])

    writer.writerow([])
    writer.writerow(["--- Category Breakdown ---", "", "", ""])
    writer.writerow(["Category", "Total (Rs)", "% of Total", ""])
    for cat, amt in data["category_totals"].items():
        pct = (amt / data["total"] * 100) if data["total"] else 0
        writer.writerow([cat, f"{amt:.2f}", f"{pct:.1f}%", ""])

    return output.getvalue()
