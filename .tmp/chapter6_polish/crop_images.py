from pathlib import Path

from PIL import Image


SOURCE_DIR = Path(r"D:\2\.tmp\chapter6_polish\extracted")
OUTPUT_DIR = Path(r"D:\2\.tmp\chapter6_polish\cropped")


def crop_exact(source_name: str, output_name: str, box: tuple[int, int, int, int]) -> None:
    source = SOURCE_DIR / source_name
    output = OUTPUT_DIR / output_name
    with Image.open(source) as image:
        image.load()
        if box[2] > image.width or box[3] > image.height:
            raise RuntimeError(f"Crop {box} exceeds {source_name} size {image.size}")
        cropped = image.crop(box)
        cropped.save(output, format="PNG", optimize=True)
        print(f"{source_name} {image.size} -> {output_name} {cropped.size} box={box}")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    crop_exact("03.png", "03-email-cropped.png", (0, 20, 2170, 1120))
    crop_exact("07.png", "07-match-cropped.png", (100, 40, 2459, 1360))


if __name__ == "__main__":
    main()
