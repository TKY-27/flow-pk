"""Many pictures on one sheet, each with its file name.

  uv run --project pipeline python tools/play/sheet.py OUT.jpg COLUMNS WIDTH FILE...
"""
import sys

from PIL import Image, ImageDraw

out, columns, width, *files = sys.argv[1:]
columns, width = int(columns), int(width)
images = [Image.open(f).convert("RGB") for f in files]
height = round(width * images[0].height / images[0].width)
sheet = Image.new("RGB", (columns * width, -(-len(images) // columns) * height))
for i, (image, name) in enumerate(zip(images, files)):
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    ImageDraw.Draw(image).text((6, 4), name.split("/")[-1].rsplit(".", 1)[0], fill=(255, 0, 0))
    sheet.paste(image, (i % columns * width, i // columns * height))
sheet.save(out, quality=82)
