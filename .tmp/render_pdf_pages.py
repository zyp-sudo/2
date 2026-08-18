import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw


pdf_path = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
pdf = pdfium.PdfDocument(str(pdf_path))
pages = []
for index in range(len(pdf)):
    bitmap = pdf[index].render(scale=1.55, rev_byteorder=True)
    image = bitmap.to_pil().convert("RGB")
    page_path = out_dir / f"page-{index + 1:03d}.png"
    image.save(page_path, optimize=True)
    pages.append(image)

thumb_w = 510
margin = 24
label_h = 28
per_sheet = 12
for start in range(0, len(pages), per_sheet):
    batch = pages[start:start + per_sheet]
    thumb_h = int(batch[0].height * thumb_w / batch[0].width)
    canvas = Image.new("RGB", (margin + 4 * (thumb_w + margin), margin + 3 * (thumb_h + label_h + margin)), "#D8DDE3")
    draw = ImageDraw.Draw(canvas)
    for offset, page in enumerate(batch):
        row, col = divmod(offset, 4)
        thumb = page.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        x = margin + col * (thumb_w + margin)
        y = margin + row * (thumb_h + label_h + margin)
        canvas.paste(thumb, (x, y))
        draw.text((x, y + thumb_h + 4), f"page {start + offset + 1}", fill="#1B2633")
    canvas.save(out_dir / f"sheet-{start // per_sheet + 1:02d}.png", optimize=True)

print(f"pages={len(pages)} sheets={(len(pages) + per_sheet - 1) // per_sheet}")
