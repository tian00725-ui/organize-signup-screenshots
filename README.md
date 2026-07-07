# 报名截图整理工具

把一堆杂乱的报名/证书截图，自动识别姓名、去重、分类输出。

适合：老师收证书截图、HR 收报名表、培训班收作业、社群活动收凭证。

![工具流程](demo/flowchart.png)

## 它能做什么

你收到的截图通常是这样的：

```
screenshots/
├── 微信图片_20260701120001.png
├── mmexport1751420401.jpg
├── 李四.png
├── 王五.jpg
├── Screenshot_20260701.png
└── ...（还有几十张）
```

运行这个工具后，会自动生成：

```
screenshots/
├── 单个截图/          ← 有效且不重复的
├── 重复截图/          ← 同一个人交了多次
├── 无效截图/          ← 识别不出姓名的
├── 报名截图识别明细.csv
├── 报名截图重复提交.csv
└── 报名截图去重报告.md
```

## 效果

- 识别方式：**文件名优先** → 文件名读不出时，**本地 OCR 读图内姓名**
- 重复判断：**按姓名** + **按文件内容 SHA-256** 双重检查
- 隐私安全：OCR 调用 macOS 原生 Vision，**完全本地，不上传**
- 默认**不删除原图**，只生成分类后的 JPG 副本

## 环境要求

- macOS（OCR 基于 Apple Vision）
- Python 3

## 快速开始

### 1. 把截图放进一个文件夹

```bash
mkdir screenshots
cp *.png *.jpg *.webp screenshots/
```

### 2. 运行 OCR 扫描

```bash
swift scripts/macos_vision_ocr.swift > ocr_output.tsv
```

如果只想扫部分图片，可以：

```bash
swift scripts/macos_vision_ocr.swift 张三.png 李四.png > ocr_output.tsv
```

### 3. 生成审计报告

```bash
python3 scripts/audit_signup_screenshots.py --root ./screenshots
```

运行后会输出：

```
images=30
recognized=28
unresolved=2
review=3
report=screenshots/报名截图去重报告.md
```

### 4. 检查报告，必要时人工修正

打开 `报名截图去重报告.md`，重点看 **unresolved** 和 **review** 两类。

如果有识别错的，创建一个覆盖文件：

```csv
file,chosen_name,note
mmexport1751420401.jpg,张三,manual_image_name_verified
```

重新运行：

```bash
python3 scripts/audit_signup_screenshots.py --root ./screenshots --overrides-csv 人工覆盖.csv
```

### 5. 分类输出

```bash
python3 scripts/organize_from_detail_csv.py --root ./screenshots
```

输出：

```
processed=30
invalid=2
duplicate=5
single=23
```

## 输出说明

| 文件/文件夹 | 用途 |
|------------|------|
| `报名截图识别明细.csv` | 每张图：文件名、OCR 姓名、最终姓名、状态、备注、SHA-256 |
| `报名截图重复提交.csv` | 按姓名分组的重复提交记录 |
| `报名截图去重报告.md` | 人类可读的统计和复核清单 |
| `分类整理清单.csv` | 原图 → 分类输出 JPG 的映射表 |
| `单个截图/` | 有效且唯一的截图 |
| `重复截图/` | 重复提交的截图 |
| `无效截图/` | 无法识别姓名的截图 |

## 常见问题

**Q：OCR 识别错了怎么办？**  
A：用覆盖文件指定正确姓名，重新运行审计即可。

**Q：Windows 能用吗？**  
A：OCR 脚本用了 macOS 原生 Vision，Windows 不能直接跑。但你可以把 `audit_signup_screenshots.py` 的 OCR 输入换成其他 TSV 格式 OCR 结果。

**Q：会不会泄露隐私？**  
A：不会。OCR 和文件处理都在本地完成，不上传任何图片或姓名。

**Q：原图会被删除或移动吗？**  
A：默认不会。工具只生成 JPG 副本进行分类。

## 协议

MIT
