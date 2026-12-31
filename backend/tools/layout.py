from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
NAVY, BLUE, TEAL, PALE, WHITE = "#102947", "#2056A6", "#006D69", "#EAF4F6", "#FFFFFF"
W, H = A4
for face, file in (("Body", "Vera.ttf"), ("Bold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(face, str(Path(reportlab.__file__).parent / "fonts" / file)))


class Sheet:
    def __init__(self, path, title):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.c = Canvas(str(path), pagesize=A4, invariant=1, pageCompression=1)
        self.c.setTitle(title)
        self.c.setAuthor("ClaimAssist | Synthetic demonstrations")

    def box(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, H-y-h, w, h, fill=1, stroke=0)

    def text(self, x, y, value, size=11, color=NAVY, face="Body", width=None):
        if pdfmetrics.stringWidth(value, face, size) > (width or W-x)+0.1:
            raise ValueError(f"Layout overflow at {x}, {y}")
        self.c.setFont(face, size)
        self.c.setFillColor(HexColor(color))
        self.c.drawString(x, H-y, value)

    def frame(self, label, page):
        self.box(0, 0, W, 7, TEAL)
        self.text(40, 38, "CareShield  /  Demo Insurance", 11, NAVY, "Bold")
        self.text(391, 38, label, 9, BLUE)
        self.box(40, 52, 515, 1, PALE)
        self.box(40, 789, 515, 1, TEAL)
        self.text(40, 811, "SYNTHETIC DEMONSTRATION   /   No real insurance or payment", 9, TEAL)
        self.text(502, 811, page, 9, NAVY, "Bold")
