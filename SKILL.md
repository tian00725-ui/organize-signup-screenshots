---
name: organize-signup-screenshots
description: Audit and organize activity/signup certificate screenshots by extracting real names from filenames or OCR, detecting duplicate submissions, flagging invalid or unreadable screenshots, converting outputs to JPG, and sorting files into invalid, duplicate, and single folders with CSV/Markdown reports. Use when Codex needs to process batches of registration screenshots, contest certificates, course completion screenshots, or similar image evidence where filenames or image text contain participant names.
---

# Organize Signup Screenshots

## Overview

Use this skill to turn a messy folder of signup/certificate screenshots into an auditable set of reports and three deliverable folders: invalid screenshots, duplicate screenshots, and single valid screenshots. Preserve originals by default; write classified JPG copies unless the user explicitly asks for destructive moves.

## Workflow

1. Inspect the folder and count image formats. Use `rg --files`, `find`, or Python `pathlib`; ignore already-created output folders.
2. OCR image text when filenames alone are insufficient. On macOS, run:

   ```bash
   swift scripts/macos_vision_ocr.swift > ocr_output.tsv
   ```

   If Vision OCR is blocked by sandboxing or unavailable, use another local OCR tool and produce the same TSV shape: `TEXT file x y width height text`.
3. Generate the audit report and detail CSV:

   ```bash
   python3 scripts/audit_signup_screenshots.py --root /path/to/screenshots
   ```

4. Review `报名截图去重报告.md`, especially `review`, `unresolved`, and same-content/different-name risks. For corrections, create an overrides CSV:

   ```csv
   file,chosen_name,note
   example.jpg,张三,manual_image_name_verified
   ```

   Then rerun the audit with `--overrides-csv 人工覆盖.csv`.
5. Organize JPG copies into the target folders:

   ```bash
   python3 scripts/organize_from_detail_csv.py --root /path/to/screenshots
   ```

6. Validate counts and formats. The organizer prints processed/invalid/duplicate/single counts and checks `.jpg` extensions plus JPEG magic bytes.

## Counting Rules

- `报名截图识别明细.csv` is the source of truth for final assignment.
- A screenshot is invalid when `chosen_name` is empty after OCR, filename extraction, and manual overrides.
- A screenshot is duplicate when its final name appears more than once, or when the file content hash appears more than once.
- If identical image content maps to different names, treat it as a duplicate-risk group and report the stricter effective count separately.
- The conservative real-data count is: total screenshots minus invalid screenshots minus duplicate surplus. For same-content/different-name groups, remove surplus entries unless the user confirms both are genuinely distinct.

## Script Outputs

- `报名截图识别明细.csv`: one row per image with filename name, OCR name, final chosen name, status, notes, and SHA-256.
- `报名截图重复提交.csv`: duplicate groups by final name.
- `报名截图去重报告.md`: human-readable counts and review lists.
- `分类整理清单.csv`: original file to classified JPG output mapping.
- Output folders default to `无效截图`, `重复截图`, and `单个截图`.

## Privacy And Safety

- Do not expose real names or screenshots outside the local machine unless the user explicitly asks.
- Prefer local OCR and local CSV reports.
- Do not delete or move originals without explicit confirmation. Classified JPG copies are the default.
- Use UTF-8 with BOM (`utf-8-sig`) for CSV files intended to open cleanly in Excel.
