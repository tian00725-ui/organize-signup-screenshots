#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
CJK = r"\u3400-\u9fff"
NAME_RE = re.compile(rf"^[{CJK}]{{2,5}}$")
CHINESE_RUN_RE = re.compile(rf"[{CJK}]{{2,8}}")
GENERIC_PREFIXES = ("微信图片", "mmexport", "IMG_", "Screenshot_", "截屏", "屏幕截图")
FILENAME_EXCLUDE = ("图片", "合格证书", "证书", "证明", "报名", "成功", "截图")
OCR_EXCLUDE = {
    "AI大学堂",
    "实践认证",
    "挑战证明",
    "提交作品",
    "查看我的作品",
    "颁发时间",
    "基础体验",
    "进阶挑战",
    "已完成",
    "报名成功",
    "合格证书",
    "结业证书",
    "完成证明",
}
NAME_CHAR_MAP = str.maketrans({"黃": "黄", "奧": "奥"})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit signup/certificate screenshots and produce detail, duplicate, and Markdown reports."
    )
    parser.add_argument("--root", default=".", help="Folder containing source screenshots.")
    parser.add_argument("--ocr-tsv", default="ocr_output.tsv", help="OCR TSV relative to root.")
    parser.add_argument("--overrides-csv", help="Optional CSV: file,chosen_name,note.")
    parser.add_argument("--detail-csv", default="报名截图识别明细.csv")
    parser.add_argument("--duplicate-csv", default="报名截图重复提交.csv")
    parser.add_argument("--report-md", default="报名截图去重报告.md")
    return parser.parse_args()


def normalize_name(name: str) -> str:
    return (name or "").strip().translate(NAME_CHAR_MAP)


def clean_text(text: str) -> str:
    return re.sub(r"\s+", "", (text or "").strip())


def images(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def filename_name(path: Path) -> str:
    stem = path.stem.strip()
    if not stem or stem.startswith(GENERIC_PREFIXES):
        return ""
    if re.fullmatch(r"[0-9\s()._-]+", stem):
        return ""
    if re.fullmatch(r"[0-9a-fA-F-]{24,80}", stem):
        return ""

    s = re.sub(r"(?:[_\-\s]?第[0-9一二三四五六七八九十]+次)$", "", stem)
    s = re.sub(r"[_\-\s]*(?:图片|截图|合格证书|证书|证明)(?:[_\-\s]*[0-9]+)?$", "", s)
    s = re.sub(r"[_\-\s]*[0-9]+$", "", s)
    s = re.sub(r"^[0-9]+[._\-\s]*", "", s)

    runs = CHINESE_RUN_RE.findall(s)
    candidates = []
    for run in runs:
        if any(marker in run for marker in FILENAME_EXCLUDE):
            continue
        if 2 <= len(run) <= 5:
            candidates.append(run)
    return normalize_name(candidates[-1]) if candidates else ""


def read_ocr(path: Path) -> dict[str, list[dict[str, object]]]:
    by_file: dict[str, list[dict[str, object]]] = defaultdict(list)
    if not path.exists():
        return by_file
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        for row in reader:
            if not row or row[0] != "TEXT" or len(row) < 7:
                continue
            try:
                x, y, w, h = map(float, row[2:6])
            except ValueError:
                continue
            text = clean_text(row[6])
            by_file[Path(row[1]).name].append({"x": x, "y": y, "w": w, "h": h, "text": text})
    for lines in by_file.values():
        lines.sort(key=lambda item: float(item["y"]), reverse=True)
    return by_file


def is_name_candidate(text: str, x: float, w: float) -> bool:
    if not NAME_RE.fullmatch(text):
        return False
    if any(marker in text for marker in OCR_EXCLUDE):
        return False
    center = x + w / 2
    return 0.20 <= center <= 0.80


def ocr_name(lines: list[dict[str, object]]) -> str:
    candidates = []
    for line in lines:
        text = normalize_name(str(line["text"]))
        x = float(line["x"])
        y = float(line["y"])
        w = float(line["w"])
        if not is_name_candidate(text, x, w):
            continue
        center = x + w / 2
        score = abs(center - 0.5) + abs(y - 0.58) * 0.35
        if len(text) in (2, 3):
            score -= 0.05
        candidates.append((score, text))
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1] if candidates else ""


def read_overrides(path: Path | None) -> dict[str, tuple[str, str]]:
    if not path or not path.exists():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        return {
            row["file"].strip(): (normalize_name(row.get("chosen_name", "")), row.get("note", "manual_override"))
            for row in rows
            if row.get("file") and row.get("chosen_name")
        }


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    root = Path(args.root).expanduser().resolve()
    ocr = read_ocr(root / args.ocr_tsv)
    overrides = read_overrides(Path(args.overrides_csv).expanduser().resolve() if args.overrides_csv else None)
    img_paths = images(root)

    rows = []
    sha_groups: dict[str, list[str]] = defaultdict(list)
    for path in img_paths:
        sha = file_sha256(path)
        sha_groups[sha].append(path.name)
        f_name = filename_name(path)
        o_name = ocr_name(ocr.get(path.name, []))
        manual = overrides.get(path.name)
        if manual:
            chosen, note = manual
            source = "manual"
        else:
            chosen = f_name or o_name
            note = ""
            source = "filename" if f_name else ("ocr" if o_name else "")

        status = "ok" if chosen else "unresolved"
        notes = []
        if note:
            notes.append(note)
        if f_name and o_name and normalize_name(f_name) != normalize_name(o_name):
            status = "review"
            notes.append("filename_ocr_mismatch")
        if not o_name:
            notes.append("no_ocr_name")

        rows.append({
            "file": path.name,
            "filename_name": f_name,
            "ocr_name": o_name,
            "chosen_name": chosen,
            "source": source,
            "status": status,
            "notes": ";".join(notes),
            "sha256": sha,
        })

    by_name: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["chosen_name"]:
            by_name[row["chosen_name"]].append(row)
    duplicate_groups = {name: items for name, items in by_name.items() if len(items) > 1}

    by_file = {row["file"]: row for row in rows}
    exact_duplicate_groups = {sha: files for sha, files in sha_groups.items() if len(files) > 1}
    exact_duplicate_different_names = {}
    for sha, files in exact_duplicate_groups.items():
        assigned_names = {by_file[file]["chosen_name"] for file in files if by_file[file]["chosen_name"]}
        if len(assigned_names) > 1:
            exact_duplicate_different_names[sha] = files

    detail_path = root / args.detail_csv
    dup_path = root / args.duplicate_csv
    report_path = root / args.report_md

    write_csv(
        detail_path,
        ["file", "filename_name", "ocr_name", "chosen_name", "source", "status", "notes", "sha256"],
        rows,
    )

    duplicate_rows = []
    for name, items in sorted(duplicate_groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        duplicate_rows.append({
            "name": name,
            "count": str(len(items)),
            "files": " | ".join(item["file"] for item in items),
            "statuses": " | ".join(item["status"] for item in items),
            "sources": " | ".join(item["source"] for item in items),
        })
    write_csv(dup_path, ["name", "count", "files", "statuses", "sources"], duplicate_rows)

    unresolved = [row for row in rows if not row["chosen_name"]]
    review = [row for row in rows if row["status"] == "review"]
    recognized = [row for row in rows if row["chosen_name"]]
    ocr_named = [row for row in rows if row["ocr_name"]]
    filename_only = [row for row in rows if row["chosen_name"] and row["source"] == "filename" and not row["ocr_name"]]
    duplicate_name_surplus = sum(len(items) - 1 for items in duplicate_groups.values())
    same_content_cross_name_surplus = 0
    for files in exact_duplicate_different_names.values():
        names = {by_file[file]["chosen_name"] for file in files if by_file[file]["chosen_name"]}
        same_content_cross_name_surplus += max(0, len(names) - 1)
    effective_count = len(recognized) - duplicate_name_surplus - same_content_cross_name_surplus

    lines = [
        "# 报名截图去重报告",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 图片总数：{len(img_paths)}",
        f"- 已识别/可归属截图：{len(recognized)}",
        f"- 其中图内 OCR 读到姓名：{len(ocr_named)}",
        f"- 仅能按文件名归属：{len(filename_only)}",
        f"- 未能自动确认姓名：{len(unresolved)}",
        f"- 去重后人数（按姓名）：{len(by_name)}",
        f"- 重复提交姓名数：{len(duplicate_groups)}",
        f"- 重复提交截图数（按姓名组）：{sum(len(v) for v in duplicate_groups.values())}",
        f"- 文件名与 OCR 姓名不一致、需复核：{len(review)}",
        f"- 完全相同文件内容重复组：{len(exact_duplicate_groups)}",
        f"- 完全相同文件但归属姓名不同：{len(exact_duplicate_different_names)}",
        f"- 保守有效数据数：{effective_count}",
        "",
        "> 统计口径：优先使用文件名姓名；文件名无法判断时使用 OCR 姓名；人工覆盖优先级最高。同图不同名按风险重复扣减。",
        "",
        "## 重复提交名单",
        "",
    ]
    if duplicate_groups:
        lines.extend(["| 姓名 | 次数 | 文件 |", "|---|---:|---|"])
        for name, items in sorted(duplicate_groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            lines.append(f"| {name} | {len(items)} | {'<br>'.join(item['file'] for item in items)} |")
    else:
        lines.append("未发现按姓名归并后的重复提交。")

    lines.extend(["", "## 需要复核：文件名与 OCR 不一致", ""])
    if review:
        lines.extend(["| 文件 | 文件名姓名 | OCR 姓名 | 当前归属 |", "|---|---|---|---|"])
        for row in review:
            lines.append(f"| {row['file']} | {row['filename_name']} | {row['ocr_name']} | {row['chosen_name']} |")
    else:
        lines.append("无。")

    lines.extend(["", "## 无法自动确认姓名", ""])
    lines.extend([f"- {row['file']}" for row in unresolved] or ["无。"])

    lines.extend(["", "## 完全相同文件内容重复", ""])
    if exact_duplicate_groups:
        for files in exact_duplicate_groups.values():
            assigned = [f"{file}（{by_file[file]['chosen_name'] or '未归属'}）" for file in files]
            lines.append(f"- {' | '.join(assigned)}")
    else:
        lines.append("未发现 SHA-256 完全一致的重复图片文件。")

    lines.extend(["", "## 同图不同名风险", ""])
    if exact_duplicate_different_names:
        for files in exact_duplicate_different_names.values():
            assigned = [f"{file}（{by_file[file]['chosen_name']}）" for file in files]
            lines.append(f"- {' | '.join(assigned)}")
    else:
        lines.append("无。")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"images={len(img_paths)}")
    print(f"recognized={len(recognized)}")
    print(f"unique_names={len(by_name)}")
    print(f"effective_count={effective_count}")
    print(f"unresolved={len(unresolved)}")
    print(f"review={len(review)}")
    print(f"duplicate_names={len(duplicate_groups)}")
    print(f"exact_duplicate_groups={len(exact_duplicate_groups)}")
    print(f"exact_duplicate_different_names={len(exact_duplicate_different_names)}")
    print(f"report={report_path}")
    print(f"detail={detail_path}")
    print(f"duplicates={dup_path}")


if __name__ == "__main__":
    main()
