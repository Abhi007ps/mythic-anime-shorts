#!/usr/bin/env python3
"""
Record and deduplicate engine lessons in shared/memory/lessons_learned.json,
with optional --sync-github to verify py_compile and safely commit + push
ONLY engine & memory files to origin main.
"""

from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
LESSONS_PATH = ROOT_DIR / "shared" / "memory" / "lessons_learned.json"
MAX_RULES = 40

ALLOWED_SYNC_PATHS = [
    "scripts/",
    "shared/vfx/",
    "shared/templates/",
    "shared/memory/",
    ".agents/skills/mythic-anime-director/",
]


def load_lessons() -> dict:
    if LESSONS_PATH.exists():
        try:
            data = json.loads(LESSONS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("lessons"), list):
                return data
        except Exception:
            pass
    return {"schema_version": 1, "max_rules": MAX_RULES, "lessons": []}


def normalize_text(s: str) -> str:
    return " ".join(s.lower().strip().split())


def upsert_lesson(data: dict, entry: dict) -> tuple[str, dict]:
    lessons: list[dict] = data.get("lessons", [])
    norm_sym = normalize_text(entry["symptom"])

    for idx, existing in enumerate(lessons):
        if existing.get("id") == entry["id"] or normalize_text(existing.get("symptom", "")) == norm_sym:
            lessons[idx] = entry
            data["lessons"] = sorted(lessons, key=lambda x: x.get("id", ""))[:MAX_RULES]
            return "updated", data

    lessons.append(entry)
    lessons_sorted = sorted(lessons, key=lambda x: x.get("id", ""))
    if len(lessons_sorted) > MAX_RULES:
        lessons_sorted = lessons_sorted[-MAX_RULES:]
    data["lessons"] = lessons_sorted
    return "added", data


def sync_github(lesson_id: str, summary: str) -> dict:
    py_files = sorted(glob.glob(str(ROOT_DIR / "scripts" / "*.py")))
    if py_files:
        res = subprocess.run([sys.executable, "-m", "py_compile", *py_files], cwd=ROOT_DIR, capture_output=True, text=True)
        if res.returncode != 0:
            return {"synced": False, "stage": "py_compile", "error": res.stderr.strip() or res.stdout.strip()}

    add_cmd = ["git", "add", "--", *ALLOWED_SYNC_PATHS]
    add_res = subprocess.run(add_cmd, cwd=ROOT_DIR, capture_output=True, text=True)
    if add_res.returncode != 0:
        return {"synced": False, "stage": "git_add", "error": add_res.stderr.strip()}

    diff_res = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT_DIR)
    if diff_res.returncode == 0:
        return {"synced": True, "stage": "no_changes", "message": "No engine/memory changes to commit."}

    short_summary = summary.strip().replace("\n", " ")[:72]
    commit_msg = f"Self-learn fix ({lesson_id}): {short_summary}"
    commit_res = subprocess.run(["git", "commit", "-m", commit_msg], cwd=ROOT_DIR, capture_output=True, text=True)
    if commit_res.returncode != 0:
        return {"synced": False, "stage": "git_commit", "error": commit_res.stderr.strip() or commit_res.stdout.strip()}

    push_res = subprocess.run(["git", "push", "origin", "main"], cwd=ROOT_DIR, capture_output=True, text=True)
    if push_res.returncode != 0:
        return {
            "synced": False,
            "stage": "git_push",
            "committed": True,
            "commit_message": commit_msg,
            "warning": f"Committed locally, but push to origin main failed (offline/auth): {push_res.stderr.strip()}",
        }

    return {"synced": True, "stage": "pushed", "commit_message": commit_msg}


def main() -> int:
    parser = argparse.ArgumentParser(description="Record a deduplicated engine lesson and optionally sync to GitHub.")
    parser.add_argument("--id", required=True, help="Unique kebab-case lesson ID")
    parser.add_argument("--category", required=True, help="Lesson category (e.g., vfx-api, transitions, audio, audit)")
    parser.add_argument("--symptom", required=True, help="Observed symptom or failure mode")
    parser.add_argument("--root-cause", required=True, help="Underlying root cause")
    parser.add_argument("--prevention-rule", required=True, help="Permanent prevention rule")
    parser.add_argument("--episode", required=True, help="Episode ID where discovered (e.g., ep11)")
    parser.add_argument("--engine-files", nargs="+", default=[], help="Engine files updated to prevent recurrence")
    parser.add_argument("--sync-github", action="store_true", help="Verify py_compile and push engine/memory changes to origin main")
    args = parser.parse_args()

    LESSONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = load_lessons()
    entry = {
        "id": args.id.strip(),
        "category": args.category.strip(),
        "symptom": args.symptom.strip(),
        "root_cause": args.root_cause.strip(),
        "prevention_rule": args.prevention_rule.strip(),
        "episode": args.episode.strip(),
        "engine_files": [f.replace("\\", "/") for f in args.engine_files],
    }

    action, updated = upsert_lesson(data, entry)
    LESSONS_PATH.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = {
        "action": action,
        "id": entry["id"],
        "total_lessons": len(updated["lessons"]),
        "path": str(LESSONS_PATH.relative_to(ROOT_DIR)).replace("\\", "/"),
    }

    if args.sync_github:
        result["github_sync"] = sync_github(entry["id"], entry["prevention_rule"])

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
