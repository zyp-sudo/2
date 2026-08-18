from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont


PDF = Path(r"D:\2\.tmp\chapter4_rewrite\TalentMatch_项目说明书_第四章起重写版.pdf")
PAGES = Path(r"D:\2\.tmp\chapter4_rewrite\pages")
SHEETS = Path(r"D:\2\.tmp\chapter4_rewrite\contact_sheets")


def main():
    PAGES.mkdir(parents=True, exist_ok=True)
    SHEETS.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(PDF)
    page_paths = []
    for index in range(len(pdf)):
        page = pdf[index]
        image = page.render(scale=1.4).to_pil().convert("RGB")
        path = PAGES / f"page-{index + 1:03d}.png"
        image.save(path, optimize=True)
        page_paths.append(path)

    font = ImageFont.load_default()
    for sheet_index, start in enumerate(range(0, len(page_paths), 8), start=1):
        chunk = page_paths[start : start + 8]
        thumbs = []
        for path in chunk:
            image = Image.open(path).convert("RGB")
            image.thumbnail((360, 470))
            thumbs.append((path, image.copy()))
        canvas = Image.new("RGB", (1500, 1040), "white")
        draw = ImageDraw.Draw(canvas)
        for position, (path, image) in enumerate(thumbs):
            col = position % 4
            row = position // 4
            x = 20 + col * 370
            y = 30 + row * 500
            canvas.paste(image, (x, y + 20))
            draw.text((x, y), path.stem, fill="black", font=font)
        canvas.save(SHEETS / f"sheet-{sheet_index:02d}.png", optimize=True)
    print(f"pages={len(page_paths)} sheets={(len(page_paths) + 7) // 8}")


if __name__ == "__main__":
    main()
