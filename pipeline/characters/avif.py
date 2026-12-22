"""Data pictures (normals, masks) as AVIF without colour subsampling.

uv run --project pipeline python -I pipeline/characters/avif.py IN.png OUT.avif WIDTH QUALITY
"""
import sys

from PIL import Image

source, target, width, quality = sys.argv[1:]
Image.MAX_IMAGE_PIXELS = None
im = Image.open(source).convert("RGB")
im.resize((int(width), int(width) * im.height // im.width), Image.LANCZOS).save(target, "AVIF", quality=int(quality), subsampling="4:4:4", speed=3, range="full")
