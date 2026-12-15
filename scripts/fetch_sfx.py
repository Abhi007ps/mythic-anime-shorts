#!/usr/bin/env python3
"""
Fetch Creative Commons 0 (CC0) sound effects from Freesound APIv2,
save the high-quality MP3 preview into shared/sfx/, and register it
in shared/sfx/catalog.json.

Uses ONLY Python's standard library + ffprobe (if available).
Reads FREESOUND_API_KEY from environment or repo .env file.
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SFX_DIR = REPO_ROOT / "shared" / "sfx"
CATALOG_PATH = SFX_DIR / "catalog.json"
ENV_PATH = REPO_ROOT / ".env"

CATEGORY_VOLUMES = {
    "transitions": 0.55,
    "impacts": 0.35,
    "stingers": 0.32,
    "ambience": 0.30,
    "ui": 0.32,
}


def load_api_key() -> str:
    """Read FREESOUND_API_KEY from environment or .env without printing it."""
    key = os.environ.get("FREESOUND_API_KEY", "").strip()
    if key:
        return key
    if ENV_PATH.exists():
        for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "FREESOUND_API_KEY":
                val = v.strip().strip('"').strip("'")
                if val:
                    return val
    raise RuntimeError(
        "FREESOUND_API_KEY not found in environment or .env file."
    )


def search_freesound(
    api_key: str, query: str, max_duration: float
) -> list[dict]:
    """Query Freesound APIv2 strictly filtered to CC0 and sorted by downloads."""
    params = urllib.parse.urlencode(
        {
            "query": query,
            "filter": f'license:"Creative Commons 0" duration:[0.1 TO {max_duration}]',
            "sort": "downloads_desc",
            "page_size": 10,
            "fields": "id,name,tags,duration,license,avg_rating,num_downloads,previews",
        }
    )
    url = f"https://freesound.org/apiv2/search/text/?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Token {api_key}",
            "User-Agent": "MythicAnimeStudio/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Freesound API error ({exc.code}): {body}") from exc

    return data.get("results", [])


def pick_best_cc0_result(results: list[dict]) -> dict:
    """Select the highest-rated CC0 result that has a preview-hq-mp3 URL."""
    for item in results:
        lic = str(item.get("license", "")).lower()
        previews = item.get("previews") or {}
        if "zero" in lic and previews.get("preview-hq-mp3"):
            return item
    raise RuntimeError(
        "No matching Creative Commons 0 sound with preview-hq-mp3 found."
    )


def download_file(url: str, dest: Path) -> None:
    """Download preview MP3 to dest."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        url, headers={"User-Agent": "MythicAnimeStudio/1.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)


def probe_duration(path: Path, fallback: float) -> float:
    """Get exact MP3 duration via ffprobe, falling back to API duration."""
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return round(float(res.stdout.strip()), 3)
    except Exception:
        return round(float(fallback), 3)


def update_catalog(
    sfx_id: str,
    filename: str,
    category: str,
    duration: float,
    when_to_use: str,
    freesound_id: int,
    tags: list[str],
) -> None:
    """Insert or update the SFX entry in shared/sfx/catalog.json."""
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    effects = catalog.get("effects", [])

    entry = {
        "id": sfx_id,
        "file": filename,
        "path": f"shared/sfx/{filename}",
        "category": category,
        "durationSeconds": duration,
        "recommendedVolume": CATEGORY_VOLUMES.get(category, 0.35),
        "whenToUse": when_to_use,
        "freesoundId": freesound_id,
        "tags": tags[:10],
        "license": "CC0",
    }

    replaced = False
    for i, existing in enumerate(effects):
        if existing.get("id") == sfx_id or existing.get("file") == filename:
            effects[i] = entry
            replaced = True
            break
    if not replaced:
        effects.append(entry)

    catalog["effects"] = effects
    CATALOG_PATH.write_text(
        json.dumps(catalog, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch a CC0 sound effect from Freesound APIv2 into shared/sfx/."
    )
    parser.add_argument("query", help="Freesound search query (e.g. 'thunder crack').")
    parser.add_argument(
        "filename",
        help="Target filename inside shared/sfx/ (e.g. 'thunder-crack.mp3').",
    )
    parser.add_argument(
        "--category",
        choices=["transitions", "impacts", "stingers", "ambience", "ui"],
        default="impacts",
        help="Catalog category (default: impacts).",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=None,
        help="Max duration in seconds (default: 10s for SFX, 45s for ambience).",
    )
    parser.add_argument(
        "--when-to-use",
        default=None,
        help="Optional usage description for shared/sfx/catalog.json.",
    )
    args = parser.parse_args()

    max_dur = (
        args.max_duration
        if args.max_duration is not None
        else (45.0 if args.category == "ambience" else 10.0)
    )

    clean_name = Path(args.filename).name
    if not clean_name.lower().endswith(".mp3"):
        clean_name = f"{Path(clean_name).stem}.mp3"
    sfx_id = Path(clean_name).stem
    dest_path = SFX_DIR / clean_name

    api_key = load_api_key()
    results = search_freesound(api_key, args.query, max_dur)
    best = pick_best_cc0_result(results)

    preview_url = best["previews"]["preview-hq-mp3"]
    download_file(preview_url, dest_path)

    exact_duration = probe_duration(dest_path, best.get("duration", 0.0))
    tags = [str(t) for t in (best.get("tags") or [])]
    when_to_use = args.when_to_use or (
        f"CC0 Freesound SFX for '{args.query}' ({best.get('name', sfx_id)})."
    )

    update_catalog(
        sfx_id=sfx_id,
        filename=clean_name,
        category=args.category,
        duration=exact_duration,
        when_to_use=when_to_use,
        freesound_id=int(best["id"]),
        tags=tags,
    )

    print("=== Freesound CC0 SFX Fetched ===")
    print(f"Query:        {args.query}")
    print(f"Saved To:     {dest_path}")
    print(f"Freesound ID: {best['id']} ({best.get('name')})")
    print(f"License:      CC0 (Creative Commons 0)")
    print(f"Duration:     {exact_duration}s")
    print(f"Tags:         {', '.join(tags[:8])}")
    print(f"Catalog:      Updated {CATALOG_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
