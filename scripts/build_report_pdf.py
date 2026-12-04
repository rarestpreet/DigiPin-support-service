"""Builds the KIET project report PDF in the same format as docs/digipin/project_report_no_blank_pages.pdf."""
import sys
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, PageBreak,
                                NextPageTemplate, Table, TableStyle, Image, KeepTogether, Flowable,
                                CondPageBreak)
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon

OUT = sys.argv[1]
SCR = sys.argv[2]  # scratchpad dir (logos.png)
SHOT = sys.argv[3]  # screenshot png

F = "/usr/share/fonts/liberation/"
pdfmetrics.registerFont(TTFont("Serif", F + "LiberationSerif-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Serif-B", F + "LiberationSerif-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Serif-I", F + "LiberationSerif-Italic.ttf"))
pdfmetrics.registerFont(TTFont("Serif-BI", F + "LiberationSerif-BoldItalic.ttf"))
pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-B", italic="Serif-I", boldItalic="Serif-BI")
pdfmetrics.registerFont(TTFont("Sans", F + "LiberationSans-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Mono", F + "LiberationMono-Regular.ttf"))

W, H = letter
LM, RM, TM, BM = 1.38 * inch, 0.8 * inch, 1.2 * inch, 1.0 * inch
TEXTW = W - LM - RM

st = {
    "body": ParagraphStyle("body", fontName="Serif", fontSize=12, leading=18, alignment=TA_JUSTIFY, spaceAfter=7),
    "bodyl": ParagraphStyle("bodyl", fontName="Serif", fontSize=12, leading=18, alignment=TA_LEFT, spaceAfter=4),
    "ch": ParagraphStyle("ch", fontName="Serif-B", fontSize=16, leading=22, alignment=TA_CENTER, spaceAfter=6),
    "h1": ParagraphStyle("h1", fontName="Serif-B", fontSize=16, leading=21, spaceBefore=14, spaceAfter=8, keepWithNext=1),
    "h2": ParagraphStyle("h2", fontName="Serif-B", fontSize=13.5, leading=18, spaceBefore=10, spaceAfter=5, keepWithNext=1),
    "pg": ParagraphStyle("pg", fontName="Serif-B", fontSize=16, leading=22, alignment=TA_CENTER, spaceAfter=22),
    "cap": ParagraphStyle("cap", fontName="Serif-B", fontSize=11, leading=14, alignment=TA_CENTER, spaceBefore=4, spaceAfter=10),
    "tcap": ParagraphStyle("tcap", fontName="Serif-B", fontSize=11, leading=14, alignment=TA_LEFT, spaceBefore=8, spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="Serif", fontSize=10.5, leading=13, alignment=TA_LEFT),
    "cellb": ParagraphStyle("cellb", fontName="Serif-B", fontSize=10.5, leading=13, alignment=TA_LEFT),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=8.6, leading=11, alignment=TA_LEFT, leftIndent=6, spaceAfter=6),
    "bul": ParagraphStyle("bul", fontName="Serif", fontSize=12, leading=18, alignment=TA_JUSTIFY, leftIndent=22, bulletIndent=6, spaceAfter=4),
    "toc0": ParagraphStyle("toc0", fontName="Serif", fontSize=12, leading=15),
    "ref": ParagraphStyle("ref", fontName="Serif", fontSize=12, leading=17, alignment=TA_LEFT, spaceAfter=8, leftIndent=20, firstLineIndent=-20),
}


class Reg(Paragraph):
    """Paragraph that records the page label it lands on."""
    def __init__(self, text, style, key):
        super().__init__(text, style)
        self.key = key


class Mark(Flowable):
    def __init__(self, fn):
        super().__init__(); self.fn = fn
    def wrap(self, *a): return (0, 0)
    def draw(self): self.fn()


def roman(n):
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    s = ""
    for v, r in vals:
        while n >= v:
            s += r; n -= v
    return s


class Doc(BaseDocTemplate):
    def __init__(self, fn, pages):
        super().__init__(fn, pagesize=letter, leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM,
                         title="sher-lockin: Project Report", author="Arpit Goswami, Akhilesh Patel, Devansh Agrahari")
        self.pages_in = pages
        self.pages_out = {}
        self.body_first = None
        fr = Frame(LM, BM, TEXTW, H - TM - BM, id="f", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        cfr = Frame(LM, BM, TEXTW, H - TM - BM, id="c")
        self.addPageTemplates([
            PageTemplate("cover", [cfr], onPage=self.draw_cover),
            PageTemplate("front", [fr], onPage=self.draw_front),
            PageTemplate("body", [fr], onPage=self.draw_body),
        ])

    def draw_cover(self, c, d):
        c.saveState(); c.setLineWidth(0.8)
        c.rect(0.9 * inch, 0.95 * inch, W - 1.7 * inch, H - 1.95 * inch)
        c.restoreState()

    def label(self):
        if self.body_first is None:
            return roman(self.page)
        return str(self.page - self.body_first + 1)

    def draw_front(self, c, d):
        c.setFont("Sans", 9); c.drawCentredString(W / 2 + 0.3 * inch, 0.55 * inch, roman(d.page))

    def draw_body(self, c, d):
        if self.body_first is None:
            self.body_first = d.page
        c.setFont("Sans", 9); c.drawCentredString(W / 2 + 0.3 * inch, 0.55 * inch, str(d.page - self.body_first + 1))

    def afterFlowable(self, fl):
        if hasattr(fl, "key"):
            self.pages_out[fl.key] = self.label()


# ---------- helpers ----------
def P(t, s="body"): return Paragraph(t, st[s])
def bullets(items): return [Paragraph(i, st["bul"], bulletText="•") for i in items]
def numbered(items): return [Paragraph(i, st["bul"], bulletText=f"{n}.") for n, i in enumerate(items, 1)]


def table(rows, widths, header=True, align_right=()):
    data = []
    for ri, r in enumerate(rows):
        data.append([Paragraph(str(c), st["cellb"] if (header and ri == 0) else st["cell"]) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    sty = [("GRID", (0, 0), (-1, -1), 0.5, colors.Color(.35, .35, .35)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if header:
        sty.append(("BACKGROUND", (0, 0), (-1, 0), colors.Color(.9, .9, .9)))
    t.setStyle(TableStyle(sty))
    return t


# ---------- drawings ----------
def box(d, x, y, w, h, text, fill=colors.white, size=9.5, bold=False):
    d.add(Rect(x, y, w, h, strokeColor=colors.black, fillColor=fill, strokeWidth=0.8))
    lines = text.split("\n")
    n = len(lines)
    for i, ln in enumerate(lines):
        d.add(String(x + w / 2, y + h / 2 + (n - 1) * 5.2 - i * 11 - 3.3, ln, fontName="Serif-B" if bold else "Serif",
                     fontSize=size, textAnchor="middle"))


def arrow(d, x1, y1, x2, y2):
    d.add(Line(x1, y1, x2, y2, strokeColor=colors.black, strokeWidth=1))
    import math
    a = math.atan2(y2 - y1, x2 - x1); s = 5
    d.add(Polygon([x2, y2, x2 - s * math.cos(a - .4), y2 - s * math.sin(a - .4),
                   x2 - s * math.cos(a + .4), y2 - s * math.sin(a + .4)], fillColor=colors.black, strokeColor=colors.black))


G = colors.Color(.92, .92, .92)


def fig_arch():
    d = Drawing(TEXTW, 250)
    box(d, 0, 175, 105, 42, "Visitor browser\n(demo page)", G)
    box(d, 0, 105, 105, 42, "SDK clients\nPython / TypeScript", G)
    box(d, 135, 40, 190, 190, "", colors.white)
    d.add(String(230, 214, "FastAPI service (one Docker container)", fontName="Serif-B", fontSize=9.5, textAnchor="middle"))
    box(d, 147, 172, 166, 32, "API layer: routes, API key,\nrate limit, error envelope", G, 8.8)
    box(d, 147, 124, 166, 32, "Services: resolve, reverse,\nparse, encode, decode", G, 8.8)
    box(d, 147, 76, 166, 32, "Core: DIGIPIN, address parser,\nPIN locator, formatter", G, 8.8)
    box(d, 147, 48, 166, 20, "Static frontend (HTML/CSS/JS)", G, 8.8)
    box(d, 360, 190, 95, 40, "Nominatim\n(OpenStreetMap)", G)
    box(d, 360, 124, 95, 36, "Geocoder\ninterface", G)
    box(d, 360, 70, 95, 44, "Bundled data:\nPIN directory,\nstates, districts", G, 8.6)
    arrow(d, 105, 196, 147, 188); arrow(d, 105, 126, 147, 175)
    arrow(d, 230, 172, 230, 156); arrow(d, 230, 124, 230, 108)
    arrow(d, 313, 140, 360, 142); arrow(d, 407, 160, 407, 190)
    arrow(d, 360, 92, 313, 92)
    return d


def fig_flow():
    d = Drawing(TEXTW, 150)
    bw, bh = 128, 44
    xs = [0, 163, 326]
    labs1 = ["1. Address text\n(free text)", "2. Locator: PIN, state,\ndistrict, city lookup", "3. Formatter and field\nparser (remainder)"]
    labs2 = ["6. Result: fields, point,\nDIGIPIN, map links", "5. Encode point to\nDIGIPIN (10 characters)", "4. Geocode inside the\nPIN area (Nominatim)"]
    for x, t in zip(xs, labs1): box(d, x, 90, bw, bh, t, G, 9)
    for x, t in zip(xs, labs2): box(d, x, 10, bw, bh, t, G, 9)
    arrow(d, 128, 112, 163, 112); arrow(d, 291, 112, 326, 112)
    arrow(d, 390, 90, 390, 54)
    arrow(d, 326, 32, 291, 32); arrow(d, 163, 32, 128, 32)
    return d


def fig_area():
    d = Drawing(TEXTW, 205)
    box(d, 0, 155, 130, 40, "Parsed address\nwith a PIN code", G)
    box(d, 163, 155, 130, 40, "PIN area: centre, radius,\nDIGIPIN prefix", G, 9)
    box(d, 326, 155, 130, 40, "Search one tier: street,\nlocality, city, then PIN", G, 9)
    box(d, 326, 85, 130, 40, "Result inside\nthe PIN area?", G, 9)
    box(d, 163, 85, 130, 40, "No: try the next,\nless detailed tier", G, 9)
    box(d, 326, 15, 130, 40, "Yes: accept, DIGIPIN\nof the point", G, 9)
    box(d, 0, 15, 293, 40, "No tier left: middle of the PIN area\n(match_level pincode, source pincode_centroid)", G, 9)
    arrow(d, 130, 175, 163, 175); arrow(d, 293, 175, 326, 175)
    arrow(d, 391, 155, 391, 125)
    arrow(d, 326, 105, 293, 105); d.add(String(309, 109, "no", fontName="Serif-I", fontSize=8.5, textAnchor="middle"))
    arrow(d, 391, 85, 391, 55); d.add(String(401, 70, "yes", fontName="Serif-I", fontSize=8.5, textAnchor="start"))
    arrow(d, 228, 85, 228, 55)
    return d


# ---------- content ----------
HEADS = []  # (key, text, level) in order, for TOC / lists
FIGS = []
TABS = []


def head(story, key, text, lvl):
    HEADS.append((key, text, lvl))
    story.append(Reg(text, st["h1" if lvl == 1 else "h2"], key))


def chapter(story, n, title):
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())
    key = f"ch{n}"
    HEADS.append((key, f"CHAPTER {n}   ({title})", 0))
    story.append(Reg(f"CHAPTER {n}", st["ch"], key))
    story.append(Paragraph(title, st["ch"]))
    story.append(Spacer(1, 8))


def fig(story, key, no, caption, flow):
    FIGS.append((key, f"Figure {no}", caption))
    lead = []
    while story and isinstance(story[-1], Reg) and story[-1].style.name in ("h1", "h2"):
        lead.insert(0, story.pop())
    story.append(KeepTogether([*lead, flow, Reg(f"Figure {no}: {caption}", st["cap"], key)]))


def tab(story, key, no, caption, t, keep=None):
    TABS.append((key, f"Table {no}", caption))
    lead = []
    while story and isinstance(story[-1], Reg) and story[-1].style.name in ("h1", "h2"):
        lead.insert(0, story.pop())
    cap = Reg(f"Table {no}: {caption}", st["tcap"], key)
    if keep is None:
        keep = len(t._cellvalues) <= 9
    if keep:
        story.append(KeepTogether([*lead, cap, t, Spacer(1, 8)]))
    else:
        story.append(CondPageBreak(2.3 * inch))
        story.extend([*lead, cap, t, Spacer(1, 8)])


STUDENTS = [("Arpit Goswami", "2300290130048"), ("Akhilesh Patel", "2300290130021"), ("Devansh Agrahari", "2300290130063")]


def sigblock(story, label_style="Serif"):
    rows = []
    def cell(n, r):
        return [Paragraph("Signature", st["bodyl"]), Spacer(1, 4), Paragraph(f"Name: {n}", st["bodyl"]),
                Paragraph(f"Roll No.: {r}", st["bodyl"]), Paragraph("Date: 26/11/2026", st["bodyl"])]
    t = Table([[cell(*STUDENTS[0]), cell(*STUDENTS[2])], [cell(*STUDENTS[1]), ""]], colWidths=[TEXTW / 2] * 2)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(t)


def build_story(pages):
    HEADS.clear(); FIGS.clear(); TABS.clear()
    s = []
    pg = lambda k: pages.get(k, "0")

    # ---- cover ----
    s.append(Spacer(1, 4))
    s.append(Image(SCR + "/logos.png", width=TEXTW - 16, height=(TEXTW - 16) * 400 / 1820))
    s.append(Spacer(1, 12))
    c = lambda t, size, bold=False, after=4: Paragraph(t, ParagraphStyle("x", fontName="Serif-B" if bold else "Serif", fontSize=size, leading=size * 1.25, alignment=TA_CENTER, spaceAfter=after))
    s += [c("Project Report", 16, True, 2), c("on", 11, False, 6), c("SHER-LOCKIN", 22, True, 2), c("an address detective powered by DIGIPIN", 11, False, 6),
          c("submitted as partial fulfilment for the award of", 11, False, 10),
          c("BACHELOR OF TECHNOLOGY", 22, True, 4), c("DEGREE", 20, True, 10),
          c("SESSION 2026-27", 11, False, 6), c("in", 10, False, 6), c("Information Technology", 18, True, 10), c("by", 11, False, 8)]
    for n, r in STUDENTS:
        s.append(Paragraph(f"{n}&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;({r})", ParagraphStyle("st", fontName="Serif", fontSize=12, leading=20, alignment=TA_CENTER)))
    s += [Spacer(1, 14), c("Under the supervision of", 13, True, 4), c("Ms. Kritika", 12, False, 14),
          c("KIET Group of Institutions, Ghaziabad", 18, True, 8), c("Affiliated to", 11, False, 3),
          c("Dr. A.P.J. Abdul Kalam Technical University, Lucknow", 14, True, 2), c("(Formerly UPTU)", 12, False, 2), c("May, 2027", 13, True, 0)]

    # ---- declaration ----
    s += [NextPageTemplate("front"), PageBreak(), Spacer(1, 10), P("DECLARATION", "pg"),
          P("We hereby declare that this submission is our work and that, to the best of our knowledge and belief, it contains no material previously published or written by another person nor material which to a substantial extent has been accepted for the award of any other degree or diploma of the university or other institute of higher learning, except where due acknowledgement has been made in the text."),
          Spacer(1, 24)]
    sigblock(s)

    # ---- certificate ----
    s += [PageBreak(), Spacer(1, 10), P("CERTIFICATE", "pg"),
          P("This is to certify that the project report entitled “<b>SHER-LOCKIN</b>” which is submitted by <b>Arpit Goswami (2300290130048), Akhilesh Patel (2300290130021), and Devansh Agrahari (2300290130063)</b> in partial fulfilment of the requirement for the award of degree <b>B. Tech.</b> in the department of <b>Information Technology</b> of <b>KIET Group of Institutions, Delhi NCR</b> affiliated to <b>Dr. A.P.J. Abdul Kalam Technical University, Lucknow</b> is a record of the candidates own work carried out by them under my supervision. The matter embodied in this report is original and has not been submitted for the award of any other degree."),
          Spacer(1, 60)]
    t = Table([[Paragraph("<b>Ms. Kritika</b>", st["bodyl"]), Paragraph("<b>Dr. Puneet Goswami</b>", st["bodyl"])],
               [Paragraph("<b>(Assistant Professor)</b>", st["bodyl"]), Paragraph("<b>(Dean IT)</b>", st["bodyl"])]],
              colWidths=[TEXTW * .55, TEXTW * .45])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    s += [t, Spacer(1, 26), P("<b>Date:</b> 26/11/2026", "bodyl")]

    # ---- acknowledgement ----
    s += [PageBreak(), Spacer(1, 10), P("ACKNOWLEDGEMENT", "pg"),
          P("It gives us great pleasure to present the report of the B. Tech project undertaken during B. Tech. Final Year. We owe a special gratitude to Ms. Kritika, Department of Information Technology, KIET, Ghaziabad, for the constant support and guidance throughout our work. Sincerity, thoroughness and perseverance have been a constant source of inspiration for us."),
          P("We also take the opportunity to acknowledge the contribution of Dr. Puneet Goswami, Dean of the Department of Information Technology, KIET, Ghaziabad, for the full support and assistance during the development of the project. We also do not like to miss the opportunity to acknowledge the contribution of all the department's faculty members for their kind assistance and cooperation during the development of our project."),
          P("Last but not least, we acknowledge our friends for their contribution to the completion of the project."),
          Spacer(1, 14)]
    sigblock(s)

    # ---- abstract ----
    s += [PageBreak(), Spacer(1, 10), P("ABSTRACT", "pg"),
          P("Addresses in India are mostly free text, for example “Flat 302, near Durga Temple, Sector 62, Noida”. Spellings vary, house numbers and street names are often missing, and a PIN code identifies an area, not a doorstep. For courier and e-commerce companies this causes repeated phone calls, failed deliveries and returns. DIGIPIN, published by the Department of Posts in 2025, is a national grid in which every point of India maps to a 10-character code for a cell of about 3.8 m by 3.8 m. It is computed from latitude and longitude alone, but it needs a coordinate to start from."),
          P("This project builds the missing step: <b>sher-lockin</b>, a stateless web service that turns a messy Indian address into structured fields, a map location and a DIGIPIN, and turns a DIGIPIN back into coordinates, cell bounds and map links. It is written in Python with FastAPI. The DIGIPIN encoder and decoder follow the official specification and were checked against both official examples and against a port of the official reference logic on 11,205 points with no differences. The address parser is rule-based. It first looks up PIN, state, district and city in a bundled India Post PIN directory of 19,299 PIN codes, rewrites the remaining text with commas, and then extracts unit, floor, street, locality and landmark. Geocoding uses OpenStreetMap Nominatim behind an interface, and a result is accepted only if it lies inside the area of the address's PIN code. The service reports how much of the address the map actually matched, and asks for clarification when it cannot tell."),
          P("The service has API-key authentication with per-key rate limits, a demo web page, a Python SDK and a TypeScript SDK. It is packaged as a Docker image and is deployed on the Render free plan using a Render Blueprint. The automated test suite (85 tests passed, 1 expected failure) covers DIGIPIN encoding and decoding, address parsing and the address-to-DIGIPIN conversions with a mock geocoder. On a held-out validation part of a generated address set the parser scored an F1 of 1.00 for city, district, state, PIN code, unit, floor and landmark, 0.95 for street and 0.53 for locality."),
          P("These accuracy figures come from addresses generated by the project team, so they are not a measure of real-world accuracy. A set of real, verified addresses has not been collected yet and is the main item of future work. The report separates what is built and checked from what is only planned.")]

    # ---- TOC ----
    s += [PageBreak(), Spacer(1, 30)]
    toc = [[Paragraph("<b>TABLE OF CONTENTS</b>", ParagraphStyle("t", fontName="Serif-B", fontSize=16, leading=20, alignment=TA_CENTER)), Paragraph("<b>Page No.</b>", ParagraphStyle("t2", fontName="Serif-B", fontSize=11, alignment=TA_CENTER))]]
    t = Table(toc, colWidths=[TEXTW - 60, 60]); t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    s += [t, Spacer(1, 8)]
    def tline(text, label, indent=0, gap=0):
        dots = Paragraph(f'<font name="Serif">{text}</font>', ParagraphStyle("tl", parent=st["toc0"], leftIndent=indent))
        return dots, label
    front_items = [("DECLARATION", "ii"), ("CERTIFICATE", "iii"), ("ACKNOWLEDGEMENTS", "iv"), ("ABSTRACT", "v"),
                   ("LIST OF FIGURES", pg("lof")), ("LIST OF TABLES", pg("lot")), ("LIST OF ABBREVIATIONS", pg("loa"))]
    class DotLine(Flowable):
        def __init__(self, text, label, indent=0, space_before=0):
            super().__init__(); self.text, self.label, self.indent, self.sb = text, label, indent, space_before
        def wrap(self, aw, ah): return (aw, 15 + self.sb)
        def draw(self):
            c = self.canv; y = 3
            c.setFont("Serif", 12)
            c.drawString(self.indent, y, self.text)
            tw = c.stringWidth(self.text, "Serif", 12)
            c.drawCentredString(TEXTW - 20, y, str(self.label))
            dw = c.stringWidth(".", "Serif", 12)
            n = int((TEXTW - 52 - self.indent - tw) / dw)
            c.drawString(self.indent + tw + 3, y, "." * max(n, 3))
    # front items are fixed; the rest comes from HEADS (filled by the first build)
    for text, lab in front_items:
        s.append(DotLine(text, lab))
    s.append(Spacer(1, 8))
    for key, text, lvl in HEADS_FINAL:
        if lvl == 0:
            s.append(DotLine(text, pg(key), 0, 8))
        elif lvl == 1:
            s.append(DotLine(text, pg(key), 0, 0))
        else:
            s.append(DotLine(text, pg(key), 22, 0))
    s.append(Spacer(1, 6)); s.append(DotLine("REFERENCES", pg("refs"), 0, 6)); s.append(DotLine("APPENDIX 1", pg("app1"), 0, 0))

    # ---- list of figures ----
    s += [PageBreak(), Spacer(1, 20), Reg("LIST OF FIGURES", st["pg"], "lof")]
    rows = [["Figure No.", "Description", "Page"]] + [[n.replace("Figure ", ""), cap, pg(k)] for k, n, cap in FIGS_FINAL]
    s.append(table(rows, [70, TEXTW - 130, 60]))
    s += [PageBreak(), Spacer(1, 20), Reg("LIST OF TABLES", st["pg"], "lot")]
    rows = [["Table No.", "Description", "Page"]] + [[n.replace("Table ", ""), cap, pg(k)] for k, n, cap in TABS_FINAL]
    s.append(table(rows, [70, TEXTW - 130, 60]))
    s += [PageBreak(), Spacer(1, 20), Reg("LIST OF ABBREVIATIONS", st["pg"], "loa")]
    abbr = [("API", "Application Programming Interface"), ("CORS", "Cross-Origin Resource Sharing"), ("CSV", "Comma-Separated Values"),
            ("DIGIPIN", "Digital Postal Index Number"), ("F1", "Harmonic mean of precision and recall"), ("GPS", "Global Positioning System"),
            ("HTML", "HyperText Markup Language"), ("HTTP / HTTPS", "Hypertext Transfer Protocol (Secure)"), ("JSON", "JavaScript Object Notation"),
            ("NER", "Named Entity Recognition"), ("OSM", "OpenStreetMap"), ("PIN", "Postal Index Number"),
            ("REST", "Representational State Transfer"), ("RTO", "Return to Origin"), ("SDK", "Software Development Kit"),
            ("TTL", "Time To Live (cache)"), ("UI", "User Interface"), ("WGS84", "World Geodetic System 1984 (EPSG:4326)")]
    s.append(table([["Abbreviation", "Meaning"]] + [list(a) for a in abbr], [120, TEXTW - 120]))

    # =================== CHAPTER 1 ===================
    chapter(s, 1, "INTRODUCTION")
    head(s, "s11", "1.1 Introduction", 1)
    s += [P("Courier, e-commerce and food-delivery companies in India depend on one thing at the last step of a delivery: knowing where the customer actually is. Customers type addresses in free text, in mixed English and Hindi, with spellings and word orders that differ from person to person. Landmarks such as “near the temple” replace street names, house numbers are missing, and the six-digit PIN code covers a whole area rather than one building. A delivery agent who cannot find the place calls the customer, loses time, and sometimes the parcel is returned to the sender."),
          P("India Post introduced <b>DIGIPIN</b> (Digital Postal Index Number) in 2025 to give every place in the country a short, permanent, shareable code. The code is computed from latitude and longitude, needs no database and works offline. It does not solve the first problem, however. DIGIPIN encodes a coordinate it is given. Something must first turn the customer's text into a trustworthy coordinate, and say honestly how sure it is."),
          P("<b>sher-lockin</b> is the project that does this. It is a web service with a public API, a demo website and two client libraries, so that a courier or e-commerce application can send an address and receive structured fields, a map point and a DIGIPIN.")]
    head(s, "s12", "1.2 Project Description", 1)
    s += [P("The system is one FastAPI application written in Python. It offers these functions:"),
          *bullets(["<b>Address to DIGIPIN.</b> Free text goes in. The response has the parsed fields (unit, floor, street, locality, landmark, city, district, state, PIN code), each with a confidence and a source, the coordinates, the DIGIPIN, map links, and a <i>match level</i> that states how much of the address the map matched.",
                    "<b>DIGIPIN to location.</b> Any DIGIPIN is decoded to the cell centre, the cell bounds and ready-made strings: <font name='Mono'>lat,lng</font>, a <font name='Mono'>geo:</font> link, and Google Maps and OpenStreetMap URLs.",
                    "<b>DIGIPIN prefixes.</b> The square covered by a shorter code, and a comparison of two codes (common prefix and distance).",
                    "<b>Address clarification.</b> When the address cannot be placed with confidence, the service returns the reasons, the words it could not match and alternative candidate places.",
                    "<b>Reverse lookup.</b> A DIGIPIN is turned into a nearby address as a hint.",
                    "<b>Access control.</b> Callers authenticate with an <font name='Mono'>X-API-Key</font> header. Each key has its own request limit per minute, and raw keys and address text are kept out of the logs.",
                    "<b>Demo website and SDKs.</b> A static page, served by the same process, lets a visitor try the API. Python and TypeScript clients wrap the same routes."]),
          P("The service is stateless and has no database. Reference data (states, districts and the India Post PIN directory) is bundled as read-only files. The DIGIPIN algorithm is implemented from the official technical specification (Department of Posts, March 2025). The report states, for each claim, whether it was measured, and which features are still only planned.")]
    head(s, "s13", "1.3 Objectives", 1)
    s += numbered(["Implement the official DIGIPIN encoder and decoder and verify them against the official examples and reference logic.",
                   "Build a parser that splits an Indian address into fields and reports a confidence for each field.",
                   "Turn an address into a coordinate and a DIGIPIN, and report honestly how much of the address was matched.",
                   "Expose the functions as a secured REST API with a demo page and client libraries.",
                   "Deploy the service on a public HTTPS address, configured only through environment variables.",
                   "Measure parser accuracy per field and state clearly what the numbers do and do not show."])

    # =================== CHAPTER 2 ===================
    chapter(s, 2, "LITERATURE REVIEW")
    head(s, "s21", "2.1 Addressing in India and the Last-Mile Problem", 1)
    s += [P("Postal addresses in India are written for people who know the neighbourhood. They combine a house or flat number, a building name, a locality, a landmark, a city and a PIN code, in no fixed order. The PIN code was designed for sorting mail to a delivery post office, so one PIN code can cover many square kilometres. In new layouts, villages and informal settlements, formal street addressing is often absent. For a courier this appears as wrong turns, phone calls to the customer and failed attempts that end as return-to-origin (RTO) shipments, which raise cost."),
          P("Two sub-problems are mixed in the ordinary courier workflow. The first is <i>address understanding</i>: deciding which words are the city, the locality or the landmark. The second is <i>location</i>: deciding where on the map the address is. A third, vertical part (floor, wing, unit) cannot be read from a GPS point at all, and in practice is settled by phone.")]
    head(s, "s22", "2.2 DIGIPIN", 1)
    s += [P("DIGIPIN was developed by the Department of Posts with IIT Hyderabad and the National Remote Sensing Centre (ISRO), and is open source. It is the base layer of the wider DHRUVA digital-address initiative. The key facts, from the official technical document, are:"),
          *bullets(["India is covered by a fixed bounding box: latitude 2.5 to 38.5 N and longitude 63.5 to 99.5 E (EPSG:4326, WGS84), which includes the maritime economic zone.",
                    "The box is divided 4 x 4 into 16 regions. The region holding the point is chosen and one symbol of a 16-symbol alphabet is written. The alphabet is <font name='Mono'>2 3 4 5 6 7 8 9 C F J K L M P T</font>.",
                    "This is repeated for 10 levels, giving 16<super>10</super> cells. A level-10 cell is about 3.8 m by 3.8 m; six characters cover about 1 km and eight characters about 60 m.",
                    "The code is shown as <font name='Mono'>39J-49L-L8T4</font> but stored as 10 continuous characters. The official example, Dak Bhawan at 28.622788 N, 77.213033 E, gives <font name='Mono'>39J49LL8T4</font>.",
                    "A point exactly on a grid line belongs to the east or north neighbour, except at the 38.5 N and 99.5 E outer edges. Decoding returns the cell centre."]),
          P("DIGIPIN is a location code, not an address. It does not know the building, floor or entrance, and its quality depends on the coordinate supplied. Both limits are reflected in this project: the service never claims a floor from a coordinate, and it reports the match level of every geocode.")]
    head(s, "s23", "2.3 Geocoding and OpenStreetMap", 1)
    s += [P("Geocoding turns an address into coordinates. This project uses Nominatim, the search service of OpenStreetMap. It is free and open, but the public server allows about one request per second and is meant for light use, and OpenStreetMap coverage in India is often only at city or locality level. A geocoder may therefore return the right city but not the right street, or a place with the same name in another state. The service handles this in three ways: it limits its own request rate and caches results, it checks that a result lies inside the PIN code's area, and it returns a <i>match level</i> instead of presenting a city centre as a doorstep.")]
    head(s, "s24", "2.4 Rule-Based and Learned Address Parsing", 1)
    s += [P("Address parsing assigns each part of the text to a field. Published work on Indian addresses often uses named-entity-recognition models trained on labelled data. Such models need many labelled real addresses, which this project does not have yet. A rule-based parser is transparent, easy to test and explainable, but misses unusual phrasing and spellings. The project therefore starts with rules and a lookup of official place names, and defines the formatter as a replaceable component so that a learned model can be added later without changing the rest of the pipeline.")]
    head(s, "s25", "2.5 Identified Gap", 1)
    s += [P("DIGIPIN gives a code for a coordinate. Geocoders give a coordinate for an address. Neither tells the application how far to trust the result, and neither separates the fields of a messy address. The project connects the two and adds the missing honesty: a per-field confidence, a match level, an area check using the PIN code, and a clarification response. It is an academic prototype and does not claim to replace commercial address-intelligence products.")]

    # =================== CHAPTER 3 ===================
    chapter(s, 3, "PROPOSED METHODOLOGY")
    head(s, "s31", "3.1 Development Methodology", 1)
    s += [P("Work was done in small steps, each checked before the next began. A task was recorded as done only with evidence next to it (a test count, a command and its output). The order was:"),
          *numbered(["Project scaffold with <font name='Mono'>uv</font>, a <font name='Mono'>src/</font> layout, linting with <font name='Mono'>ruff</font> and tests with <font name='Mono'>pytest</font>.",
                     "DIGIPIN encoder and decoder, checked against the official examples.",
                     "Reference data, address parser and parser tests using seeded, generated addresses.",
                     "Geocoder interface, a mock geocoder, and the resolve and reverse services.",
                     "Nominatim geocoder with cache and rate limit, then the FastAPI routes, error envelope and logging.",
                     "Demo website, Python and TypeScript SDKs, API keys and rate limits.",
                     "PIN directory lookup, comma formatter and PIN-area narrowing of geocoding.",
                     "Docker image, Render Blueprint and deployment."])]
    head(s, "s32", "3.2 System Architecture", 1)
    s += [P("The service has four layers. The API layer holds the routes, the API-key check and the error format. Services combine the steps for each operation. The core has no input or output at all (DIGIPIN, parser, locator, formatter), which makes it fully testable. Providers hide the geocoder behind an interface, so the mock replaces Nominatim in tests, and a self-hosted Nominatim can replace the public one later by configuration only.")]
    fig(s, "f31", "3.1", "High-level architecture of sher-lockin", fig_arch())
    head(s, "s33", "3.3 System Requirements", 1)
    head(s, "s331", "3.3.1 Functional Requirements", 2)
    fr = [["ID", "Requirement"],
          ["FR-01", "The service shall encode a latitude and longitude into a 10-character DIGIPIN, and reject points outside the DIGIPIN bounding box."],
          ["FR-02", "The service shall decode a DIGIPIN (hyphens, spaces and lower case accepted) into the cell centre, cell bounds and map links."],
          ["FR-03", "The service shall return the square for a DIGIPIN prefix (level 1 to 10) and compare two codes."],
          ["FR-04", "The service shall parse an address into unit, floor, street, locality, landmark, city, district, state and PIN code, each with a confidence and source."],
          ["FR-05", "The service shall resolve an address to coordinates and a DIGIPIN, and report the match level."],
          ["FR-06", "The service shall reject geocoder results outside the area of the address's PIN code."],
          ["FR-07", "The service shall ask for clarification, with candidates, when the address cannot be placed with confidence."],
          ["FR-08", "The service shall turn a DIGIPIN into a nearby address as a hint."],
          ["FR-09", "The service shall require an API key on all routes except the health check, and apply a per-key request limit."],
          ["FR-10", "The service shall return errors in one JSON format with a code, a message and a trace id."]]
    tab(s, "t31", "3.1", "Functional requirements", table(fr, [55, TEXTW - 55]), keep=True)
    head(s, "s332", "3.3.2 Non-functional Requirements", 2)
    nfr = [["Requirement", "Description"],
           ["Correctness", "DIGIPIN results must equal the official algorithm on every tested point, including grid-line edge cases."],
           ["Privacy", "Raw address text and raw API keys must not appear in logs. No personal data is stored; the service has no database."],
           ["Security", "Keys are stored as SHA-256 hashes. The container runs as a non-root user. Secrets are set only in the host dashboard, never committed."],
           ["Reliability", "Geocoder failures return a clear error (404 address not found, 502 geocoder error, 503 rate limit) instead of a wrong answer."],
           ["Maintainability", "Layers are separate; the geocoder and the address formatter are interfaces that can be swapped."],
           ["Portability", "One Docker image; configuration only through environment variables."],
           ["Compatibility", "The demo page uses plain HTML, CSS and JavaScript and should work in current browsers."]]
    tab(s, "t32", "3.2", "Non-functional requirements", table(nfr, [100, TEXTW - 100]))
    head(s, "s34", "3.4 Main Modules", 1)
    head(s, "s341", "3.4.1 DIGIPIN Module", 2)
    s += [P("The encoder repeats the 4 x 4 split ten times and writes one symbol per level. The decoder reverses it and returns the cell centre. Edge rules follow the official text and the reference code (the row and column index are clamped at the box edges). The decoder in this service accepts hyphens and spaces and always returns the continuous form, which is a deliberate difference from the official decoder, recorded as a design decision.")]
    head(s, "s342", "3.4.2 Address Parser Module", 2)
    s += [P("The parser works in two parts. <b>Part 1, the locator,</b> needs only lookup: it finds the PIN code, state, district and city using exact and then fuzzy matching against the bundled India Post PIN directory (19,299 PIN codes) and the state and district lists. A known PIN fills missing city, district and state. <b>Part 2, the remainder,</b> needs language handling: a formatter inserts commas into the leftover text, and the field parser extracts unit, floor, street, locality and landmark. The formatter is currently rule-based and is a protocol, so a learned model can replace it later. Each field carries a confidence and a source (for example lookup, pincode or rule).")]
    head(s, "s343", "3.4.3 Geocoding and Resolve Module", 2)
    s += [P("The resolve service passes the cleaned address to the geocoder, and searches in tiers: street, then locality, then city, then PIN code. If the address has a known PIN code, the PIN area (centre, radius and shared DIGIPIN prefix, derived from the post offices of that PIN) is computed. A result outside the area is rejected, so a place with a similar name in another state cannot win. If nothing inside the area is found, the middle of the PIN area is returned and marked with <font name='Mono'>match_level: pincode</font> and <font name='Mono'>source: pincode_centroid</font>. Tiers whose field is missing are skipped. Results are kept in an in-memory cache and requests to Nominatim are limited to one per second.")]
    fig(s, "f33", "3.2", "Narrowing a geocode with the PIN area", fig_area())
    head(s, "s344", "3.4.4 Clarification Module", 2)
    s += [P("The resolve response contains a <font name='Mono'>clarification</font> object with a flag <font name='Mono'>needed</font>, the reasons, the unmatched words and up to three alternatives. For example, “Netoyed, Electronic City, Bengaluru, Karnataka 560100” returned <font name='Mono'>needed: true</font> and unmatched word “Netoyed”, because OpenStreetMap has no entry with that name (four direct Nominatim queries returned no result). Candidate scoring with a quality score and a separate confirm endpoint are planned and not built (see Chapter 5).")]
    head(s, "s345", "3.4.5 API, Security and Frontend", 2)
    s += [P("The routes are listed in Table 3.3. All routes except the health check pass through an API-key guard. A key maps to a name and a limit per minute; an unknown key gives 401 and an exhausted limit gives 429 with a <font name='Mono'>Retry-After</font> header. Every response carries an <font name='Mono'>X-Trace-Id</font>. The static frontend is served by the same process, so the whole system runs as one container.")]
    api = [["Method and path", "Purpose"],
           ["GET /api/v1/health", "Public. Reports status and whether keys are required."],
           ["POST /api/v1/digipin/encode", "Latitude and longitude to DIGIPIN, bounds and map links."],
           ["POST /api/v1/digipin/decode", "DIGIPIN to cell centre, bounds and map links."],
           ["POST /api/v1/digipin/prefix", "Square covered by a prefix, size in metres."],
           ["POST /api/v1/digipin/compare", "Common prefix and distance between two codes."],
           ["POST /api/v1/address/parse", "Address text to fields with confidence and source."],
           ["POST /api/v1/address/resolve", "Address text to fields, point, DIGIPIN, match level and clarification."],
           ["POST /api/v1/address/reverse", "DIGIPIN to centre and a nearby address hint."]]
    tab(s, "t33", "3.3", "REST API routes (version 1)", table(api, [195, TEXTW - 195]))
    head(s, "s35", "3.5 Data Flow", 1)
    s += [P("A typical address-to-DIGIPIN request follows these steps:"),
          *numbered(["The client sends the address text to <font name='Mono'>POST /api/v1/address/resolve</font> with its API key.",
                     "The API layer checks the key and the rate limit, and validates the request body.",
                     "The locator reads the PIN code, state, district and city; the formatter and field parser handle the rest.",
                     "The geocoder is asked for the address, tier by tier, and each result is checked against the PIN area.",
                     "The chosen point is encoded to a DIGIPIN and map links are built.",
                     "The response returns fields, point, DIGIPIN, match level and the clarification object."])]
    fig(s, "f32", "3.3", "Data flow of the address-to-DIGIPIN request", fig_flow())
    head(s, "s36", "3.6 Data and Storage", 1)
    s += [P("The service has no database, so there are no tables and no entity-relationship diagram. Three read-only data sets are bundled with the code: the list of 36 states and union territories, the list of 762 districts (a third-party MIT-licensed data set, not the official LGD), and the India Post PIN directory. The PIN directory was built by a script from the India Post data on data.gov.in (Government Open Data Licence, India): 157,126 rows became 19,299 PIN codes, of which 18,997 have a centre and 810 are head offices. The cleaning found a test row (PIN 999999, dropped), 8,840 rows without coordinates, and coordinates hundreds of kilometres wrong for some offices (for example PIN 201301, Noida, was placed in Madhya Pradesh), which were replaced by the district centre. Geocoder results are held in an in-process cache with a time-to-live of one day, which is lost on restart.")]
    head(s, "s37", "3.7 Tools and Technologies", 1)
    tech = [["Technology", "Use in the project"],
            ["Python 3.12+ (tried on 3.14)", "Implementation language for the service and the SDK."],
            ["FastAPI, Pydantic, Uvicorn", "Web framework, request and response validation, ASGI server."],
            ["httpx", "Outgoing calls to Nominatim; also used by the Python SDK."],
            ["uv, ruff, pytest", "Dependency management, linting and automated tests."],
            ["OpenStreetMap Nominatim", "Forward and reverse geocoding (public server, about 1 request per second)."],
            ["HTML, CSS, JavaScript, Leaflet", "Demo website and map (Leaflet loaded with integrity hashes)."],
            ["TypeScript", "Second SDK (fetch API, no runtime dependencies)."],
            ["Docker", "One image of about 241 MB, running as a non-root user."],
            ["Render (free plan) and Blueprint", "Hosting; <font name='Mono'>render.yaml</font> describes the web service."],
            ["Git", "Version control (13 commits to date)."]]
    tab(s, "t34", "3.4", "Technology stack", table(tech, [165, TEXTW - 165]))
    head(s, "s38", "3.8 Hardware and Software Requirements", 1)
    hw = [["Type", "Minimum / recommended requirement"],
          ["Processor", "Any modern dual-core processor."],
          ["RAM", "2 GB minimum for running the service; 4 GB or more for development."],
          ["Storage", "About 1 GB for source code, dependencies and the Docker image."],
          ["Operating system", "Linux, Windows or macOS (developed on Linux)."],
          ["Runtime", "Python 3.12 or newer with uv, or Docker."],
          ["Network", "Internet access to reach Nominatim, and to load Leaflet in the demo page."],
          ["Browser", "Current Chrome, Edge, Firefox or Brave."]]
    tab(s, "t35", "3.5", "Hardware and software requirements", table(hw, [120, TEXTW - 120]))

    # =================== CHAPTER 4 ===================
    chapter(s, 4, "RESULTS AND DISCUSSION")
    head(s, "s41", "4.1 Implementation Overview", 1)
    s += [P("The repository contains the service (<font name='Mono'>src/lockin_api</font>), the demo page (<font name='Mono'>frontend</font>), two SDKs (<font name='Mono'>sdks/python</font> and <font name='Mono'>sdks/typescript</font>), scripts for building data and evaluating the parser, the tests, and the Docker and Render files. To run the service locally: <font name='Mono'>uv sync</font>, copy <font name='Mono'>.env.example</font> to <font name='Mono'>.env</font>, then <font name='Mono'>uv run uvicorn lockin_api.main:create_app --factory</font>. Interactive API documentation is served at <font name='Mono'>/docs</font>. Sample requests and responses are in Appendix 1.")]
    head(s, "s42", "4.2 Deployed Service and User Interface Evidence", 1)
    s += [P("The service is deployed on the Render free plan from <font name='Mono'>render.yaml</font>, which creates one Docker web service named <font name='Mono'>sher-lockin</font> with the health-check path <font name='Mono'>/api/v1/health</font> and automatic deployment on every push. <font name='Mono'>API_KEYS</font> and <font name='Mono'>CORS_ORIGINS</font> are set in the Render dashboard and are not in the repository. The deployment checked for this report was created under the service's earlier name, so its public address is <font name='Mono'>https://digipin-address-service.onrender.com</font>; after the Blueprint is applied again under the new name it is <font name='Mono'>https://sher-lockin.onrender.com</font>. Figure 4.1 is a screenshot of the deployed landing page and the live demo in a desktop browser."),
          KeepTogether([Image(SHOT, width=TEXTW - 10, height=(TEXTW - 10) * 1018 / 1808), Reg("Figure 4.1: Landing page and live demo of the deployed service (desktop browser screenshot)", st["cap"], "f41")])]
    FIGS.append(("f41", "Figure 4.1", "Landing page and live demo of the deployed service (desktop browser screenshot)"))
    s += [P("The page offers three tabs: address to DIGIPIN, DIGIPIN to location, and a “My location” tab that reads the browser location, shows its reported accuracy with a warning, and lets the user drag a pin. The screenshot shows the landing page and the demo form. A full browser check of the result view, the map and a narrow phone screen has not been recorded yet and is listed under limitations.")]
    head(s, "s43", "4.3 Testing Strategy", 1)
    s += [P("Automated tests deliberately cover only the core logic that carries the research claim: DIGIPIN encoding and decoding, address parsing and the conversions between address and DIGIPIN with a mock geocoder. Live Nominatim results change over time, need the network and are rate limited, so tests against it would not be repeatable. Routes, the frontend and the deployment are verified by hand and the observations are recorded. The run for this report (85 tests passed, 1 expected failure) is summarised in Table 4.1.")]
    tc = [["Test group", "What it checks", "Result"],
          ["DIGIPIN encode / decode", "Official examples 39J49LL8T4 (Dak Bhawan) and 4T396F42L7; round trips; nesting of prefixes; points on grid lines at all 10 levels; matches a port of the official reference logic on 11,205 points", "Passed, 0 differences"],
          ["Address parser", "Fields from seeded generated addresses with names the parser has never seen; lookup of PIN, state, district, city; formatter; 200 seeded messy rows", "Passed; 1 expected failure (district not in the list and no keyword)"],
          ["Address to DIGIPIN and reverse", "Resolve and reverse with the mock geocoder; PIN area accepts inside and rejects outside; clarification; prefix and compare", "Passed"],
          ["Whole suite", "<font name='Mono'>uv run pytest</font> on 2026-12-03", "85 passed, 1 xfailed"]]
    tab(s, "t41", "4.1", "Automated test results", table(tc, [105, TEXTW - 105 - 105, 105]))
    s += [P("The official reference program, written in JavaScript, was read but could not be run in the development sandbox, so the 11,205-point comparison is against a faithful Python port and not against the official program itself. An independent run by a person on a trusted machine is still worthwhile before claiming full compliance.")]
    head(s, "s44", "4.4 Manual Checks of the Service", 1)
    s += [P("Manual checks were made with <font name='Mono'>curl</font> against a running server and against the deployed address. Table 4.2 lists what was observed.")]
    mc = [["Check", "Observed result"],
          ["Local server: encode, decode (hyphenated input), parse, resolve, reverse", "Return the documented shapes; every response has an X-Trace-Id"],
          ["Error cases", "422 COORDINATES_OUT_OF_BOUNDS, 422 INVALID_DIGIPIN, 422 VALIDATION_ERROR, 404 NOT_FOUND, 404 ADDRESS_NOT_FOUND"],
          ["API keys (local)", "No key: 401 MISSING_API_KEY; wrong key: 401 INVALID_API_KEY; key with limit 3: three 200 responses, then 429 RATE_LIMITED with Retry-After 60; raw key appears 0 times in the log"],
          ["Live Nominatim: Dak Bhawan, Sansad Marg, New Delhi, Delhi 110001", "Matched only at city level (New Delhi, Delhi), giving 39J438TJC7, not the doorstep; match_level reported as city. First call 2.6 s, repeat 15 ms (cache)"],
          ["Live reverse of 39J49LL8T4", "Postal Directorate, Sansad Marg, Connaught Place, New Delhi, Delhi, 110001, India"],
          ["Invented address", "404 ADDRESS_NOT_FOUND"],
          ["PIN-area narrowing: Netoyed, Electronic City, Bengaluru, Karnataka 560100", "Area prefix 4P3K; point inside it; clarification.needed true with unmatched word Netoyed and 3 alternatives"],
          ["Logging", "httpx logged request URLs containing the address; fixed; afterwards 0 log lines contain address text"],
          ["Docker image", "Built (241 MB, non-root user); run with PORT=10000: health 200, encode returned 39J49LL8T4, parse returned fields, / and /app.js 200"],
          ["Deployed service, 2026-12-03", "GET /api/v1/health: 200, {\"status\":\"ok\",\"auth_required\":true}, 0.30 s; POST /api/v1/digipin/encode without a key: 401 MISSING_API_KEY; GET / , /app.js and /docs: 200"]]
    tab(s, "t42", "4.2", "Manual checks and observed results", table(mc, [165, TEXTW - 165]))
    s += [P("Two points follow from these checks. First, the public OpenStreetMap data often matches Indian addresses only at city level, so the match level is essential: without it the demo address would appear to be pinned to a doorstep when it is not. Second, the deployed service answered the health check in 0.3 seconds when warm. The Render free plan puts an idle service to sleep, so the first request after a pause is slow.")]
    head(s, "s45", "4.5 Parser Accuracy", 1)
    s += [P("A set of 1,000 addresses was generated from 47 real places with a fixed random seed (42), in four writing styles (full, compact, PIN first and messy without commas). It was split 80/10/10 into train, validation and test parts inside each style, so every part has every style. The rules were written while looking at train and validation rows. The test part has <b>not</b> been opened and will be scored once, at the end. Table 4.3 shows precision, recall and F1 on the 100 validation rows. Fields that were absent in a row do not count against the parser.")]
    f1 = [["Field", "Present", "Correct", "False +", "False −", "Precision", "Recall", "F1"],
          ["unit", "67", "67", "0", "0", "1.000", "1.000", "1.00"],
          ["floor", "15", "15", "0", "0", "1.000", "1.000", "1.00"],
          ["street", "63", "60", "3", "3", "0.952", "0.952", "0.95"],
          ["locality", "86", "47", "44", "39", "0.516", "0.547", "0.53"],
          ["landmark", "51", "51", "0", "0", "1.000", "1.000", "1.00"],
          ["city", "100", "100", "0", "0", "1.000", "1.000", "1.00"],
          ["district", "100", "100", "0", "0", "1.000", "1.000", "1.00"],
          ["state", "100", "100", "0", "0", "1.000", "1.000", "1.00"],
          ["pincode", "100", "100", "0", "0", "1.000", "1.000", "1.00"]]
    cw = [70, 52, 52, 48, 48, 62, 52, 40]
    tab(s, "t43", "4.3", "Parser precision, recall and F1 on the validation split (100 rows)", table(f1, cw))
    s += [P("The first rule-based parser, scored on the same split, had F1 of 0.86 for city and district, 0.93 for state, 0.83 for street, 0.46 for locality and 0.75 for landmark, and 0.00 for city and district on the comma-less messy style. After the PIN-directory locator and the comma formatter, the messy style scores 1.00 on both. Locality remains the weak field (0.53), because building names are often merged into it."),
          P("<b>What these numbers do not show.</b> The addresses were generated by the project team from official place lists, so the city, district and state names in them are in the lists the parser uses. The numbers show that the parser handles the writing styles it was built for. They do not measure accuracy on real customer addresses. The labelled real-address set (300 to 500 verified rows) has a labelling guide and a validation script, but no verified rows have been collected, so a real-world accuracy figure is not available.")]
    head(s, "s46", "4.6 Discussion", 1)
    s += [P("The core claim of the project holds in the tests: the DIGIPIN implementation equals the official algorithm on every tested point, and the parser extracts fields reliably from the styles it was written for. The most useful design decision was to make the service report what it does not know. The match level, the per-field source, the PIN-area check and the clarification response all exist because the public geocoder is often wrong or vague for Indian addresses, and a courier is better served by an honest answer such as “matched at city level” than by a confident wrong pin."),
          P("The service is stateless and runs as one small container, which made deployment simple. The cost of that choice is that the cache and the rate-limit counters are lost on restart and are not shared between instances.")]
    head(s, "s47", "4.7 Limitations", 1)
    lim = [["Limitation", "Impact / how it is handled"],
           ["Accuracy is measured on generated addresses only", "Not a real-world figure. A verified real set must be collected before any accuracy claim is made."],
           ["OpenStreetMap coverage in India is often city or locality level", "The match level is returned; clarification and PIN-area checks reduce wrong-state matches. A self-hosted or additional geocoder is future work."],
           ["Public Nominatim allows about 1 request per second", "Suitable for demos only. Requests are cached and rate limited by the service."],
           ["Locality parsing scores F1 0.53", "Locality values may be wrong or merged with the building name."],
           ["Hinglish and Devanagari terms are collected (632 rows) but not reviewed or used by the parser", "Addresses written in Devanagari or unusual transliterations may be parsed poorly."],
           ["Clarification is partly built", "No separate confirm endpoint, no quality or risk score, and no marking of a user-confirmed pick."],
           ["Browser check is incomplete", "The landing page was seen on the deployed site. The result view, the map, and a narrow phone screen are not yet recorded."],
           ["Cache and rate limit are in memory; free plan sleeps when idle", "State is lost on restart; the first request after idle is slow."],
           ["The official JavaScript reference was read but not run", "Correctness is shown against a Python port; an independent run is advised."],
           ["No database and no user accounts", "Saved places, feedback and per-user history are not possible yet."]]
    tab(s, "t44", "4.4", "Limitations and handling", table(lim, [180, TEXTW - 180]))

    # =================== CHAPTER 5 ===================
    chapter(s, 5, "CONCLUSION AND FUTURE SCOPE")
    head(s, "s51", "5.1 Conclusion", 1)
    s += [P("sher-lockin connects free-text Indian addresses to DIGIPIN codes in a way that is open about its own uncertainty. It implements the official DIGIPIN algorithm and checks it against the official examples and reference logic. It parses addresses with a PIN-directory lookup and a comma formatter, narrows geocoding with the PIN area, and reports a match level and a clarification when the address cannot be placed. It is secured with API keys and rate limits, offered through a demo page and two SDKs, packaged in a Docker image and deployed on a public HTTPS address."),
          P("Its tests (85 passed, 1 expected failure) and its manual checks support the claims in this report. The parser accuracy figures come from generated addresses and are not a real-world result. Features not yet built, such as a quality and risk score, a feedback component, saved places and a learned parser, remain future scope and are not presented as results.")]
    head(s, "s52", "5.2 Future Scope", 1)
    s += bullets(["Collect and verify 300 to 500 real, non-sensitive addresses with reference coordinates, score the parser on them and report per-field F1, and open the test split once at the end.",
                  "Review the Hinglish and Devanagari word list and use it in the parser, and measure the change.",
                  "Train a learned formatter or field tagger locally (for example an IndicBERT, MuRIL or TinyBERT class model) behind the existing formatter interface, and compare it with the rules on held-out real data.",
                  "Add an address quality score and a delivery risk score, a separate clarification endpoint and user-confirmed picks.",
                  "Add a feedback and confirmation component: ask the user to confirm the address, use the live location or drag a pin, and store consented, private facts to build trusted labels.",
                  "Add more geocoders behind the existing interface and a self-hosted Nominatim for real use.",
                  "Add saved places with access control, which would end the no-database design and needs a privacy and retention decision.",
                  "Publish the SDKs to PyPI and npm after adding a licence, and add further languages."])

    # =================== REFERENCES ===================
    s += [NextPageTemplate("body"), PageBreak(), Reg("REFERENCES", st["pg"], "refs")]
    refs = ["Department of Posts, Ministry of Communications, Government of India, <i>Digital Postal Index Number (DIGIPIN) Technical Document</i>, final version, March 2025. Official source for the algorithm, the alphabet, the bounding box and the edge rules.",
            "Department of Posts, official DIGIPIN repository, https://github.com/INDIAPOST-gov/digipin (reference encoder and decoder in JavaScript).",
            "A. Shaji George, article on DIGIPIN and its impact, PUIRP journal, May–June 2025. Secondary source, used for context only.",
            "A. Goswami, A. Patel and D. Agrahari, <i>AI-DIGIPIN: An API-First Address Intelligence Pipeline for Deterministic Last-Mile Delivery</i>, work in progress, unpublished.",
            "OpenStreetMap contributors, “OpenStreetMap,” https://www.openstreetmap.org/ (map data, ODbL).",
            "Nominatim documentation and usage policy, https://nominatim.org/ and https://operations.osmfoundation.org/policies/nominatim/.",
            "Department of Posts via data.gov.in, India Post PIN code directory, Government Open Data Licence – India, https://data.gov.in/.",
            "I. Aseth, data-for-india (states and districts), https://github.com/iaseth/data-for-india (MIT licence).",
            "FastAPI documentation, https://fastapi.tiangolo.com/ ; Pydantic documentation, https://docs.pydantic.dev/ .",
            "Leaflet, an open-source JavaScript library for interactive maps, https://leafletjs.com/ .",
            "Render documentation, Blueprint specification (<font name='Mono'>render.yaml</font>) and free web services, https://render.com/docs .",
            "Docker documentation, https://docs.docker.com/ ; uv documentation, https://docs.astral.sh/uv/ ."]
    s += [Paragraph(f"{i}. {r}", st["ref"]) for i, r in enumerate(refs, 1)]

    # =================== APPENDIX ===================
    s += [PageBreak(), Reg("APPENDIX 1", st["pg"], "app1"), Paragraph("Sample requests and responses (placeholders only; no real keys)", st["cap"])]
    code = lambda t: Paragraph(t.replace("&", "&amp;").replace("<", "&lt;").replace(" ", "&nbsp;").replace("\n", "<br/>"), st["code"])
    s += [P("<b>A.1 Health check</b> (public, no key)", "bodyl"),
          code('curl -s https://digipin-address-service.onrender.com/api/v1/health\n{"status":"ok","auth_required":true}'),
          P("<b>A.2 Encode</b> (the official Dak Bhawan example)", "bodyl"),
          code('curl -s -X POST "$BASE_URL/api/v1/digipin/encode" \\\n  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \\\n  -d \'{"latitude": 28.622788, "longitude": 77.213033}\'\n\n{"digipin":"39J49LL8T4","formatted":"39J-49L-L8T4",\n "latitude":28.622788,"longitude":77.213033,\n "bounds":{"min_latitude":28.62277603149414,"max_latitude":28.62281036376953,\n  "min_longitude":77.21303176879883,"max_longitude":77.21306610107422},\n "map":{"coordinates":"28.622788,77.213033",\n  "geo_uri":"geo:28.622788,77.213033", ...}}'),
          P("<b>A.3 Decode</b> (hyphens accepted)", "bodyl"),
          code('curl -s -X POST "$BASE_URL/api/v1/digipin/decode" \\\n  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \\\n  -d \'{"digipin": "39J-49L-L8T4"}\'\n# digipin 39J49LL8T4, latitude about 28.622793, longitude about 77.213049'),
          P("<b>A.4 Compare two codes</b>", "bodyl"),
          code('curl -s -X POST "$BASE_URL/api/v1/digipin/compare" \\\n  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \\\n  -d \'{"a": "39J49LL8T4", "b": "39J-438-TJC7"}\'\n# common_prefix 39J4, common_length 4, distance_m 1064.9'),
          P("<b>A.5 Error without a key</b>", "bodyl"),
          code('curl -s -X POST "$BASE_URL/api/v1/digipin/encode" \\\n  -d \'{"latitude":28.6,"longitude":77.2}\'\n{"code":"MISSING_API_KEY","message":"send your API key in the X-API-Key header",\n "traceId":"8b3d11003af0"}   # HTTP 401'),
          P("<b>A.6 Python SDK</b>", "bodyl"),
          code('from lockin_sdk import LockinClient\nclient = LockinClient("http://localhost:8000")\nclient.digipin_to_coordinates("39J49LL8T4").map.google_maps_url\nclient.address_to_digipin("Sector 62, Noida, Uttar Pradesh").match_level')]
    return s


HEADS_FINAL, FIGS_FINAL, TABS_FINAL = [], [], []


def run(pages):
    doc = Doc(OUT, pages)
    story = build_story(pages)
    doc.build(story)
    return doc.pages_out


if __name__ == "__main__":
    run({})                                   # pass 0: learn the headings, figures and tables
    HEADS_FINAL[:] = list(HEADS); FIGS_FINAL[:] = list(FIGS); TABS_FINAL[:] = list(TABS)
    p1 = run({})                               # pass 1: real list lengths, page numbers unknown
    p2 = run(p1)                               # pass 2: real page numbers
    p3 = run(p2)
    assert p3 == p2, "page numbers did not settle"
    print("ok", len(p3))
