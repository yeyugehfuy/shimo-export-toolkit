from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent

ANALYSIS_DIR = PROJECT_ROOT / "personal_diary_analysis"
MONTHLY_SOURCE_DIR = ANALYSIS_DIR / "01_monthly_source"

WORK_DIR = ANALYSIS_DIR / "codex_work_final_v2"
CHUNK_SOURCE_DIR = WORK_DIR / "chunk_sources"
CHUNK_SUMMARY_DIR = ANALYSIS_DIR / "02_chunk_summaries_codex_final_v2"
MONTHLY_DIR = ANALYSIS_DIR / "03_monthly_summaries_codex_final_v2"
YEARLY_DIR = ANALYSIS_DIR / "04_yearly_summaries_codex_final_v2"
FINAL_DIR = ANALYSIS_DIR / "05_final_life_model_codex_final_v2"
COLA_DIR = ANALYSIS_DIR / "06_cola_ready_codex_final_v2"
LOG_DIR = ANALYSIS_DIR / "logs"

# Do not hard-code a model name. Codex will use the model available to your
# signed-in ChatGPT account. We only control reasoning effort per stage.
CHUNK_LIMIT = 40000

CHUNK_PROMPT = """你正在分析我的真实私人日记。
只读取我明确指定的文件，不扫描其他私人文件。
严格基于原文，不虚构、不迎合、不做心理疾病诊断。

输出一份高信息密度 Markdown 摘要，尽量控制在约 1500～2500 个中文字符：
1. 主要事件与生活背景
2. 情绪、压力、欲望、担忧
3. 目标与行动：真正行动 / 反复计划未执行 / 中断
4. 价值观线索：自由、安全感、关系、成长、体验、意义、金钱、工作、自主性
5. 最有生命力与最消耗能量的事情
6. 重复模式：触发 → 想法 → 情绪 → 行动 → 结果
7. 重要人物与关系
8. 自我矛盾与言行差距
9. 至少5条带日期或标题的原文证据
10. 长期记忆候选与仍需验证的问题

明确区分：事实 / 本人表达 / 推断 / 不确定。
只输出最终 Markdown。
"""

MONTHLY_PROMPT = """请读取我指定的本月全部“分块摘要文件”，综合去重并生成月度人生档案。
严格基于证据，输出 Markdown：

# 月度概览
# 主要事件
# 情绪与压力
# 目标与行动
# 价值观线索
# 有生命力的事情
# 消耗能量的事情
# 重复模式
# 人际关系
# 自我矛盾与言行差距
# 关键原文证据
# 本月变化
# 长期记忆候选
# 未来继续观察的问题

明确区分事实、本人表达、推断和不确定。不要空泛鸡汤。
只输出最终 Markdown。
"""

YEARLY_PROMPT = """请读取我指定的这一年全部月度人生档案，生成年度人生档案。
重大结论需要跨月份证据，不要把短期情绪当永久人格。

输出 Markdown：
# 年度一句话主题
# 年度重要事件与阶段
# 年初到年末的变化
# 长期情绪与压力模式
# 工作与事业
# 金钱与安全感
# 关系与连接
# 健康与生活方式
# 自由、自主与意义感
# 目标与实际行动
# 反复出现但尚未解决的问题
# 真正获得的成长
# 稳定价值观
# 发生变化的价值观
# 至少5个长期行为模式
# 关键月份与证据
# 值得长期AI记住的年度更新
# 下一年继续观察的问题

明确区分事实、推断、不确定。只输出最终 Markdown。
"""

FINAL_PROMPT = """请读取我指定的全部年度人生档案，建立可持续更新的《长期个人成长模型》。
重大结论尽量提供跨年份证据，不迎合、不做心理疾病诊断、不替我做最终人生决定。

输出 Markdown：
# 1. 我是谁：稳定事实与长期背景
# 2. 核心价值观
# 3. 我真正追求的生活：表层愿望 vs 底层需求
# 4. 最有生命力的环境与事情
# 5. 长期消耗我的环境与事情
# 6. 反复陷入困境的模式：触发→想法→情绪→行动→结果→如何打断
# 7. 目标与行动之间的长期差距
# 8. 跨多年反复出现的兴趣、主题与潜在方向
# 9. 优势（给证据）
# 10. 限制与盲点（给证据，标注推断）
# 11. 工作与事业方向线索（给证据支持度，不替我拍板）
# 12. 关系与连接模式
# 13. 金钱、安全感、自由之间的关系
# 14. 健康与生活方式模式
# 15. 重要转折点
# 16. 仍然无法确定的问题
# 17. 长期AI应该记住什么
## 稳定事实
## 稳定偏好
## 核心价值观
## 长期目标
## 反复模式
## 重要关系
## 风险提醒
## 未来观察问题
# 18. 给未来自己的10个高价值问题

明确区分：事实 / 本人表达 / 推断 / 不确定。
只输出最终 Markdown。
"""


def safe_rel(path: Path) -> str:
    return str(path.relative_to(PROJECT_ROOT)).replace("\\", "/")


def split_text(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    parts = re.split(r"(?=^## ENTRY\s+\d+/\d+)", text, flags=re.MULTILINE)
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        parts = [text]

    units = []
    for part in parts:
        if len(part) <= limit:
            units.append(part)
        else:
            for i in range(0, len(part), limit):
                units.append(part[i:i + limit])

    chunks, current = [], ""
    for unit in units:
        candidate = unit if not current else current + "\n\n" + unit
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = unit
    if current:
        chunks.append(current)
    return chunks


def find_codex_launcher():
    """Return a launch command that works with npm-installed Codex on Windows."""
    codex_path = shutil.which("codex.cmd") or shutil.which("codex.exe") or shutil.which("codex")
    if not codex_path:
        raise RuntimeError("Codex CLI was not found in PATH.")

    suffix = Path(codex_path).suffix.lower()
    if os.name == "nt" and suffix in {".cmd", ".bat"}:
        comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
        return codex_path, comspec

    return codex_path, None


def run_codex(prompt: str, output_file: Path, effort: str) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)

    codex_path, comspec = find_codex_launcher()

    codex_args = [
        codex_path,
        "exec",
        "--sandbox", "read-only",
        "--skip-git-repo-check",
        "-c", f"model_reasoning_effort={effort}",
        "--output-last-message", str(output_file),
        "--",
        prompt,
    ]

    if comspec:
        command_line = subprocess.list2cmdline(codex_args)
        cmd = [comspec, "/d", "/s", "/c", command_line]
    else:
        cmd = codex_args

    print(f"    [CODEX] reasoning={effort}")
    print(f"    [CODEX] launcher={codex_path}")

    result = subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )

    if result.returncode != 0:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log = LOG_DIR / "codex_final_v3_last_error.txt"
        log.write_text(
            "COMMAND:\n" + subprocess.list2cmdline(cmd)
            + "\n\nCODEX PATH:\n" + str(codex_path)
            + "\n\nSTDOUT:\n" + (result.stdout or "")
            + "\n\nSTDERR:\n" + (result.stderr or ""),
            encoding="utf-8",
        )
        raise RuntimeError(
            f"Codex failed with exit code {result.returncode}. See: {log}"
        )

    if not output_file.exists() or output_file.stat().st_size == 0:
        raise RuntimeError(f"Codex returned no final output: {output_file}")


def test_codex() -> None:
    test_out = WORK_DIR / "_codex_test.txt"
    test_out.parent.mkdir(parents=True, exist_ok=True)
    if test_out.exists():
        test_out.unlink()

    print("[TEST] Testing your signed-in Codex...")
    run_codex(
        "只回复两个字母：OK。不要读取项目中的任何文件。",
        test_out,
        "low",
    )
    result = test_out.read_text(encoding="utf-8", errors="replace").strip()
    print(f"[TEST RESULT] {result[:100]}")
    if "OK" not in result.upper():
        raise RuntimeError("Codex test did not return OK.")
    print("[TEST] Codex is ready.\n")


def prepare_month_chunks(month_file: Path) -> list[Path]:
    month = month_file.stem
    out_dir = CHUNK_SOURCE_DIR / month
    out_dir.mkdir(parents=True, exist_ok=True)

    text = month_file.read_text(encoding="utf-8", errors="replace")
    chunks = split_text(text)

    paths = []
    for i, chunk in enumerate(chunks, 1):
        path = out_dir / f"part_{i:03d}.md"
        if not path.exists():
            path.write_text(chunk, encoding="utf-8")
        paths.append(path)
    return paths


def analyze_month(month_file: Path) -> Path:
    month = month_file.stem
    monthly_out = MONTHLY_DIR / f"{month}.md"

    if monthly_out.exists() and monthly_out.stat().st_size > 100:
        print(f"[SKIP MONTH] {month}")
        return monthly_out

    chunk_sources = prepare_month_chunks(month_file)
    month_summary_dir = CHUNK_SUMMARY_DIR / month
    month_summary_dir.mkdir(parents=True, exist_ok=True)

    print(f"[MONTH] {month}: {len(chunk_sources)} chunk(s)")
    summaries = []

    for idx, chunk_file in enumerate(chunk_sources, 1):
        out = month_summary_dir / f"part_{idx:03d}.md"
        summaries.append(out)

        if out.exists() and out.stat().st_size > 100:
            print(f"  [SKIP CHUNK] {idx}/{len(chunk_sources)}")
            continue

        prompt = (
            CHUNK_PROMPT
            + "\n\n请读取且只读取这个日记分块文件：\n"
            + safe_rel(chunk_file)
        )

        print(f"  [CHUNK] {idx}/{len(chunk_sources)}")
        run_codex(prompt, out, "low")
        print(f"  [SAVED] {safe_rel(out)}")

    files_text = "\n".join(f"- {safe_rel(p)}" for p in summaries)
    prompt = MONTHLY_PROMPT + "\n\n请读取以下分块摘要文件：\n" + files_text

    print(f"  [MONTHLY] {month}")
    run_codex(prompt, monthly_out, "medium")
    print(f"  [SAVED MONTH] {safe_rel(monthly_out)}")
    return monthly_out


def analyze_year(year: str, month_files: list[Path]) -> Path:
    out = YEARLY_DIR / f"{year}.md"
    if out.exists() and out.stat().st_size > 100:
        print(f"[SKIP YEAR] {year}")
        return out

    files_text = "\n".join(f"- {safe_rel(p)}" for p in month_files)
    prompt = YEARLY_PROMPT + "\n\n请读取以下月度档案：\n" + files_text

    print(f"[YEARLY] {year}")
    run_codex(prompt, out, "medium")
    return out


def analyze_final(year_files: list[Path]) -> Path:
    out = FINAL_DIR / "我的长期个人成长模型.md"
    if out.exists() and out.stat().st_size > 100:
        print("[SKIP FINAL] final model already exists")
        return out

    files_text = "\n".join(f"- {safe_rel(p)}" for p in year_files)
    prompt = FINAL_PROMPT + "\n\n请读取以下年度档案：\n" + files_text

    print("[FINAL] Building long-term life model")
    run_codex(prompt, out, "high")
    return out


def build_cola_package(final_file: Path, year_files: list[Path], month_files: list[Path]):
    if COLA_DIR.exists():
        shutil.rmtree(COLA_DIR)

    (COLA_DIR / "01_final").mkdir(parents=True, exist_ok=True)
    (COLA_DIR / "02_yearly").mkdir(parents=True, exist_ok=True)
    (COLA_DIR / "03_monthly").mkdir(parents=True, exist_ok=True)

    shutil.copy2(final_file, COLA_DIR / "01_final" / final_file.name)
    for p in year_files:
        shutil.copy2(p, COLA_DIR / "02_yearly" / p.name)
    for p in month_files:
        shutil.copy2(p, COLA_DIR / "03_monthly" / p.name)

    (COLA_DIR / "00_给Cola先读我.md").write_text(
        """# 给 Cola 使用的个人日记分析包

读取顺序：
1. `01_final/我的长期个人成长模型.md`
2. `02_yearly/`
3. 需要追溯时再读 `03_monthly/`

规则：
- 这些内容是可更新的分析，不是绝对真理。
- 重大结论应回查年度/月度证据。
- 区分事实、本人表达、AI推断与不确定性。
- 新日记可以推翻或修正旧结论。
- 不替本人做最终人生决定。
""",
        encoding="utf-8",
    )


def main() -> int:
    print("=" * 76)
    print("Codex Plus - Full Diary Analysis FINAL V3")
    print("=" * 76)
    print("Chunk reasoning  : low")
    print("Monthly/yearly   : medium")
    print("Final life model : high")
    print("Resume           : enabled")
    print()

    if shutil.which("codex") is None:
        print("ERROR: Codex CLI not found.")
        return 1

    month_sources = sorted(MONTHLY_SOURCE_DIR.glob("20??-??.md"))
    if not month_sources:
        print(f"ERROR: No monthly source files in {MONTHLY_SOURCE_DIR}")
        return 1

    try:
        test_codex()
    except Exception as e:
        print(f"[TEST FAILED] {e}")
        return 2

    completed_months = []
    for idx, source in enumerate(month_sources, 1):
        print("\n" + "=" * 76)
        print(f"[{idx}/{len(month_sources)}] {source.stem}")
        print("=" * 76)
        try:
            completed_months.append(analyze_month(source))
        except Exception as e:
            print(f"[FAILED] {source.stem}: {e}")
            print("Re-run the same BAT later. Completed outputs will be skipped.")
            return 3

    year_groups = {}
    for p in completed_months:
        year_groups.setdefault(p.stem[:4], []).append(p)

    year_files = []
    for year in sorted(year_groups):
        year_files.append(analyze_year(year, sorted(year_groups[year])))

    final_file = analyze_final(year_files)
    build_cola_package(final_file, year_files, completed_months)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "codex_final_last_run.json").write_text(
        json.dumps(
            {
                "status": "complete",
                "months": len(completed_months),
                "years": len(year_files),
                "final_file": str(final_file),
                "cola_folder": str(COLA_DIR),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 76)
    print("ALL DONE")
    print(f"Monthly summaries : {len(completed_months)}")
    print(f"Yearly summaries  : {len(year_files)}")
    print(f"Final model       : {final_file}")
    print(f"Cola-ready folder : {COLA_DIR}")
    print("=" * 76)
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        print("\nStopped. Re-run later to resume.")
        code = 130

    input("\nPress Enter to exit...")
    sys.exit(code)
