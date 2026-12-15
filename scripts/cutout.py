#!/usr/bin/env python3
"""Convert pure white-background (#FFFFFF) raw PNGs into crisp transparent PNGs using rembg."""

from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image
from rembg import new_session, remove
from scipy import ndimage

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def clean_white_halo(
    img: Image.Image,
    raw_img: Image.Image | None = None,
    threshold: int = 242,
    min_pocket_area: int = 120,
) -> Image.Image:
    """
    Remove leftover white/near-white background patches and edge halos:
    1. Border-seeded flood fill on near-white pixels (connected to image edges or rembg alpha==0).
    2. Enclosed pure-white background pocket removal (e.g. gaps inside arms/bows/legs)
       while preserving small eye highlights and shaded teeth/sclera.
    3. Anti-aliased edge defringing & white-tint decontamination.
    """
    rgba = img.convert("RGBA")
    arr = np.array(rgba, dtype=np.uint8)
    rgb = np.array(raw_img.convert("RGB"), dtype=np.float32) if raw_img is not None else arr[:, :, :3].astype(np.float32)
    alpha = arr[:, :, 3].astype(np.float32)

    # Color distance from pure white (#FFFFFF) and chroma spread
    diff = 255.0 - rgb
    white_dist = np.sqrt(np.sum(diff * diff, axis=2))
    chroma = np.max(rgb, axis=2) - np.min(rgb, axis=2)
    max_dist = max(12.0, (255.0 - float(threshold)) * 1.75)

    near_white = (white_dist <= max_dist) & (chroma <= 22.0)

    # 1. Border-seeded + rembg-transparent-connected background flood fill
    bg_candidates = near_white | (alpha == 0)
    labeled_bg, _ = ndimage.label(bg_candidates)

    border_labels = set(np.unique(labeled_bg[0, :]))
    border_labels.update(np.unique(labeled_bg[-1, :]))
    border_labels.update(np.unique(labeled_bg[:, 0]))
    border_labels.update(np.unique(labeled_bg[:, -1]))
    # Any near-white component touching rembg's already-cleared alpha==0 region is also exterior bg
    border_labels.update(np.unique(labeled_bg[alpha == 0]))
    border_labels.discard(0)

    cleared_mask = np.isin(labeled_bg, list(border_labels)) & near_white
    alpha[cleared_mask] = 0.0

    # 2. Enclosed pure-background pocket removal (gaps inside arms/bows/legs)
    remaining_white = near_white & (alpha > 0)
    labeled_pockets, num_pockets = ndimage.label(remaining_white)
    if num_pockets > 0:
        luma = np.mean(rgb, axis=2)
        pure_white = (np.min(rgb, axis=2) >= 250.0) & (chroma <= 8.0)
        slices = ndimage.find_objects(labeled_pockets)
        for idx, slc in enumerate(slices, start=1):
            if slc is None:
                continue
            comp_mask = labeled_pockets[slc] == idx
            area = int(np.sum(comp_mask))
            if area < min_pocket_area:
                continue
            comp_luma = luma[slc][comp_mask]
            pure_ratio = float(np.mean(pure_white[slc][comp_mask]))
            mean_luma = float(np.mean(comp_luma))
            std_luma = float(np.std(comp_luma))
            if pure_ratio >= 0.70 and mean_luma >= 250.0 and std_luma <= 6.0:
                alpha_sub = alpha[slc]
                alpha_sub[comp_mask] = 0.0
                cleared_mask[slc] |= comp_mask

    # 3. Anti-aliased edge defringing around cleared background & semi-transparent edges
    bg_total = alpha == 0
    edge_band = ndimage.binary_dilation(bg_total, iterations=2) & (~bg_total)
    fringe_dist_limit = max_dist * 1.45
    fringe = edge_band & (white_dist <= fringe_dist_limit) & (chroma <= 28.0)

    if np.any(fringe):
        soft_alpha = np.clip((white_dist / fringe_dist_limit) * 255.0, 0.0, 255.0)
        alpha[fringe] = np.minimum(alpha[fringe], soft_alpha[fringe])

    # Clear faint near-white semi-transparent edge pixels
    faint_white = (alpha > 0) & (alpha < 220) & (white_dist <= max_dist) & (chroma <= 20.0)
    alpha[faint_white] = 0.0

    # Decontaminate white background spill on remaining semi-transparent edge pixels
    decontam = edge_band & (alpha > 0) & (alpha < 245)
    if np.any(decontam):
        a_norm = np.clip(alpha[decontam] / 255.0, 0.05, 1.0)[:, None]
        fg_rgb = (arr[:, :, :3].astype(np.float32)[decontam] - 255.0 * (1.0 - a_norm)) / a_norm
        arr[:, :, :3][decontam] = np.clip(fg_rgb, 0.0, 255.0).astype(np.uint8)

    arr[:, :, 3] = np.clip(alpha, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def process_image(
    src: Path,
    dst: Path,
    session: object,
    white_threshold: int,
    alpha_matting: bool,
) -> None:
    """Run rembg background removal on a single image and save as RGBA PNG."""
    raw_bytes = src.read_bytes()
    raw_img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    out_bytes = remove(
        raw_bytes,
        session=session,
        alpha_matting=alpha_matting,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=15,
        alpha_matting_erode_size=6,
    )
    img = Image.open(BytesIO(out_bytes)).convert("RGBA")
    img = clean_white_halo(img, raw_img=raw_img, threshold=white_threshold)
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
