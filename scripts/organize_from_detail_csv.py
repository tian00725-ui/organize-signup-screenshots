#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert audited signup screenshots to JPG copies and classify them into invalid/duplicate/single folders."
    )
    parser.add_argument("--root", default=".", help="Folder containing source screenshots and CSV files.")
    parser.add_argument("--detail-csv", default="报名截图识别明细.csv")
    parser.add_argument("--duplicate-csv", default="报名截图重复提交.csv")
    parser.add_argument("--manifest-csv", default="分类整理清单.csv")
    parser.add_argument("--invalid-dir", default="无效截图")
    parser.add_argument("--duplicate-dir", default="重复截图")
    parser.add_argument("--single-dir", default="单个截图")
    parser.add_argument("--invalid-prefix", default="无效")
    parser.add_argument("--no-content-duplicates", action="store_true", help="Only use name duplicates; ignore repeated SHA-256.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned counts without writing image files or manifest.")
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def safe_name(value: str) -> str:
    value = (value or "").strip()
    for ch in ("/", "\\", "\0", ":"):
        value = value.replace(ch, "_")
    return value or "未命名"


def unique_path(folder: Path, stem: str, used_names: set[str]) -> Path:
    stem = safe_name(stem)
    candidate = f"{stem}.jpg"
    if candidate not in used_names:
        used_names.add(candidate)
        return folder / candidate
    i = 2
    while True:
        candidate = f"{stem}_{i}.jpg"
        if candidate not in used_names:
            used_names.add(candidate)
            return folder / candidate
        i += 1


def convert_to_jpg(src: Path, dst: Path) -> None:
    sips = shutil.which("sips")
    if not sips:
        raise RuntimeError("sips not found; use macOS or replace this converter with a local image tool.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sips, "-s", "format", "jpeg", str(src), "--out", str(dst)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "sips conversion failed")


def jpeg_magic_ok(path: Path) -> bool:
    with path.open("rb") as f:
        return f.read(3) == b"\xff\xd8\xff"


def main() -> None:
    args = parse_args()
    root = Path(args.root).expanduser().resolve()
    detail_path = root / args.detail_csv
    dup_path = root / args.duplicate_csv
    manifest_path = root / args.manifest_csv
    folders = {
        "invalid": root / args.invalid_dir,
        "duplicate": root / args.duplicate_dir,
        "single": root / args.single_dir,
    }

    rows = read_csv(detail_path)
    if not rows:
        raise SystemExit(f"No rows found in {detail_path}")

    if dup_path.exists():
        duplicate_names = {row.get("name", "").strip() for row in read_csv(dup_path) if row.get("name")}
    else:
        by_name = Counter(row.get("chosen_name", "").strip() for row in rows if row.get("chosen_name", "").strip())
        duplicate_names = {name for name, count in by_name.items() if count > 1}

    rows_by_sha: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        sha = row.get("sha256", "").strip()
        if sha:
            rows_by_sha[sha].append(row)
    duplicate_shas = set()
    if not args.no_content_duplicates:
        duplicate_shas = {sha for sha, items in rows_by_sha.items() if len(items) > 1}

    used_by_folder = {key: set() for key in folders}
    counts = Counter()
    manifest_rows = []
    errors = []

    for row in rows:
        src = root / row["file"]
        chosen_name = row.get("chosen_name", "").strip()
        sha = row.get("sha256", "").strip()

        if not chosen_name:
            bucket = "invalid"
            stem = f"{args.invalid_prefix}_{counts['invalid'] + 1:03d}"
            reason = "无法识别图片中的人物姓名"
        elif chosen_name in duplicate_names or sha in duplicate_shas:
            bucket = "duplicate"
            stem = chosen_name
            reasons = []
            if chosen_name in duplicate_names:
                reasons.append("姓名重复")
            if sha in duplicate_shas:
                reasons.append("图片内容重复")
            reason = "；".join(reasons)
        else:
            bucket = "single"
            stem = chosen_name
            reason = "单个截图"

        dst = unique_path(folders[bucket], stem, used_by_folder[bucket])
        status = "planned" if args.dry_run else "ok"
        if not args.dry_run:
            try:
                if not src.exists():
                    raise FileNotFoundError(f"source missing: {src.name}")
                convert_to_jpg(src, dst)
                if dst.suffix.lower() != ".jpg" or not jpeg_magic_ok(dst):
                    raise RuntimeError(f"output is not a valid JPG: {dst.name}")
            except Exception as exc:
                status = f"error: {exc}"
                errors.append(status)

        counts[bucket] += 1
        manifest_rows.append({
            "original_file": row["file"],
            "target_folder": folders[bucket].name,
            "target_file": dst.name,
            "final_name": chosen_name,
            "class": bucket,
            "reason": reason,
            "status": status,
        })

    if not args.dry_run:
        with manifest_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["original_file", "target_folder", "target_file", "final_name", "class", "reason", "status"],
            )
            writer.writeheader()
            writer.writerows(manifest_rows)

    print(f"processed={len(rows)}")
    print(f"invalid={counts['invalid']}")
    print(f"duplicate={counts['duplicate']}")
    print(f"single={counts['single']}")
    print(f"dry_run={args.dry_run}")
    if not args.dry_run:
        print(f"manifest={manifest_path}")
    if errors:
        print("errors:")
        for error in errors:
            print(error)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
