"""Multi-format Shimo folder exporter built on the proven V5 scanner.

The V5 Word program remains unchanged.  This entry point reuses its folder
discovery, login profile, date parsing, menu detection and backup primitives,
while keeping one independent backup database for every export format.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from export_shimo_diary_to_word_folder_sync_v5 import (
    ExportMetadata,
    click_menu_button,
    dedupe_urls,
    discover_documents_from_folder,
    file_hash,
    in_date_range,
    normalize_shimo_url,
    now_iso,
    parse_date_input,
    previous_metadata,
    safe_filename,
    save_timeout_debug,
    update_backup_state,
)


@dataclass(frozen=True)
class FormatConfig:
    key: str
    label: str
    directory: str
    menu_names: tuple[str, ...]
    fallback_name: str


FORMATS: dict[str, FormatConfig] = {
    "word": FormatConfig("word", "Word", "Word", ("Word", "DOCX", ".docx"), "shimo.docx"),
    "pdf": FormatConfig("pdf", "PDF", "PDF", ("PDF", ".pdf"), "shimo.pdf"),
    "markdown": FormatConfig(
        "markdown", "Markdown", "Markdown", ("Markdown", "MARKDOWN", ".md"), "shimo.md"
    ),
    "image": FormatConfig("image", "图片", "Images", ("图片", "导出图片", "Image"), "shimo-image"),
}


def selected_formats(value: str) -> list[FormatConfig]:
    if value == "all":
        return list(FORMATS.values())
    return [FORMATS[value]]


def format_paths(base_export: Path, base_backup: Path, config: FormatConfig) -> tuple[Path, Path]:
    return base_export / config.directory, base_backup / f"{config.key}.json"


def is_backed_up(backup_path: Path, url: str) -> bool:
    """A record only counts when its downloaded file still exists."""
    previous = previous_metadata(backup_path, url)
    if not previous:
        return False
    local_path = previous.get("local_path")
    return isinstance(local_path, str) and Path(local_path).is_file()


def should_process(
    *, title: str, url: str, backup_path: Path, mode: str,
    start: date | None, end: date | None,
) -> tuple[bool, str]:
    # Folder discovery can occasionally expose a URL before its title. In that
    # case defer the range check until the document has been opened.
    if title and (start or end) and not in_date_range(title, start, end):
        return False, "日期范围外"
    if mode != "force" and is_backed_up(backup_path, url):
        return False, "该格式已备份"
    return True, ""


def _format_item(page: Any, config: FormatConfig, timeout_ms: int) -> Any | None:
    selectors: list[str] = []
    for name in config.menu_names:
        escaped = name.replace("'", "\\'")
        selectors.extend(
            [
                f"[role='menuitem']:has-text('{escaped}')",
                f"[role='button']:has-text('{escaped}')",
                f"button:has-text('{escaped}')",
                f"text='{escaped}'",
            ]
        )
    deadline = min(timeout_ms, 3000)
    for selector in selectors:
        try:
            locator = page.locator(selector)
            for index in range(min(locator.count(), 20)):
                candidate = locator.nth(index)
                if candidate.is_visible():
                    return candidate
        except Exception:
            continue
        try:
            page.wait_for_timeout(min(100, deadline))
        except Exception:
            pass
    return None


def trigger_download(page: Any, config: FormatConfig, debug: bool, timeout_ms: int) -> Any:
    """Use the V5-proven menu path and wait for the official browser download."""
    last_error: Exception | None = None
    for attempt in range(1, 3):
        try:
            download_item = click_menu_button(page, debug)
            download_item.hover()
            page.wait_for_timeout(700)
            item = _format_item(page, config, timeout_ms)
            if item is None:
                download_item.click()
                page.wait_for_timeout(700)
                item = _format_item(page, config, timeout_ms)
            if item is None:
                raise RuntimeError(f"下载菜单中没有找到 {config.label}；石墨菜单可能已更新")
            page.wait_for_timeout(800)
            with page.expect_download(timeout=timeout_ms) as info:
                item.click(force=True)
            return info.value
        except Exception as exc:
            last_error = exc
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(900)
            except Exception:
                pass
            if attempt == 2:
                break
    raise RuntimeError(f"{config.label} 官方下载两次尝试均失败: {last_error}")


def suggested_filename(download: Any, config: FormatConfig) -> str:
    """Keep Shimo's real filename and extension, especially for image exports."""
    name = download.suggested_filename or config.fallback_name
    return safe_filename(Path(name).name, config.fallback_name)


def save_download(download: Any, output_dir: Path, config: FormatConfig) -> tuple[Path, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = output_dir / ".tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    name = suggested_filename(download, config)
    temp_path = temp_dir / name
    download.save_as(str(temp_path))
    if not temp_path.is_file() or temp_path.stat().st_size <= 0:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"下载文件为空或未保存: {temp_path}")
    digest = file_hash(temp_path)
    final_path = output_dir / name
    if final_path.exists():
        final_path.unlink()
    temp_path.replace(final_path)
    return final_path, digest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="石墨文档多格式批量导出工具")
    parser.add_argument("--folder-url", help="石墨文件夹链接")
    parser.add_argument("--format", choices=[*FORMATS, "all"], dest="export_format")
    parser.add_argument("--mode", choices=["new", "range", "force", "scan"], default="new")
    parser.add_argument("--start", help="开始日期，例如 2026-07-01")
    parser.add_argument("--end", help="截止日期，例如 2026-07-31")
    parser.add_argument("--exports-dir", type=Path, default=Path("exports"))
    parser.add_argument("--backup-dir", type=Path, default=Path("backup"))
    parser.add_argument("--profile-dir", type=Path, default=Path(".shimo-browser-profile"))
    parser.add_argument("--debug-dir", type=Path, default=Path("debug"))
    parser.add_argument("--timeout", type=int, default=45000)
    parser.add_argument("--headed", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--debug", action="store_true")
    return parser


def interactive_args(args: argparse.Namespace) -> argparse.Namespace:
    print("\nShimo Export Toolkit\n石墨文档批量导出工具\n")
    if not args.folder_url:
        args.folder_url = input("请输入石墨文件夹链接：\n> ").strip()
    if not args.export_format and args.mode != "scan":
        print("\n请选择导出格式：\n[1] Word\n[2] PDF\n[3] Markdown\n[4] 图片\n[5] 全部格式")
        choice = input("> ").strip()
        args.export_format = {"1": "word", "2": "pdf", "3": "markdown", "4": "image", "5": "all"}.get(choice)
        if not args.export_format:
            raise ValueError("无效的导出格式选项")
    if "--mode" not in sys.argv[1:]:
        print("\n请选择同步方式：\n[1] 只同步新增文档\n[2] 同步到指定日期，已下载的自动跳过")
        print("[3] 同步指定日期范围，已下载的自动跳过\n[4] 强制重新同步全部\n[5] 只扫描，不下载")
        choice = input("> ").strip()
        args.mode = {"1": "new", "2": "range", "3": "range", "4": "force", "5": "scan"}.get(choice, "")
        if not args.mode:
            raise ValueError("无效的同步方式选项")
        if choice == "2":
            args.end = input("请输入截止日期（例如 2026-07-31）：").strip()
        elif choice == "3":
            args.start = input("请输入开始日期（例如 2026-07-01）：").strip()
            args.end = input("请输入结束日期（例如 2026-07-31）：").strip()
    return args


def validate_args(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if not args.folder_url:
        parser.error("必须提供石墨文件夹链接")
    if not args.export_format and args.mode != "scan":
        parser.error("必须通过 --format 选择导出格式")
    if args.mode == "range" and not (args.start or args.end):
        parser.error("range 模式必须提供 --start 或 --end")
    if args.start and args.end and parse_date_input(args.start) > parse_date_input(args.end):
        parser.error("开始日期不能晚于结束日期")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if argv is None and (not args.folder_url or not args.export_format or "--mode" not in sys.argv[1:]):
            args = interactive_args(args)
    except (EOFError, KeyboardInterrupt, ValueError) as exc:
        print(f"[error] {exc}")
        return 1
    validate_args(args, parser)
    start = parse_date_input(args.start) if args.start else None
    end = parse_date_input(args.end) if args.end else None

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[error] 请先运行 安装运行环境_Windows.cmd")
        return 1

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(args.profile_dir), headless=not args.headed, accept_downloads=True
        )
        page = context.new_page()
        try:
            items = discover_documents_from_folder(
                page, args.folder_url, args.debug, args.timeout, args.debug_dir
            )
            unique_items: dict[str, str] = {}
            for url, title in items:
                unique_items.setdefault(normalize_shimo_url(url), title)
            items = list(unique_items.items())
            print(f"[scan] 共发现 {len(items)} 篇文档")
            if args.mode == "scan":
                for url, title in items:
                    print(f"{title}\t{url}")
                return 0 if items else 2

            configs = selected_formats(args.export_format)
            added = skipped = failed = 0
            for doc_index, (url, title_hint) in enumerate(items, 1):
                pending: list[tuple[FormatConfig, Path, Path]] = []
                for config in configs:
                    output_dir, backup_path = format_paths(args.exports_dir, args.backup_dir, config)
                    process, reason = should_process(
                        title=title_hint, url=url, backup_path=backup_path,
                        mode=args.mode, start=start, end=end,
                    )
                    if process:
                        pending.append((config, output_dir, backup_path))
                    else:
                        skipped += 1
                        print(f"[skip] {config.label} {reason}: {title_hint or url}")
                if not pending:
                    continue
                print(f"[sync] {doc_index}/{len(items)} open: {url}")
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=args.timeout)
                    title = safe_filename(page.title() or title_hint or "石墨文档")
                    if (start or end) and not in_date_range(title, start, end):
                        skipped += len(pending)
                        print(f"[skip] 日期范围外: {title}")
                        continue
                    for config, output_dir, backup_path in pending:
                        try:
                            download = trigger_download(page, config, args.debug, args.timeout)
                            path, digest = save_download(download, output_dir, config)
                            update_backup_state(backup_path, ExportMetadata(
                                title=title, url=url, local_filename=path.name,
                                local_path=str(path.resolve()), downloaded_at=now_iso(),
                                shimo_updated_at=None, content_hash=digest,
                                export_format=config.key,
                            ))
                            added += 1
                            print(f"[ok] {config.label}: {path}")
                        except Exception as exc:
                            failed += 1
                            print(f"[error] {config.label} {url}: {exc}")
                except Exception as exc:
                    failed += len(pending)
                    print(f"[error] open {url}: {exc}")
                    save_timeout_debug(page, args.debug_dir)
            print(f"[summary] 成功：{added}，跳过：{skipped}，失败：{failed}")
            return 0 if failed == 0 else 2
        finally:
            context.close()


if __name__ == "__main__":
    raise SystemExit(main())
