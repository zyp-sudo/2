from pathlib import Path

from PIL import Image, ImageChops


old_dir = Path(r"F:\20260706\talentmatch-two\tmp\pdfs\pages")
new_dir = Path(r"F:\20260706\talentmatch-two\tmp\pdfs\pages_v2")

for new_path in sorted(new_dir.glob("page-*.png")):
    old_path = old_dir / new_path.name
    old = Image.open(old_path).convert("RGB")
    new = Image.open(new_path).convert("RGB")
    diff = ImageChops.difference(old, new)
    bbox = diff.getbbox()
    if bbox is None:
        print(f"{new_path.name}: identical")
        continue
    pixels = sum(1 for value in diff.convert("L").getdata() if value)
    print(f"{new_path.name}: changed_pixels={pixels}, bbox={bbox}")
