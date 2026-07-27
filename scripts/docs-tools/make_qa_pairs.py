from pathlib import Path

from PIL import Image


pages = Path(r"F:\20260706\talentmatch-two\tmp\pdfs\pages_v6")
out = pages / "pairs"
out.mkdir(exist_ok=True)
files = sorted(pages.glob("page-*.png"))

for index in range(0, len(files), 2):
    images = [Image.open(path).convert("RGB") for path in files[index:index + 2]]
    width = sum(image.width for image in images) + 40 * (len(images) - 1)
    height = max(image.height for image in images)
    canvas = Image.new("RGB", (width, height), "#888888")
    x = 0
    for image in images:
        canvas.paste(image, (x, 0))
        x += image.width + 40
    canvas.save(out / f"pair-{index + 1:02d}-{min(index + 2, len(files)):02d}.png")

print(len(list(out.glob("*.png"))))
