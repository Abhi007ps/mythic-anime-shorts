#!/usr/bin/env python3
"""Convert pure white-background (#FFFFFF) raw PNGs into crisp transparent PNGs using rembg."""

from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
from PIL import Image
from rembg import new_session, remove

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def clean_white_halo(img: Image.Image, threshold: int = 242) -> Image.Image:
    """Remove faint near-white fringe pixels on semi-transparent edges."""
    rgba = img.convert("RGBA")
    pixels = rgba.load()
    width, height = rgba.size
    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            if a < 220 and r >= threshold and g >= threshold and b >= threshold:
                pixels[x, y] = (r, g, b, 0)
    return rgba


def process_image(
    src: Path,
    dst: Path,
    session: object,
    white_threshold: int,
    alpha_matting: bool,
) -> None:
    """Run rembg background removal on a single image and save as RGBA PNG."""
    raw_bytes = src.read_bytes()
    out_bytes = remove(
        raw_bytes,
        session=session,
        alpha_matting=alpha_matting,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=15,
        alpha_matting_erode_size=6,
    )
    img = Image.open(BytesIO(out_bytes)).convert("RGBA")
    img = clean_white_halo(img, threshold=white_threshold)
    dst.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst, format="PNG", optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert white-background raw anime assets into crisp transparent PNGs."
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("episodes/ep01/raw_assets"),
        help="Input file or directory (default: episodes/ep01/raw_assets)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("episodes/ep01/assets"),
        help="Output directory (default: episodes/ep01/assets)",
    )
    parser.add_argument(
        "--model",
        default="u2net",
        help="rembg model name (default: u2net)",
    )
    parser.add_argument(
        "--white-threshold",
        type=int,
        default=242,
        help="RGB threshold (0-255) for stripping near-white edge halos (default: 242)",
    )
    parser.add_argument(
        "--alpha-matting",
        action="store_true",
        help="Enable rembg alpha matting for softer edges",
    )
    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(f"Input path does not exist: {args.input}")

    files = (
        [args.input]
        if args.input.is_file()
        else sorted(
            p for p in args.input.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
    )

    if not files:
        print(f"No images found in {args.input}")
        return 0

    session = new_session(args.model)
    for src in files:
        dst = args.output / f"{src.stem}.png"
        process_image(src, dst, session, args.white_threshold, args.alpha_matting)
        print(f"Cutout saved: {dst}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
