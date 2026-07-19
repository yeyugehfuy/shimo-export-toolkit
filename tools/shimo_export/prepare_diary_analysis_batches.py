from __future__ import annotations

from pathlib import Path
import csv
import json
import re

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent
KB_DIR = PROJECT_ROOT / "personal_diary_kb"
DIARY_DIR = KB_DIR / "diaries"

OUT_DIR = PROJECT_ROOT / "personal_diary_analysis"
MONTHLY_DIR = OUT_DIR / "01_monthly_source"
PROMPT_DIR = OUT_DIR / "prompts"
INDEX_CSV = OUT_DIR / "monthly_index.csv"
MANIFEST_JSON = OUT_DIR / "manifest.json"
UNPARSED_TXT = OUT_DIR / "unparsed_dates.txt"
README_TXT = OUT_DIR / "00_README.txt"

DATE_PATTERNS = [
    # 2026-07-11 / 2026.7.11 / 2026年7月11日
    re.compile(r"(?<!\d)(20\d{2})\s*[.\-/年]\s*(\d{1,2})\s*[.\-/月]\s*(\d{1,2})(?:\s*日)?"),
    # 26.7.11 / 25-12-26 / 23. 9. 27
    re.compile(r"(?<!\d)(\d{2})\s*[.\-/年]\s*(\d{1,2})\s*[.\-/月]\s*(\d{1,2})(?:\s*日)?"),
]

def parse_date(text: str):
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        y, mo, d = map(int, m.groups())
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return y, mo, d
    return None

def extract_source_name(md_text: str, fallback: str) -> str:
    m = re.search(r"(?m)^- Source:\s*`(.+?)`\s*$", md_text)
    if m:
        return m.group(1).strip()
    return fallback

def extract_title(md_text: str, fallback: str) -> str:
    m = re.search(r"(?m)^#\s+(.+?)\s*$", md_text)
    if m:
        return m.group(1).strip()
    return fallback

def nonspace_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text))

def token_range(chars: int):
    # Rough planning estimate for Chinese-heavy mixed text.
    return int(chars * 0.8), int(chars * 1.3)

def write_prompts():
    PROMPT_DIR.mkdir(parents=True, exist_ok=True)

    monthly = r"""你正在分析一个人的真实月度日记。请严格基于提供的日记内容，不要虚构，也不要为了安慰而美化。

任务：
1. 总结这个月发生的主要事件和生活背景。
2. 提取反复出现的情绪、压力来源、欲望、担忧和期待。
3. 找出这个月最重要的目标，以及“说了但没做”“做了但没坚持”“真正持续行动”的区别。
4. 提取价值观线索：自由、安全感、关系、成长、体验、意义、金钱、工作等。
5. 找出这个月让他最有生命力的事情，以及最消耗他的事情。
6. 识别重复模式：触发因素 → 想法 → 情绪 → 行动 → 结果。
7. 记录重要人物、关系变化和对他的影响。
8. 找出可能的自我矛盾，例如“嘴上想要A，但行动长期选择B”。
9. 提取至少 5 条有代表性的原文证据，并标注对应日记标题/日期。
10. 输出“本月值得长期记住的信息”，供未来个人AI更新长期画像。

输出结构：
# 月度概览
# 主要事件
# 情绪与压力
# 目标与行动
# 价值观线索
# 有生命力 / 消耗能量
# 重复模式
# 人际关系
# 自我矛盾
# 原文证据
# 长期记忆候选
# 下个月继续观察的问题
"""
    yearly = r"""你将收到同一个人的 12 个月度总结（可能不足 12 个月）。请做年度纵向分析。

重点：
1. 这一年最重要的主题是什么？
2. 年初和年末的他有什么变化？
3. 哪些问题反复出现但没有解决？
4. 哪些能力、习惯或认知真正成长了？
5. 哪些目标只是反复许愿，哪些目标真的转化为行动？
6. 工作、金钱、关系、健康、自由、意义感分别发生了什么变化？
7. 找出全年最稳定的价值观，以及发生变化的价值观。
8. 找出至少 5 个“长期行为模式”。
9. 给出证据来源，标注月份。
10. 输出一份可供长期个人AI保存的“年度人格与人生状态更新”。

不要做空泛鸡汤，不要诊断心理疾病，不要把推测写成事实。
"""
    final_prompt = r"""你将收到一个人跨多年的年度总结与部分原始证据。你的任务不是给他贴标签，而是建立一个可持续更新的“个人成长模型”。

请回答：
1. 他长期最核心的价值观是什么？按稳定程度排序。
2. 他真正追求的生活是什么？哪些是表层愿望，哪些是底层需求？
3. 他反复陷入困境的模式是什么？触发条件是什么？
4. 他在哪些环境下最有生命力？哪些环境长期消耗他？
5. 他做重大决定时常见的偏差是什么？
6. 他的目标和实际行动之间有哪些长期差距？
7. 哪些兴趣和主题跨多年反复出现，可能是真正长期方向？
8. 他最重要的优势、限制、盲点分别是什么？必须给证据。
9. 哪些问题目前无法确定，需要未来继续观察？
10. 生成“长期个人AI档案”，分成：
   - 稳定事实
   - 稳定偏好
   - 核心价值观
   - 长期目标
   - 反复模式
   - 重要关系
   - 风险提醒
   - 未来观察问题

要求：
- 明确区分事实、推断和不确定性。
- 任何重大结论都要有跨时间证据。
- 不要迎合，不要神化AI，不要替本人做最终人生决定。
"""
    (PROMPT_DIR / "monthly_summary_prompt.txt").write_text(monthly, encoding="utf-8")
    (PROMPT_DIR / "yearly_summary_prompt.txt").write_text(yearly, encoding="utf-8")
    (PROMPT_DIR / "final_life_model_prompt.txt").write_text(final_prompt, encoding="utf-8")

def main():
    print("=" * 72)
    print("Prepare Personal Diary Analysis Batches")
    print("=" * 72)

    if not DIARY_DIR.exists():
        print(f"ERROR: diary markdown folder not found: {DIARY_DIR}")
        input("\nPress Enter to exit...")
        return

    docs = sorted(DIARY_DIR.glob("*.md"))
    if not docs:
        print(f"ERROR: no markdown diaries found in: {DIARY_DIR}")
        input("\nPress Enter to exit...")
        return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MONTHLY_DIR.mkdir(parents=True, exist_ok=True)
    write_prompts()

    groups = {}
    unparsed = []

    for i, path in enumerate(docs, 1):
        text = path.read_text(encoding="utf-8", errors="replace")
        source_name = extract_source_name(text, path.name)
        title = extract_title(text, path.stem)

        parsed = parse_date(source_name) or parse_date(title) or parse_date(path.name)
        if parsed is None:
            unparsed.append({
                "file": path.name,
                "source": source_name,
                "title": title,
            })
            key = "UNPARSED"
            date_key = None
        else:
            y, m, d = parsed
            key = f"{y:04d}-{m:02d}"
            date_key = f"{y:04d}-{m:02d}-{d:02d}"

        item = {
            "path": path,
            "text": text,
            "source": source_name,
            "title": title,
            "date": date_key,
        }
        groups.setdefault(key, []).append(item)

    # Sort each month by parsed date, then filename.
    for key, items in groups.items():
        items.sort(key=lambda x: ((x["date"] or "9999-99-99"), x["source"]))

    rows = []
    total_chars = 0

    for key in sorted(k for k in groups if k != "UNPARSED"):
        items = groups[key]
        bundle_parts = [
            f"# Monthly Diary Source Bundle: {key}",
            "",
            f"Diary count: {len(items)}",
            "",
            "IMPORTANT: The following is raw personal diary source material.",
            "Keep dates/titles when citing evidence.",
            "",
            "=" * 72,
            "",
        ]

        month_chars = 0
        for idx, item in enumerate(items, 1):
            body = item["text"].strip()
            c = nonspace_chars(body)
            month_chars += c
            bundle_parts.extend([
                f"\n\n## ENTRY {idx}/{len(items)}",
                f"Date: {item['date'] or 'unknown'}",
                f"Title: {item['title']}",
                f"Source: {item['source']}",
                "",
                body,
                "",
                "=" * 72,
            ])

        out_path = MONTHLY_DIR / f"{key}.md"
        out_path.write_text("\n".join(bundle_parts), encoding="utf-8")

        low, high = token_range(month_chars)
        rows.append({
            "month": key,
            "diary_count": len(items),
            "nonspace_chars": month_chars,
            "rough_tokens_low": low,
            "rough_tokens_high": high,
            "bundle_file": str(out_path.relative_to(OUT_DIR)).replace("\\", "/"),
        })
        total_chars += month_chars
        print(f"[{key}] diaries={len(items):3d} | chars={month_chars:7d} | tokens~{low:,}-{high:,}")

    # Put unparsed diaries in one separate bundle, never silently discard them.
    if "UNPARSED" in groups:
        items = groups["UNPARSED"]
        bundle_parts = [
            "# Unparsed-date Diary Source Bundle",
            "",
            f"Diary count: {len(items)}",
            "",
            "These diaries had no date that the script could confidently parse.",
            "",
            "=" * 72,
            "",
        ]
        chars = 0
        for idx, item in enumerate(items, 1):
            body = item["text"].strip()
            chars += nonspace_chars(body)
            bundle_parts.extend([
                f"\n\n## ENTRY {idx}/{len(items)}",
                f"Title: {item['title']}",
                f"Source: {item['source']}",
                "",
                body,
                "",
                "=" * 72,
            ])

        p = MONTHLY_DIR / "UNPARSED.md"
        p.write_text("\n".join(bundle_parts), encoding="utf-8")
        low, high = token_range(chars)
        rows.append({
            "month": "UNPARSED",
            "diary_count": len(items),
            "nonspace_chars": chars,
            "rough_tokens_low": low,
            "rough_tokens_high": high,
            "bundle_file": str(p.relative_to(OUT_DIR)).replace("\\", "/"),
        })
        total_chars += chars

    with INDEX_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "month",
                "diary_count",
                "nonspace_chars",
                "rough_tokens_low",
                "rough_tokens_high",
                "bundle_file",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    UNPARSED_TXT.write_text(
        "\n".join(
            f"{x['source']} | {x['title']} | {x['file']}"
            for x in unparsed
        ) or "None",
        encoding="utf-8",
    )

    low_total, high_total = token_range(total_chars)
    manifest = {
        "markdown_diaries_found": len(docs),
        "months_created": len([r for r in rows if r["month"] != "UNPARSED"]),
        "unparsed_diaries": len(unparsed),
        "total_nonspace_chars_in_bundles": total_chars,
        "rough_token_estimate": {
            "low": low_total,
            "high": high_total,
            "note": "Planning estimate only. Exact token count depends on the chosen model/tokenizer.",
        },
    }
    MANIFEST_JSON.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    readme = f"""PERSONAL DIARY ANALYSIS WORKSPACE
=================================

Source:
{DIARY_DIR}

Prepared:
- Monthly source bundles: {MONTHLY_DIR}
- Monthly index: {INDEX_CSV}
- Prompt templates: {PROMPT_DIR}
- Unparsed date list: {UNPARSED_TXT}

Current totals:
- Markdown diaries: {len(docs)}
- Monthly bundles: {manifest['months_created']}
- Unparsed dates: {len(unparsed)}
- Rough source token range: {low_total:,} - {high_total:,}

Recommended analysis order:
1. Use prompts/monthly_summary_prompt.txt on each file in 01_monthly_source.
2. Save each result as one monthly summary.
3. Combine 12 monthly summaries into a yearly summary using yearly_summary_prompt.txt.
4. Combine yearly summaries using final_life_model_prompt.txt.
5. Keep the raw diaries unchanged. The summaries are derived layers, not replacements.
6. Process images later as a separate visual-analysis pass. Do not spend visual-model tokens on all images blindly.

Privacy:
- This script only prepares local files.
- It does not call any AI API.
- It does not upload anything.
"""
    README_TXT.write_text(readme, encoding="utf-8")

    print("\n" + "=" * 72)
    print("DONE")
    print(f"Markdown diaries : {len(docs)}")
    print(f"Monthly bundles  : {manifest['months_created']}")
    print(f"Unparsed dates   : {len(unparsed)}")
    print(f"Token estimate   : {low_total:,} - {high_total:,}")
    print(f"Analysis folder  : {OUT_DIR}")
    print("=" * 72)
    input("\nPress Enter to exit...")

if __name__ == "__main__":
    main()
