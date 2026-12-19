"""Generates a clearly-fake demo identity card for testing OCR + Gemma extraction.
It is NOT a replica of any government document."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent / "sample_documents" / "demo_identity_card.png"


def font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


img = Image.new("RGB", (1200, 700), "white")
d = ImageDraw.Draw(img)
d.rectangle([0, 0, 1200, 90], fill=(11, 27, 51))
d.text((30, 25), "FIRSTGEAR DEMO IDENTITY CARD - NOT A REAL DOCUMENT", fill="white", font=font(34))
lines = ["Name: Kavya Raman", "DOB: 14/08/2001", "Gender: Female", "ID No: DEMO 4821 7730",
         "Address: 22, Lake View Road, Anna Nagar, Chennai 600040", "Father: Raman Subramanian"]
y = 140
for ln in lines:
    d.text((60, y), ln, fill="black", font=font(36))
    y += 80
OUT.parent.mkdir(exist_ok=True)
img.save(OUT)
print(f"wrote {OUT}")
