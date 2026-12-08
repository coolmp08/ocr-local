from PIL import Image, ImageDraw, ImageFont

ROWS = [
    ("Item", "Qty", "Rate", "Amount"),
    ("Notebook A5", "10", "45.00", "450.00"),
    ("Pen Blue", "25", "10.00", "250.00"),
    ("Stapler", "2", "120.00", "240.00"),
]


def make_invoice(path):
    """Draw a clean fake invoice image with a 4-column table."""
    img = Image.new("RGB", (1400, 700), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=34)
    draw.text((60, 40), "ACME STATIONERS  INVOICE 1001", fill="black", font=font)
    for r, row in enumerate(ROWS):
        for x, cell in zip((60, 700, 900, 1150), row):
            draw.text((x, 160 + r * 70), cell, fill="black", font=font)
    draw.text((900, 160 + len(ROWS) * 70 + 20), "TOTAL 940.00", fill="black", font=font)
    img.save(path)
