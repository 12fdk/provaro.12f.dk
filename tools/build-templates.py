#!/usr/bin/env python3
"""Draw the free printable templates (blank forms) offered on some use-case pages.

People search for "fraflytningsrapport skabelon gratis", "Abnahmeprotokoll
kostenlos", "Vorlage Prüfprotokoll Brandschutztüren pdf": they want a blank
form to print. A use-case page whose entry in content/uses/<lang>.json has a
`template` block links to one, and this script draws it from the same strings,
so the form is in the page's language and changes with it.

    tools/build-templates.py          write /<lang>/<slug>/<file>.pdf
    tools/build-templates.py --check  fail if any PDF is not what it would write

Run it after tools/build-uses.py whenever a `template` block changes.

A form is a header of fields to fill in, then a table: either `sections` of
items with check boxes (`box` columns), or `rows` blank numbered rows. Then
optional `choices`, a notes box and one signature line per `signatures` entry.
Column widths are in mm; a width of 0 takes what is left.

The PDFs are drawn with reportlab in invariant mode, so the same JSON gives the
same bytes and --check works. Fonts are the macOS system Arial (Latin, with
Polish and the rest of latin-ext) and Arial Unicode (Japanese), subset and
embedded: the site's Archivo is a variable woff2 that reportlab cannot embed.
"""

import argparse
import importlib.util
import io
import json
import pathlib
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "uses"
SUPP = pathlib.Path("/System/Library/Fonts/Supplemental")
FONTS = {"Regular": SUPP / "Arial.ttf", "Bold": SUPP / "Arial Bold.ttf", "CJK": SUPP / "Arial Unicode.ttf"}

_spec = importlib.util.spec_from_file_location("build_uses", ROOT / "tools" / "build-uses.py")
_uses = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_uses)

W, H = A4
M = 14 * mm                     # page margin
INK, GREY, RULE, FILL = (0.06, 0.09, 0.13), (0.42, 0.45, 0.5), (0.55, 0.58, 0.62), (0.93, 0.94, 0.95)
ROW = 6 * mm
FOOT = 4 * mm                   # the footer itself sits below the bottom margin


def wrap(text, font, size, width):
    """Lines of at most `width`; breaks at spaces, or anywhere in text without them (Japanese)."""
    units = text.split(" ") if " " in text else list(text)
    sep = " " if " " in text else ""
    lines, cur = [], ""
    for u in units:
        trial = cur + sep + u if cur else u
        if cur and pdfmetrics.stringWidth(trial, font, size) > width:
            lines.append(cur)
            cur = u
        else:
            cur = trial
    return lines + [cur]


class Form:
    def __init__(self, c, form, cjk, page_title):
        self.c, self.f = c, form
        self.reg, self.bold = ("CJK", "CJK") if cjk else ("Regular", "Bold")
        self.page_title = page_title
        self.page = 0
        self.y = 0

    # -- page furniture -------------------------------------------------
    def new_page(self):
        if self.page:
            self.footer()
            self.c.showPage()
        self.page += 1
        self.y = H - M

    def footer(self):
        c = self.c
        c.setFont(self.reg, 7)
        c.setFillColorRGB(*GREY)
        for i, line in enumerate(wrap(self.f["footer"], self.reg, 7, W - 2 * M - 20 * mm)):
            c.drawString(M, M - 2 + (1 - i) * 9 - 9, line)
        c.drawRightString(W - M, M - 11, f"{self.page_title} · {self.page}")

    def room(self, need):
        if self.y - need < M + FOOT:
            self.new_page()
            return False
        return True

    def text(self, x, y, s, size, width, bold=False, color=INK):
        """One line, shrunk to fit `width`; two lines at 6.5 pt if even that is not enough."""
        font = self.bold if bold else self.reg
        c = self.c
        c.setFillColorRGB(*color)
        while size > 6.5 and pdfmetrics.stringWidth(s, font, size) > width:
            size -= 0.25
        lines = wrap(s, font, size, width)[:2]
        c.setFont(font, size)
        if len(lines) == 1:
            c.drawString(x, y, s)
        else:
            c.drawString(x, y + size * 0.55, lines[0])
            c.drawString(x, y - size * 0.55, lines[1])

    # -- blocks -----------------------------------------------------------
    def title(self):
        c, f = self.c, self.f
        c.setFillColorRGB(*INK)
        c.setFont(self.bold, 17)
        c.drawString(M, self.y - 17, f["title"])
        c.setFont(self.reg, 9)
        c.setFillColorRGB(*GREY)
        c.drawString(M, self.y - 30, f["subtitle"])
        self.y -= 40

    def fields(self):
        c, labels = self.c, self.f["fields"]
        cw, ch = (W - 2 * M) / 3, 10 * mm
        c.setStrokeColorRGB(*RULE)
        c.setLineWidth(0.6)
        for i, label in enumerate(labels):
            x = M + (i % 3) * cw
            top = self.y - (i // 3) * ch
            c.rect(x, top - ch, cw, ch)
            self.text(x + 2 * mm, top - 3.2 * mm, label, 7, cw - 4 * mm, color=GREY)
        self.y -= ((len(labels) + 2) // 3) * ch + 5 * mm

    def widths(self):
        cols = self.f["columns"]
        fixed = sum(col["w"] for col in cols) * mm
        rest = W - 2 * M - fixed
        assert rest > 20 * mm, f"{self.f['title']}: columns leave {rest / mm:.0f} mm"
        return [col["w"] * mm or rest for col in cols]

    def table_head(self, ws):
        c, x = self.c, M
        c.setFillColorRGB(*INK)
        c.rect(M, self.y - ROW, W - 2 * M, ROW, stroke=0, fill=1)
        for col, w in zip(self.f["columns"], ws):
            self.text(x + 1.5 * mm, self.y - ROW + 2.2 * mm, col["h"], 7.5, w - 3 * mm, bold=True, color=(1, 1, 1))
            x += w
        self.y -= ROW

    def row(self, ws, first, fill=False, number=None):
        c, f = self.c, self.f
        if not self.room(ROW):
            self.table_head(ws)
        c.setStrokeColorRGB(*RULE)
        c.setLineWidth(0.5)
        if fill:
            c.setFillColorRGB(*FILL)
            c.rect(M, self.y - ROW, W - 2 * M, ROW, stroke=1, fill=1)
            self.text(M + 1.5 * mm, self.y - ROW + 2.2 * mm, first, 8, W - 2 * M - 3 * mm, bold=True)
            self.y -= ROW
            return
        x = M
        for i, (col, w) in enumerate(zip(f["columns"], ws)):
            c.rect(x, self.y - ROW, w, ROW)
            if col.get("box"):
                s = 3.4 * mm
                c.rect(x + (w - s) / 2, self.y - ROW + (ROW - s) / 2, s, s)
            elif i == 0 and first:
                self.text(x + 1.5 * mm, self.y - ROW + 2.2 * mm, first, 8, w - 3 * mm)
            x += w
        self.y -= ROW

    def table(self):
        ws = self.widths()
        self.room(ROW * 3)
        self.table_head(ws)
        if "rows" in self.f:
            for n in range(1, self.f["rows"] + 1):
                self.row(ws, str(n))
        for sec in self.f.get("sections", []):
            if self.y - ROW * 2 < M + FOOT:   # keep a section heading with its first item
                self.new_page()
                self.table_head(ws)
            self.row(ws, sec["name"], fill=True)
            for item in sec["items"]:
                self.row(ws, item)
        self.y -= 5 * mm

    def choices(self):
        ch = self.f.get("choices")
        if not ch:
            return
        self.room(16 * mm)
        c, s, left = self.c, 3.4 * mm, M + 30 * mm
        self.text(M, self.y - 3 * mm, ch["h"], 9, 28 * mm, bold=True)
        x = left
        c.setStrokeColorRGB(*RULE)
        for opt in ch["options"]:   # flow left to right, next line when full
            w = s + 2 * mm + pdfmetrics.stringWidth(opt, self.reg, 8.5) + 8 * mm
            if x > left and x + w > W - M:
                x, self.y = left, self.y - 6 * mm
            c.rect(x, self.y - 3 * mm - 0.8 * mm, s, s)
            self.text(x + s + 2 * mm, self.y - 3 * mm, opt, 8.5, W - M - x - s - 2 * mm)
            x += w
        self.y -= 10 * mm

    def notes(self):
        """The notes box takes the space the signatures leave on the page, 12 to 45 mm."""
        free = self.y - M - FOOT - 6 * mm - 4 * mm - 20 * mm
        if free < 12 * mm:
            self.new_page()
            free = 45 * mm
        h = min(free, 45 * mm)
        self.text(M, self.y - 3 * mm, self.f["notes"], 9, W - 2 * M, bold=True)
        self.c.setStrokeColorRGB(*RULE)
        self.c.rect(M, self.y - 5 * mm - h, W - 2 * M, h)
        self.y -= h + 9 * mm

    def signatures(self):
        sigs = self.f["signatures"]
        self.room(20 * mm)
        gap = 10 * mm
        w = (W - 2 * M - gap * (len(sigs) - 1)) / len(sigs) if len(sigs) > 1 else (W - 2 * M) / 2
        c = self.c
        for i, who in enumerate(sigs):
            x = M + i * (w + gap)
            c.setStrokeColorRGB(*INK)
            c.setLineWidth(0.6)
            c.line(x, self.y - 12 * mm, x + w, self.y - 12 * mm)
            self.text(x, self.y - 16 * mm, f"{who}: {self.f['sign']}", 7.5, w, color=GREY)
        self.y -= 20 * mm

    def draw(self):
        self.new_page()
        self.title()
        self.fields()
        self.table()
        self.choices()
        self.notes()
        self.signatures()
        self.footer()


def render(form, lang_tag):
    buf = io.BytesIO()
    font = "CJK" if lang_tag == "ja" else "Regular"   # else reportlab adds an unembedded Helvetica
    c = canvas.Canvas(buf, pagesize=A4, invariant=1, lang=lang_tag, initialFontName=font)
    c.setTitle(form["title"])
    c.setSubject(form["subtitle"])
    c.setAuthor("Provaro")
    c.setCreator("provaro.12f.dk")
    Form(c, form, lang_tag == "ja", form["title"]).draw()
    c.save()
    return buf.getvalue()


def targets():
    """{path: (form, lang tag)} for every page with a template, in every language."""
    out = {}
    for lang in _uses.LANGS:
        name = lang["dirname"] or "en"
        cat = json.loads((CONTENT / f"{name}.json").read_text())
        base = ROOT / lang["dirname"] if lang["dirname"] else ROOT
        for p in cat["pages"]:
            t = p.get("template")
            if t:
                out[base / p["slug"] / f"{t['file']}.pdf"] = (t["form"], lang["tag"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if any PDF is stale; write nothing")
    args = ap.parse_args()
    for name, path in FONTS.items():
        if not path.exists():
            raise SystemExit(f"missing font {path} (this script uses the macOS system fonts)")
        pdfmetrics.registerFont(TTFont(name, str(path)))

    stale = []
    for path, (form, tag) in targets().items():
        data = render(form, tag)
        if not path.exists() or path.read_bytes() != data:
            stale.append(path)
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
    if args.check:
        for f in stale:
            print(f"stale: {f.relative_to(ROOT)}", file=sys.stderr)
        sys.exit(1 if stale else 0)
    print(f"wrote {len(stale)} template PDF(s)")


if __name__ == "__main__":
    main()
