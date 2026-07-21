"""Export Shimo documents through Shimo's official Word download flow.

The tool intentionally does not parse Shimo page HTML into Word. It simulates the
manual browser operation instead: open document, click the top-right menu, choose
Download, choose Word, wait for the browser download, then rename/move the
official `.docx` into `exports/` using Shimo's suggested filename and update `backup.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable

if TYPE_CHECKING:
    from playwright.sync_api import Download, Locator, Page
else:
    Download = Any
    Locator = Any
    Page = Any


# Keep this list deliberately narrow.  The old implementation ended with
# `button:has(svg)`, which can match almost every icon button in Shimo and may
# click comments/share/avatar controls instead of the real "More" menu.
MENU_SELECTORS = [
    "button[aria-label*='更多']",
    "[role='button'][aria-label*='更多']",
    "button[title*='更多']",
    "[role='button'][title*='更多']",
    "button[aria-label*='more' i]",
    "[role='button'][aria-label*='more' i]",
    "[data-testid*='more' i]",
    "[data-test*='more' i]",
    "button[aria-label*='操作']",
    "[role='button'][aria-label*='操作']",
]

DOWNLOAD_SELECTORS = [
    "text=下载",
    "[aria-label*='下载']",
    "[role='menuitem']:has-text('下载')",
    "[role='button']:has-text('下载')",
    "button:has-text('下载')",
]

WORD_SELECTORS = [
    "text=Word",
    "text=.docx",
    "text=DOCX",
    "[role='menuitem']:has-text('Word')",
    "[role='menuitem']:has-text('docx')",
]

TITLE_DATE_RE = re.compile(r"(?P<yy>\d{2})[.年/-](?P<m>\d{1,2})[.月/-](?P<d>\d{1,2})")


SHIMO_DOC_URL_RE = re.compile(
    r"https?://(?:www\.)?shimo\.im/docs/[A-Za-z0-9_-]+/?"
)
SHIMO_FOLDER_URL_RE = re.compile(
    r"https?://(?:www\.)?shimo\.im/folder/[A-Za-z0-9_-]+/?"
)


@dataclass(frozen=True)
class ExportMetadata:
    title: str
    url: str
    local_filename: str
    local_path: str
    downloaded_at: str
    shimo_updated_at: str | None
    content_hash: str | None
    export_format: str = "word"
    skipped: bool = False


@dataclass
class SyncStats:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0


def debug_log(enabled: bool, message: str) -> None:
    if enabled:
        print(f"[debug] {message}")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_filename(value: str, fallback: str = "shimo_export") -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]+", "_", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:120] or fallback


def title_date(title: str) -> date | None:
    match = TITLE_DATE_RE.search(title)
    if not match:
        return None
    year = 2000 + int(match.group("yy"))
    return date(year, int(match.group("m")), int(match.group("d")))


def dated_output_dir(base_dir: Path, title: str) -> Path:
    parsed = title_date(title)
    if parsed is None:
        parsed = datetime.now().date()
    return base_dir / f"{parsed.year:04d}" / f"{parsed.month:02d}"


def default_output_path(base_dir: Path, title: str) -> Path:
    return dated_output_dir(base_dir, title) / f"{safe_filename(title)}.docx"


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_backup_state(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"version": 2, "documents": {}, "last_sync_at": None}
    return json.loads(path.read_text(encoding="utf-8"))


def save_backup_state(path: Path, state: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def backup_documents(state: dict[str, object]) -> dict[str, object]:
    documents = state.setdefault("documents", {})
    if not isinstance(documents, dict):
        documents = {}
        state["documents"] = documents
    return documents


def previous_metadata(backup_json: Path, url: str) -> dict[str, object] | None:
    state = load_backup_state(backup_json)
    previous = backup_documents(state).get(url)
    return previous if isinstance(previous, dict) else None


def update_backup_state(path: Path, metadata: ExportMetadata) -> None:
    state = load_backup_state(path)
    state["version"] = 2
    backup_documents(state)[metadata.url] = asdict(metadata)
    state["last_sync_at"] = metadata.downloaded_at
    save_backup_state(path, state)


def should_skip_export(backup_json: Path, url: str, shimo_updated_at: str | None, force: bool) -> bool:
    if force or not backup_json.exists():
        return False
    previous = previous_metadata(backup_json, url)
    if previous is None:
        return False
    local_path = previous.get("local_path")
    if not isinstance(local_path, str) or not Path(local_path).exists():
        return False
    if shimo_updated_at and previous.get("shimo_updated_at") != shimo_updated_at:
        return False
    return True


def parse_date_input(value: str) -> date:
    value = value.strip()
    match = TITLE_DATE_RE.fullmatch(value)
    if match:
        return date(2000 + int(match.group("yy")), int(match.group("m")), int(match.group("d")))
    return datetime.strptime(value, "%Y-%m-%d").date()


def in_date_range(title: str, start: date | None, end: date | None) -> bool:
    parsed = title_date(title)
    if parsed is None:
        return False
    if start and parsed < start:
        return False
    if end and parsed > end:
        return False
    return True


def save_timeout_debug(page: Page, debug_dir: Path) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)
    screenshot_path = debug_dir / "timeout.png"
    html_path = debug_dir / "timeout.html"
    page.screenshot(path=str(screenshot_path), full_page=True)
    html_path.write_text(page.content(), encoding="utf-8")
    print(f"[timeout] current url: {page.url}")
    try:
        print(f"[timeout] page title: {page.title()}")
    except Exception as exc:
        print(f"[timeout] page title unavailable: {exc}")
    print(f"[timeout] screenshot saved: {screenshot_path}")
    print(f"[timeout] html saved: {html_path}")



def describe_interactive_elements(page: Page, limit: int = 80) -> list[dict[str, object]]:
    return page.evaluate(
        """
        (limit) => Array.from(document.querySelectorAll('button,[role="button"],[role="menuitem"],a'))
            .map((node, index) => {
                const rect = node.getBoundingClientRect();
                const style = window.getComputedStyle(node);
                const visible = style.visibility !== 'hidden'
                    && style.display !== 'none'
                    && rect.width > 0
                    && rect.height > 0;
                return {
                    index,
                    tag: node.tagName.toLowerCase(),
                    role: node.getAttribute('role') || '',
                    ariaLabel: node.getAttribute('aria-label') || '',
                    title: node.getAttribute('title') || '',
                    text: (node.innerText || node.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 80),
                    className: typeof node.className === 'string' ? node.className.slice(0, 160) : '',
                    visible,
                    disabled: Boolean(node.disabled) || node.getAttribute('aria-disabled') === 'true',
                    x: Math.round(rect.x),
                    y: Math.round(rect.y),
                    width: Math.round(rect.width),
                    height: Math.round(rect.height),
                };
            })
            .filter((item) => item.visible)
            .sort((a, b) => (a.y - b.y) || (b.x - a.x))
            .slice(0, limit)
        """,
        limit,
    )


def print_interactive_elements(page: Page, title: str = "interactive elements") -> None:
    print(f"[debug] {title}:")
    try:
        for item in describe_interactive_elements(page):
            print(
                "[debug] "
                f"#{item['index']} tag={item['tag']} role={item['role']!r} "
                f"aria={item['ariaLabel']!r} title={item['title']!r} "
                f"text={item['text']!r} class={item['className']!r} "
                f"box=({item['x']},{item['y']},{item['width']},{item['height']}) "
                f"disabled={item['disabled']}"
            )
    except Exception as exc:
        print(f"[debug] cannot dump interactive elements: {exc}")


def visible_locator_candidates(page: Page, selector: str, timeout_ms: int) -> list[Locator]:
    page.locator(selector).first.wait_for(state="attached", timeout=timeout_ms)
    locator = page.locator(selector)
    count = min(locator.count(), 30)
    candidates: list[Locator] = []
    for index in range(count):
        item = locator.nth(index)
        try:
            if item.is_visible() and item.bounding_box() is not None:
                candidates.append(item)
        except Exception:
            continue
    return candidates


def top_right_buttons(page: Page) -> list[Locator]:
    """Return plausible top-right toolbar buttons, ordered from right to left.

    We do not assume the right-most icon is the More menu.  The caller probes
    candidates and keeps only the one that actually reveals a visible
    "下载" menu item.
    """
    buttons = page.locator("button,[role='button']")
    candidates: list[tuple[float, Locator]] = []
    count = min(buttons.count(), 100)
    viewport = page.viewport_size or {"width": 1280, "height": 720}
    for index in range(count):
        item = buttons.nth(index)
        try:
            box = item.bounding_box()
            if not item.is_visible() or box is None:
                continue
            if box["y"] > 180 or box["x"] < viewport["width"] * 0.45:
                continue
            text = (item.inner_text(timeout=200) or "").strip()
            aria = item.get_attribute("aria-label") or ""
            title = item.get_attribute("title") or ""
            label = f"{text} {aria} {title}".lower()
            bad_words = ("分享", "share", "头像", "avatar", "comment", "评论", "协作")
            if any(word.lower() in label for word in bad_words):
                continue
            # Higher x first, then higher toolbar position.
            score = box["x"] * 10 - box["y"]
            candidates.append((score, item))
        except Exception:
            continue
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in candidates[:12]]

def first_visible(page: Page, selectors: Iterable[str], debug: bool, timeout_ms: int = 2500) -> Locator:
    last_error: Exception | None = None
    for selector in selectors:
        debug_log(debug, f"waiting/click candidate: {selector}")
        try:
            candidates = visible_locator_candidates(page, selector, timeout_ms)
            if candidates:
                debug_log(debug, f"found selector: {selector}, visible_count={len(candidates)}")
                return candidates[0]
        except Exception as exc:
            last_error = exc
            debug_log(debug, f"selector unavailable: {selector} ({exc})")
    raise RuntimeError(f"No visible selector found. Last error: {last_error}")


def try_visible(page: Page, selectors: Iterable[str], timeout_ms: int = 500) -> Locator | None:
    for selector in selectors:
        try:
            candidates = visible_locator_candidates(page, selector, timeout_ms)
            if candidates:
                return candidates[0]
        except Exception:
            continue
    return None


def click_menu_button(page: Page, debug: bool) -> Locator:
    """Open Shimo's real top-right (...) file menu.

    The failure snapshot exposes a stable test hook:
        [data-test='file-header-file-menu']
    This is the exact top-right ellipsis button shown in the user's screenshot.
    Use it first and only fall back to older heuristics if Shimo changes again.
    """
    exact = page.locator("[data-test='file-header-file-menu']").first
    try:
        exact.wait_for(state="visible", timeout=10000)
        debug_log(debug, "[download] found exact Shimo file menu button")
        exact.click()
        debug_log(debug, "[download] clicked exact Shimo file menu button")
        download_item = first_visible(page, DOWNLOAD_SELECTORS, debug, timeout_ms=3000)
        debug_log(debug, "[download] exact file menu exposed Download")
        return download_item
    except Exception as exc:
        debug_log(debug, f"[download] exact file menu path failed: {exc}")
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass

    # Fallback to the previously working probing logic.
    for selector in MENU_SELECTORS:
        try:
            candidates = visible_locator_candidates(page, selector, 500)
        except Exception:
            continue
        for menu in candidates[:5]:
            try:
                debug_log(debug, f"probing menu candidate: {selector}")
                menu.click()
                download_item = try_visible(page, DOWNLOAD_SELECTORS, timeout_ms=1200)
                if download_item is not None:
                    debug_log(debug, f"confirmed menu candidate: {selector}")
                    return download_item
                page.keyboard.press("Escape")
            except Exception as exc:
                debug_log(debug, f"menu candidate failed: {selector} ({exc})")
                try:
                    page.keyboard.press("Escape")
                except Exception:
                    pass

    for index, menu in enumerate(top_right_buttons(page), start=1):
        try:
            debug_log(debug, f"probing top-right menu candidate #{index}")
            menu.click()
            download_item = try_visible(page, DOWNLOAD_SELECTORS, timeout_ms=1200)
            if download_item is not None:
                debug_log(debug, f"confirmed top-right menu candidate #{index}")
                return download_item
            page.keyboard.press("Escape")
        except Exception as exc:
            debug_log(debug, f"top-right candidate #{index} failed: {exc}")
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass

    print_interactive_elements(page, "visible buttons before menu failure")
    raise RuntimeError("Could not open the Shimo file menu automatically.")

def trigger_official_word_download(page: Page, debug: bool, timeout_ms: int) -> Download:
    """Download Word with a retry only around the final Word click.

    The exact Shimo (...) button path is already proven to work.  The flaky part
    is the final submenu activation: the Word item can become visible before its
    export handler is fully ready.  Wait briefly, click, and retry the whole
    menu path once if no browser download event arrives.
    """
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    last_error: Exception | None = None

    for attempt in range(1, 3):
        try:
            debug_log(debug, f"[download] attempt {attempt}/2: opening exact Shimo file menu")

            download_item = click_menu_button(page, debug)
            debug_log(debug, "[download] Download item found")

            # Let the submenu animation/handlers settle.
            download_item.hover()
            page.wait_for_timeout(700)

            word_item = try_visible(page, WORD_SELECTORS, timeout_ms=2000)
            if word_item is None:
                debug_log(debug, "[download] Word not visible after hover; clicking Download")
                download_item.click()
                page.wait_for_timeout(700)
                word_item = try_visible(page, WORD_SELECTORS, timeout_ms=2000)

            if word_item is None:
                raise RuntimeError("Download menu opened, but Word/DOCX did not appear.")

            debug_log(debug, "[download] Word item visible; waiting for it to stabilize")
            page.wait_for_timeout(1200)

            # Re-resolve Word immediately before clicking so we do not hold a stale locator.
            word_item = try_visible(page, WORD_SELECTORS, timeout_ms=1000)
            if word_item is None:
                raise RuntimeError("Word item disappeared before click.")

            debug_log(debug, "[download] clicking Word and waiting for browser download")
            try:
                with page.expect_download(timeout=min(timeout_ms, 15000)) as download_info:
                    word_item.click(force=True)
                download = download_info.value
                debug_log(debug, f"[download] received: {download.suggested_filename}")
                return download
            except PlaywrightTimeoutError as exc:
                last_error = exc
                debug_log(debug, f"[download] no download event after Word click on attempt {attempt}")
                try:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(800)
                except Exception:
                    pass

                if attempt == 1:
                    debug_log(debug, "[download] reopening menu and retrying Word click once")
                    page.wait_for_timeout(1200)
                    continue
                raise

        except Exception as exc:
            last_error = exc
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
            if attempt == 1:
                debug_log(debug, f"[download] attempt 1 failed: {exc}; retrying once")
                page.wait_for_timeout(1200)
                continue
            raise

    raise RuntimeError(f"Official Word download failed after retry: {last_error}")

def save_pdf_menu_debug(page: Page, debug_dir: Path) -> None:
    """Capture the currently open PDF menu without hiding the original error."""
    debug_dir.mkdir(parents=True, exist_ok=True)
    try:
        (debug_dir / "pdf-menu.html").write_text(page.content(), encoding="utf-8")
    except Exception:
        pass
    try:
        page.screenshot(path=str(debug_dir / "pdf-menu.png"), full_page=True)
    except Exception:
        pass


def find_pdf_item(page: Page, debug: bool) -> Locator | None:
    """Find visible PDF text and promote it to its nearest clickable ancestor."""
    candidates = [
        page.get_by_text("PDF", exact=True),
        page.get_by_role("menuitem", name="PDF", exact=True),
        page.locator("[role='menuitem']").filter(has_text=re.compile(r"^\s*PDF\s*$")),
        page.locator("xpath=//*[normalize-space(text())='PDF']"),
    ]
    for candidate in candidates:
        try:
            for index in range(candidate.count()):
                node = candidate.nth(index)
                if not node.is_visible():
                    continue
                clickable = node.locator(
                    "xpath=ancestor-or-self::*[self::button or self::a or "
                    "@role='menuitem' or @role='button' or @tabindex][1]"
                )
                result = clickable.first if clickable.count() and clickable.first.is_visible() else node
                debug_log(debug, "[download] 找到 PDF 元素")
                return result
        except Exception as exc:
            debug_log(debug, f"[download] PDF candidate unavailable: {exc}")
    return None


def trigger_official_pdf_download(
    page: Page, debug: bool, timeout_ms: int, debug_dir: Path
) -> Download:
    """Click PDF after opening Download; never reopen the file menu on failure."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    download_menu_open = False
    try:
        download_item = click_menu_button(page, debug)
        download_item.hover()
        page.wait_for_timeout(700)
        pdf_item = find_pdf_item(page, debug)
        if pdf_item is None:
            download_item.click()
            download_menu_open = True
            debug_log(debug, "[download] 找到下载菜单")
            page.wait_for_timeout(700)
            pdf_item = find_pdf_item(page, debug)
        else:
            download_menu_open = True
            debug_log(debug, "[download] 找到下载菜单")

        if pdf_item is None:
            raise RuntimeError("下载菜单已打开，但 PDF 点击失败")

        debug_log(debug, "[download] 点击 PDF")
        with page.expect_download(timeout=min(timeout_ms, 15000)) as download_info:
            pdf_item.click(force=True)
        download = download_info.value
        debug_log(debug, f"[download] 收到 download event: {download.suggested_filename}")
        return download
    except Exception as exc:
        if download_menu_open:
            save_pdf_menu_debug(page, debug_dir)
            raise RuntimeError("下载菜单已打开，但 PDF 点击失败") from exc
        if isinstance(exc, PlaywrightTimeoutError):
            raise RuntimeError("下载菜单已打开，但 PDF 点击失败") from exc
        raise


def save_format_menu_debug(page: Page, debug_dir: Path, stem: str) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)
    try:
        (debug_dir / f"{stem}-menu.html").write_text(page.content(), encoding="utf-8")
    except Exception:
        pass
    try:
        page.screenshot(path=str(debug_dir / f"{stem}-menu.png"), full_page=True)
    except Exception:
        pass


def find_clickable_text(page: Page, labels: tuple[str, ...], debug: bool) -> Locator | None:
    """Resolve exact visible text/role and promote it to a clickable ancestor."""
    candidates: list[Locator] = []
    for label in labels:
        candidates.extend(
            [
                page.get_by_text(label, exact=True),
                page.get_by_role("menuitem", name=label, exact=True),
                page.locator(f"xpath=//*[normalize-space(text())='{label}']"),
            ]
        )
    for candidate in candidates:
        try:
            for index in range(candidate.count()):
                node = candidate.nth(index)
                if not node.is_visible():
                    continue
                clickable = node.locator(
                    "xpath=ancestor-or-self::*[self::button or self::a or "
                    "@role='menuitem' or @role='button' or @tabindex][1]"
                )
                result = clickable.first if clickable.count() and clickable.first.is_visible() else node
                debug_log(debug, f"[download] found format element: {labels[0]}")
                return result
        except Exception:
            continue
    return None


def trigger_named_format_download(
    page: Page,
    debug: bool,
    timeout_ms: int,
    label: str,
    aliases: tuple[str, ...],
    debug_dir: Path,
    debug_stem: str,
) -> Download:
    """Independent, exact-text menu path used by Markdown and image exports."""
    menu_open = False
    try:
        download_item = click_menu_button(page, debug)
        download_item.hover()
        page.wait_for_timeout(700)
        item = find_clickable_text(page, aliases, debug)
        if item is None:
            download_item.click()
            menu_open = True
            page.wait_for_timeout(700)
            item = find_clickable_text(page, aliases, debug)
        else:
            menu_open = True
        if item is None:
            raise RuntimeError(f"下载菜单已打开，但 {label} 点击失败")
        debug_log(debug, f"[download] 点击 {label}")
        with page.expect_download(timeout=min(timeout_ms, 15000)) as download_info:
            item.click(force=True)
        download = download_info.value
        debug_log(debug, f"[download] 收到 {label} download event: {download.suggested_filename}")
        return download
    except Exception as exc:
        if menu_open:
            save_format_menu_debug(page, debug_dir, debug_stem)
            raise RuntimeError(f"下载菜单已打开，但 {label} 点击失败") from exc
        raise


def trigger_official_markdown_download(
    page: Page, debug: bool, timeout_ms: int, debug_dir: Path
) -> Download:
    return trigger_named_format_download(
        page, debug, timeout_ms, "Markdown", ("Markdown",), debug_dir, "markdown"
    )


def trigger_official_image_download(
    page: Page, debug: bool, timeout_ms: int, debug_dir: Path
) -> Download:
    return trigger_named_format_download(
        page, debug, timeout_ms, "图片", ("图片",), debug_dir, "image"
    )


EXPORT_FORMATS = ("word", "pdf", "markdown", "image")
FORMAT_EXTENSIONS = {"word": ".docx", "pdf": ".pdf", "markdown": ".md", "image": ".png"}
FORMAT_DIRECTORIES = {"word": "Word", "pdf": "PDF", "markdown": "Markdown", "image": "Images"}


def trigger_format_download(page: Page, args: argparse.Namespace) -> Download:
    if args.format == "word":
        return trigger_official_word_download(page, args.debug, args.timeout)
    if args.format == "pdf":
        return trigger_official_pdf_download(page, args.debug, args.timeout, args.debug_dir)
    if args.format == "markdown":
        return trigger_official_markdown_download(page, args.debug, args.timeout, args.debug_dir)
    return trigger_official_image_download(page, args.debug, args.timeout, args.debug_dir)


def downloaded_filename(download: Download, export_format: str = "word") -> str:
    extension = FORMAT_EXTENSIONS[export_format]
    suggested = download.suggested_filename or f"shimo{extension}"
    # Image exports can be PNG, JPEG, ZIP, or another format selected by Shimo.
    # Never replace or append to an extension supplied by the browser.
    if export_format == "image" and Path(suggested).suffix:
        return safe_filename(suggested)
    if not suggested.lower().endswith(extension):
        suggested = f"{suggested}{extension}"
    return safe_filename(suggested)


def save_download_to_temp(download: Download, temp_dir: Path, export_format: str = "word") -> Path:
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / downloaded_filename(download, export_format)
    download.save_as(str(temp_path))
    if not temp_path.exists():
        raise RuntimeError(f"Browser reported a download, but the file was not saved: {temp_path}")
    if temp_path.stat().st_size <= 0:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded {export_format} file is empty; backup.json will not be updated.")
    return temp_path


def keep_or_skip_download(temp_path: Path, output_path: Path, backup_json: Path, url: str) -> tuple[Path, str, bool]:
    digest = file_hash(temp_path)
    previous = previous_metadata(backup_json, url)
    if previous and previous.get("content_hash") == digest and output_path.exists():
        temp_path.unlink(missing_ok=True)
        return output_path, digest, True
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()
    temp_path.replace(output_path)
    return output_path, digest, False


def write_report(path: Path, stats: SyncStats, export_dir: Path, last_sync: str, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    report = [
        "Personal Knowledge Hub backup report",
        f"新增：{stats.added}",
        f"更新：{stats.updated}",
        f"跳过：{stats.skipped}",
        f"失败：{stats.failed}",
        f"导出目录：{export_dir}",
        f"最后同步：{last_sync}",
        "",
        "明细：",
        *lines,
    ]
    path.write_text("\n".join(report) + "\n", encoding="utf-8")


def export_one(page: Page, args: argparse.Namespace, url: str, stats: SyncStats, report_lines: list[str]) -> None:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    report_prefix = f"[{args.format}] "

    try:
        print(f"[sync] open: {url}")
        page.goto(url, wait_until="domcontentloaded", timeout=args.timeout)

        # 石墨是实时协作文档，长期保持网络连接。
        # 等 networkidle 往往会白白浪费十几秒甚至更久。
        # 真正需要的就绪信号，是右上角文件菜单已经出现。
        try:
            page.locator("[data-test='file-header-file-menu']").first.wait_for(
                state="visible",
                timeout=min(args.timeout, 8000),
            )
        except PlaywrightTimeoutError:
            debug_log(args.debug, "exact file menu readiness timeout; continue with download fallback")

        title = safe_filename(page.title() or "石墨文档")

        # 跳过未完成/待补/草稿等半成品日记。
        skip_keywords = [item.strip() for item in (args.skip_title_keywords or []) if item.strip()]
        matched_keyword = next((word for word in skip_keywords if word in title), None)
        if matched_keyword:
            stats.skipped += 1
            report_lines.append(f"{report_prefix}跳过（标题含 {matched_keyword}）：{title} {url}")
            print(f"[skip] unfinished draft ({matched_keyword}): {title}")
            return

        if args.debug:
            debug_log(args.debug, f"current page title: {title}")
            debug_log(args.debug, f"current url: {page.url}")
        if args.dump_buttons:
            print_interactive_elements(page, "visible buttons/menuitems")
            stats.skipped += 1
            report_lines.append(f"{report_prefix}调试按钮：{title} {url}")
            return
        shimo_updated_at = args.updated_at
        if args.start_date or args.end_date:
            if not in_date_range(title, args.start_date, args.end_date):
                stats.skipped += 1
                report_lines.append(f"{report_prefix}跳过（日期范围外）：{title} {url}")
                return

        existed_before = previous_metadata(args.backup_json, url) is not None

        # “同步新增”模式下，已经成功备份且本地文件仍存在的 URL 直接跳过。
        # 这样未来批量同步时不会每次把旧文章重新下载一遍。
        if args.mode in {"new", "range"} and should_skip_export(
            args.backup_json,
            url,
            shimo_updated_at,
            force=args.force,
        ):
            stats.skipped += 1
            report_lines.append(f"{report_prefix}跳过（已备份）：{title} {url}")
            print(f"[skip] already backed up: {title}")
            return

        download = trigger_format_download(page, args)
        output_path = args.output or (args.output_dir / downloaded_filename(download, args.format))
        temp_path = save_download_to_temp(download, args.output_dir / ".tmp", args.format)
        final_path, digest, unchanged = keep_or_skip_download(temp_path, output_path, args.backup_json, url)
        metadata = ExportMetadata(
            title=title,
            url=url,
            local_filename=final_path.name,
            local_path=str(final_path),
            downloaded_at=now_iso(),
            shimo_updated_at=shimo_updated_at,
            content_hash=digest,
            export_format=args.format,
        )
        update_backup_state(args.backup_json, metadata)
        if unchanged:
            stats.skipped += 1
            report_lines.append(f"{report_prefix}跳过（Hash 未变化）：{title} -> {final_path}")
            print(f"[skip] downloaded {args.format} hash unchanged: {final_path}")
        elif existed_before:
            stats.updated += 1
            report_lines.append(f"{report_prefix}更新：{title} -> {final_path}")
            print(f"[ok] official {args.format} updated: {final_path}")
        else:
            stats.added += 1
            report_lines.append(f"{report_prefix}新增：{title} -> {final_path}")
            print(f"[ok] official {args.format} downloaded: {final_path}")
        debug_log(args.debug, f"download path: {final_path}")
        debug_log(args.debug, f"download success: {final_path.exists()}")
    except Exception as exc:
        stats.failed += 1
        report_lines.append(f"{report_prefix}失败：{url} {exc}")
        print(f"[error] [{args.format}] {url}: {exc}")
        save_timeout_debug(page, args.debug_dir)



def normalize_shimo_url(value: str) -> str:
    value = value.strip()
    if value.startswith("/"):
        value = f"https://shimo.im{value}"
    return value.rstrip("/")


def extract_shimo_links_from_page(page: Page) -> tuple[set[str], set[str]]:
    """Collect Shimo document/folder URLs from the current rendered page.

    Shimo's file list may expose links in normal href attributes, data-url-like
    attributes, or serialized page HTML. We collect from all three sources.
    """
    raw_values: list[str] = []
    try:
        raw_values.extend(
            page.evaluate(
                """
                () => {
                    const values = [];
                    for (const node of document.querySelectorAll(
                        'a[href],[data-url],[data-href],[href]'
                    )) {
                        for (const name of ['href', 'data-url', 'data-href']) {
                            const value = node.getAttribute && node.getAttribute(name);
                            if (value) values.push(value);
                        }
                    }
                    return values;
                }
                """
            )
        )
    except Exception:
        pass

    try:
        html = page.content()
        raw_values.extend(SHIMO_DOC_URL_RE.findall(html))
        raw_values.extend(SHIMO_FOLDER_URL_RE.findall(html))
        raw_values.extend(
            f"https://shimo.im{path}"
            for path in re.findall(r'(?:"|\')(/docs/[A-Za-z0-9_-]+/?)(?:"|\')', html)
        )
        raw_values.extend(
            f"https://shimo.im{path}"
            for path in re.findall(r'(?:"|\')(/folder/[A-Za-z0-9_-]+/?)(?:"|\')', html)
        )
    except Exception:
        pass

    documents: set[str] = set()
    folders: set[str] = set()

    for raw in raw_values:
        if not isinstance(raw, str):
            continue
        url = normalize_shimo_url(raw)
        if SHIMO_DOC_URL_RE.fullmatch(url):
            documents.add(url)
        elif SHIMO_FOLDER_URL_RE.fullmatch(url):
            folders.add(url)

    return documents, folders


def collect_visible_folder_documents(page: Page) -> dict[str, str]:
    """Collect currently rendered Shimo document links and visible titles."""
    result: dict[str, str] = {}
    try:
        items = page.evaluate(
            """
            () => Array.from(
                document.querySelectorAll(
                    "section[data-test='folderDetailPage'] a[href*='/docs/']"
                )
            ).map(a => ({
                href: a.getAttribute('href') || '',
                title: (a.textContent || '').trim()
            }))
            """
        )
        for item in items:
            if not isinstance(item, dict):
                continue
            href = item.get("href")
            title = item.get("title")
            if not isinstance(href, str) or not href:
                continue
            url = normalize_shimo_url(href)
            if SHIMO_DOC_URL_RE.fullmatch(url):
                result[url] = title.strip() if isinstance(title, str) else ""
    except Exception:
        pass
    return result


def wait_for_folder_items(page: Page, timeout_ms: int) -> bool:
    """Wait until Shimo has actually rendered at least one document item."""
    deadline = min(timeout_ms, 20000)
    elapsed = 0
    while elapsed < deadline:
        try:
            count = page.locator(
                "section[data-test='folderDetailPage'] a[href*='/docs/']"
            ).count()
            if count > 0:
                return True
        except Exception:
            pass
        page.wait_for_timeout(250)
        elapsed += 250
    return False


def prepare_folder_virtual_viewport(page: Page) -> dict[str, int | float | None]:
    """Find the scroll viewport by walking upward from a real rendered file item.

    This is much more reliable than guessing among every .os-viewport on the page.
    """
    try:
        info = page.evaluate(
            """
            () => {
                const root = document.querySelector(
                    "section[data-test='folderDetailPage']"
                );
                if (!root) return null;

                const firstLink = root.querySelector("a[href*='/docs/']");
                const firstRow = root.querySelector("[data-test='file-item-list']");
                const seed = firstLink || firstRow;

                let viewport = seed;
                while (viewport && viewport !== root) {
                    if (
                        viewport.classList &&
                        viewport.classList.contains("os-viewport")
                    ) break;
                    viewport = viewport.parentElement;
                }

                if (!viewport || viewport === root) {
                    const candidates = Array.from(
                        root.querySelectorAll(".os-viewport")
                    );
                    viewport = candidates
                        .map(el => ({
                            el,
                            score: Math.max(
                                el.scrollHeight - el.clientHeight,
                                0
                            )
                        }))
                        .sort((a, b) => b.score - a.score)[0]?.el || null;
                }

                if (!viewport) return null;

                viewport.dataset.chatgptShimoScanner = "1";

                const tbody = viewport.querySelector("tbody");
                const rows = Array.from(
                    viewport.querySelectorAll("[data-test='file-item-list']")
                );

                let rowStep = null;
                const tops = rows
                    .map(row => {
                        const style = row.getAttribute("style") || "";
                        const match = style.match(/top:\\s*([0-9.]+)px/);
                        return match ? parseFloat(match[1]) : NaN;
                    })
                    .filter(Number.isFinite)
                    .sort((a, b) => a - b);

                if (tops.length >= 2) {
                    const diffs = [];
                    for (let i = 1; i < tops.length; i++) {
                        const diff = tops[i] - tops[i - 1];
                        if (diff > 1) diffs.push(diff);
                    }
                    if (diffs.length) {
                        diffs.sort((a, b) => a - b);
                        rowStep = diffs[Math.floor(diffs.length / 2)];
                    }
                }

                let virtualHeight = viewport.scrollHeight;
                if (tbody) {
                    const bodyHeight = parseFloat(tbody.style.height || "0");
                    if (bodyHeight > virtualHeight) virtualHeight = bodyHeight;
                }

                let estimatedCount = null;
                if (tbody && rowStep) {
                    const bodyHeight = parseFloat(tbody.style.height || "0");
                    if (bodyHeight > 0) {
                        estimatedCount = Math.round(bodyHeight / rowStep);
                    }
                }

                return {
                    scrollTop: viewport.scrollTop,
                    scrollHeight: viewport.scrollHeight,
                    clientHeight: viewport.clientHeight,
                    virtualHeight,
                    maxScroll: Math.max(
                        0,
                        virtualHeight - viewport.clientHeight
                    ),
                    estimatedCount,
                    renderedLinks: root.querySelectorAll(
                        "a[href*='/docs/']"
                    ).length
                };
            }
            """
        )
        return info if isinstance(info, dict) else {}
    except Exception:
        return {}


def set_folder_scroll_top(page: Page, position: float) -> None:
    page.evaluate(
        """
        pos => {
            const viewport = document.querySelector(
                "[data-chatgpt-shimo-scanner='1']"
            );
            if (viewport) {
                viewport.scrollTop = pos;
                viewport.dispatchEvent(
                    new Event("scroll", { bubbles: true })
                );
            }
        }
        """,
        position,
    )


def discover_documents_from_folder(
    page: Page,
    folder_url: str,
    debug: bool,
    timeout_ms: int,
    debug_dir: Path,
) -> list[tuple[str, str]]:
    """Scan Shimo's virtualized folder list after the real file rows are ready."""
    root = normalize_shimo_url(folder_url)
    print(f"[discover] open folder: {root}")
    page.goto(root, wait_until="domcontentloaded", timeout=timeout_ms)

    try:
        page.locator("section[data-test='folderDetailPage']").wait_for(
            state="visible",
            timeout=min(timeout_ms, 10000),
        )
    except Exception:
        pass

    print("[discover] waiting for diary list to load...")
    if not wait_for_folder_items(page, timeout_ms):
        print("[discover] diary list did not render within 20 seconds")
        debug_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = debug_dir / "folder-discovery.png"
        html_path = debug_dir / "folder-discovery.html"
        try:
            page.screenshot(path=str(screenshot_path), full_page=True)
            html_path.write_text(page.content(), encoding="utf-8")
        except Exception:
            pass
        return []

    # Allow the virtual-list layout to settle after the first rows appear.
    page.wait_for_timeout(700)

    initial = collect_visible_folder_documents(page)
    print(f"[discover] first screen rendered {len(initial)} document links")

    info = prepare_folder_virtual_viewport(page)
    client_height = int(info.get("clientHeight") or 650)
    max_scroll = int(info.get("maxScroll") or 0)
    estimated_count = info.get("estimatedCount")

    if estimated_count:
        print(f"[discover] folder list estimates about {estimated_count} items")
    else:
        print(
            f"[discover] virtual scroll height detected: "
            f"{int(info.get('virtualHeight') or 0)} px"
        )

    documents: dict[str, str] = dict(initial)

    # If the viewport could not be measured but rows exist, still try browser wheel
    # scrolling as a fallback.
    if max_scroll <= 0:
        print("[discover] could not measure virtual scroll range; trying wheel scan")
        stable_rounds = 0
        previous_count = len(documents)

        for step_index in range(250):
            page.mouse.wheel(0, 550)
            page.wait_for_timeout(160)
            documents.update(collect_visible_folder_documents(page))

            if len(documents) == previous_count:
                stable_rounds += 1
            else:
                stable_rounds = 0
                previous_count = len(documents)

            if step_index % 20 == 0:
                print(
                    f"[discover] wheel scan progress | "
                    f"found {len(documents)} links"
                )

            if stable_rounds >= 25:
                break
    else:
        set_folder_scroll_top(page, 0)
        page.wait_for_timeout(200)

        # Use overlapping screens so recycled virtual rows cannot leave gaps.
        step = max(180, int(client_height * 0.65))
        positions = list(range(0, max_scroll + 1, step))
        if not positions or positions[-1] != max_scroll:
            positions.append(max_scroll)

        total_positions = len(positions)

        for idx, position in enumerate(positions, start=1):
            set_folder_scroll_top(page, position)
            page.wait_for_timeout(150)
            documents.update(collect_visible_folder_documents(page))

            interval = max(1, total_positions // 10)
            if idx == 1 or idx == total_positions or idx % interval == 0:
                percent = int(idx * 100 / total_positions)
                if estimated_count:
                    print(
                        f"[discover] scanning {percent}% | "
                        f"found {len(documents)}/{estimated_count} links"
                    )
                else:
                    print(
                        f"[discover] scanning {percent}% | "
                        f"found {len(documents)} links"
                    )

        # Reverse pass if the first pass clearly missed virtual rows.
        if estimated_count and len(documents) < int(estimated_count * 0.95):
            print("[discover] doing reverse pass to fill missed rows...")
            for position in reversed(positions):
                set_folder_scroll_top(page, position)
                page.wait_for_timeout(130)
                documents.update(collect_visible_folder_documents(page))

        set_folder_scroll_top(page, 0)

    result = list(documents.items())
    print(f"[discover] total documents found: {len(result)}")

    if estimated_count and len(result) < int(estimated_count * 0.90):
        print(
            f"[warning] expected roughly {estimated_count} items but only "
            f"captured {len(result)} document links."
        )

    if not result:
        debug_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = debug_dir / "folder-discovery.png"
        html_path = debug_dir / "folder-discovery.html"
        try:
            page.screenshot(path=str(screenshot_path), full_page=True)
            html_path.write_text(page.content(), encoding="utf-8")
            print(f"[discover] screenshot saved: {screenshot_path}")
            print(f"[discover] html saved: {html_path}")
        except Exception as exc:
            print(f"[discover] could not save folder diagnostics: {exc}")

    return result

def dedupe_urls(urls: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        normalized = normalize_shimo_url(url)
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique.append(normalized)
    return unique


def can_skip_url_before_opening(backup_json: Path, url: str, mode: str, force: bool) -> bool:
    """Fast skip for incremental sync.

    For 'new' mode the user's requirement is to download only newly discovered
    documents. If backup.json already records the URL and the local file still
    exists, there is no reason to open that document again.
    """
    if mode not in {"new", "range"} or force:
        return False
    previous = previous_metadata(backup_json, url)
    if not previous:
        return False
    local_path = previous.get("local_path")
    return isinstance(local_path, str) and Path(local_path).exists()


def urls_from_args(args: argparse.Namespace) -> list[str]:
    urls = list(args.urls or [])
    if args.url:
        urls.append(args.url)
    if args.url_file:
        urls.extend(line.strip() for line in args.url_file.read_text(encoding="utf-8").splitlines() if line.strip())
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def args_for_format(args: argparse.Namespace, export_format: str) -> argparse.Namespace:
    """Return isolated output/backup settings for one export format."""
    values = vars(args).copy()
    values["format"] = export_format
    values["output_dir"] = args.output_dir / FORMAT_DIRECTORIES[export_format]
    values["backup_json"] = (
        args.backup_json
        if args.backup_json is not None and args.format != "all"
        else args.backup_dir / f"{export_format}.json"
    )
    return argparse.Namespace(**values)


def selected_formats(args: argparse.Namespace) -> tuple[str, ...]:
    return EXPORT_FORMATS if args.format == "all" else (args.format,)


def configure_interactively(
    args: argparse.Namespace,
    input_fn: Any = None,
    output_fn: Any = print,
) -> bool:
    """Collect launcher options in Python; return False when the user exits."""
    if input_fn is None:
        input_fn = input

    while True:
        folder_url = input_fn("请输入石墨文件夹链接：").strip()
        if folder_url:
            args.folder_url = folder_url
            break
        output_fn("文件夹链接不能为空，请重新输入。")

    format_choices = {
        "1": "word",
        "2": "pdf",
        "3": "markdown",
        "4": "image",
        "5": "all",
    }
    while True:
        output_fn("\n请选择导出格式：")
        output_fn("[1] Word")
        output_fn("[2] PDF")
        output_fn("[3] Markdown")
        output_fn("[4] 图片")
        output_fn("[5] 全部格式")
        choice = input_fn("请输入选项：").strip()
        if choice in format_choices:
            args.format = format_choices[choice]
            break
        output_fn("无效的导出格式选项，请重新选择。")

    while True:
        output_fn("\n请选择同步方式：")
        output_fn("[1] 只同步新增文档")
        output_fn("[2] 同步到指定日期，已下载的自动跳过")
        output_fn("[3] 同步指定日期范围，已下载的自动跳过")
        output_fn("[4] 强制重新同步全部文档")
        output_fn("[5] 只扫描，不下载")
        output_fn("[0] 退出")
        choice = input_fn("请输入选项：").strip()

        if choice == "0":
            return False
        if choice == "1":
            args.mode = "new"
            args.force = False
            return True
        if choice == "2":
            while True:
                args.end = input_fn("请输入截止日期（例如 2026-07-19）：").strip()
                if args.end:
                    args.end_date = parse_date_input(args.end)
                    args.start = None
                    args.start_date = None
                    args.mode = "range"
                    args.force = False
                    return True
                output_fn("截止日期不能为空，请重新输入。")
        if choice == "3":
            while True:
                args.start = input_fn("请输入开始日期（例如 2026-07-01）：").strip()
                if args.start:
                    break
                output_fn("开始日期不能为空，请重新输入。")
            while True:
                args.end = input_fn("请输入结束日期（例如 2026-07-19）：").strip()
                if args.end:
                    break
                output_fn("结束日期不能为空，请重新输入。")
            args.start_date = parse_date_input(args.start)
            args.end_date = parse_date_input(args.end)
            args.mode = "range"
            args.force = False
            return True
        if choice == "4":
            output_fn("警告：此操作会强制重新下载所选格式的全部文档！")
            confirmation = input_fn("请输入 FORCE 确认继续：").strip()
            if confirmation != "FORCE":
                output_fn("已取消强制重新下载。")
                return False
            args.mode = "force"
            args.force = True
            return True
        if choice == "5":
            args.discover_only = True
            return True
        output_fn("无效的同步方式选项，请重新选择。")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export Shimo documents as Word, PDF, Markdown, or images.")
    parser.add_argument("--format", choices=[*EXPORT_FORMATS, "all"], default="word", help="Export format (Word keeps the stable V5 path)")
    parser.add_argument("--url", help="Single Shimo document URL")
    parser.add_argument("--urls", nargs="*", help="One or more Shimo document URLs")
    parser.add_argument("--url-file", type=Path, help="Text file containing one Shimo URL per line")
    parser.add_argument("--folder-url", help="Shimo folder URL; discover documents automatically")
    parser.add_argument("--discover-only", action="store_true", help="Only discover and print folder document URLs; do not download")
    parser.add_argument(
        "--skip-title-keywords",
        nargs="*",
        default=["未完成", "待补", "草稿"],
        help="Skip documents whose title contains any of these keywords",
    )
    parser.add_argument("--output", type=Path, default=None, help="Single-document output path (extension follows --format)")
    parser.add_argument("--output-dir", type=Path, default=Path("exports"), help="Base export directory; official Shimo filenames are kept here")
    parser.add_argument("--backup-dir", type=Path, default=Path("backup"), help="Directory containing one sync database per format")
    parser.add_argument("--backup-json", type=Path, default=None, help="Custom sync database path for a single format")
    parser.add_argument("--report", type=Path, default=Path("backup-report.txt"), help="Human-readable sync report path")
    parser.add_argument("--profile-dir", type=Path, default=Path(".shimo-browser-profile"), help="Persistent browser profile for Shimo login state")
    parser.add_argument("--mode", choices=["all", "new", "7days", "30days", "range", "single", "force"], default="new")
    parser.add_argument("--start", help="Start date for range mode, e.g. 26.7.01 or 2026-07-01")
    parser.add_argument("--end", help="End date for range mode, e.g. 26.7.15 or 2026-07-15")
    parser.add_argument("--updated-at", help="Known Shimo last modified time for a single document")
    parser.add_argument("--force", action="store_true", help="Export even when backup.json says content is unchanged")
    parser.add_argument("--debug", action="store_true", help="Print selector, URL, title, and DOM diagnostics")
    parser.add_argument("--dump-buttons", action="store_true", help="Print visible buttons/menuitems and exit after page load")
    parser.add_argument("--debug-dir", type=Path, default=Path("debug"), help="Directory for timeout.png and timeout.html")
    parser.add_argument("--timeout", type=int, default=45000, help="Page/download timeout in milliseconds")
    parser.add_argument("--limit", type=int, default=None, help="Only process the first N eligible documents")
    parser.add_argument("--headed", action="store_true", help="Run Chromium with a visible window")
    parser.add_argument("--interactive", action="store_true", help="Prompt for folder, format, and sync mode in Python")
    args = parser.parse_args(argv)
    args.start_date = parse_date_input(args.start) if args.start else None
    args.end_date = parse_date_input(args.end) if args.end else None
    if args.mode == "7days":
        args.start_date = datetime.now().date() - timedelta(days=7)
    elif args.mode == "30days":
        args.start_date = datetime.now().date() - timedelta(days=30)
    elif args.mode in {"all", "force"}:
        args.force = True
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if args.interactive and not configure_interactively(args):
        return 0
    explicit_urls = urls_from_args(args)

    if args.format == "all" and args.output is not None:
        print("[error] --output cannot be used with --format all; use --output-dir.")
        return 1

    if not explicit_urls and not args.folder_url:
        print("[error] No Shimo URL provided. Use --url, --urls, --url-file, or --folder-url.")
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        print("[error] Missing dependency: install playwright and run `playwright install chromium`.")
        print(f"[error] {exc}")
        return 1

    stats = SyncStats()
    report_lines: list[str] = []

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(args.profile_dir),
            headless=not args.headed,
            accept_downloads=True,
        )
        page = context.new_page()

        try:
            discovered_items: list[tuple[str, str]] = []
            if args.folder_url:
                discovered_items = discover_documents_from_folder(
                    page=page,
                    folder_url=args.folder_url,
                    debug=args.debug,
                    timeout_ms=args.timeout,
                    debug_dir=args.debug_dir,
                )

            title_hints: dict[str, str] = {
                normalize_shimo_url(url): title
                for url, title in discovered_items
            }

            urls = dedupe_urls(
                [
                    *explicit_urls,
                    *(url for url, _title in discovered_items),
                ]
            )

            if args.discover_only:
                print("[discover] document URLs:")
                for url in urls:
                    title = title_hints.get(url, "")
                    print(f"{title}\t{url}" if title else url)
                return 0 if urls else 2

            if not urls:
                print("[error] No Shimo document URLs were discovered.")
                return 2

            print(f"[sync] documents discovered: {len(urls)}")

            # Pre-filter using folder titles before opening each document.
            # This matters a lot for folders with ~1000 diaries.
            eligible: list[str] = []
            skip_keywords = [
                item.strip()
                for item in (args.skip_title_keywords or [])
                if item.strip()
            ]

            for url in urls:
                title_hint = title_hints.get(url, "")

                if title_hint:
                    matched_keyword = next(
                        (word for word in skip_keywords if word in title_hint),
                        None,
                    )
                    if matched_keyword:
                        stats.skipped += 1
                        report_lines.append(
                            f"跳过（标题含 {matched_keyword}）：{title_hint} {url}"
                        )
                        continue

                    if args.start_date or args.end_date:
                        if not in_date_range(
                            title_hint,
                            args.start_date,
                            args.end_date,
                        ):
                            stats.skipped += 1
                            report_lines.append(
                                f"跳过（日期范围外）：{title_hint} {url}"
                            )
                            continue

                format_args = [args_for_format(args, fmt) for fmt in selected_formats(args)]
                if all(
                    can_skip_url_before_opening(
                        item.backup_json,
                        url,
                        mode=item.mode,
                        force=item.force,
                    )
                    for item in format_args
                ):
                    previous = previous_metadata(format_args[0].backup_json, url) or {}
                    title = (
                        previous.get("title")
                        if isinstance(previous.get("title"), str)
                        else (title_hint or url)
                    )
                    stats.skipped += 1
                    report_lines.append(f"跳过（已备份）：{title} {url}")
                    continue

                eligible.append(url)

            print(
                f"[sync] need to open/download this run: {len(eligible)} "
                f"(pre-skipped: {stats.skipped})"
            )

            if args.limit is not None:
                if args.limit < 1:
                    print("[error] --limit must be at least 1")
                    return 1
                eligible = eligible[:args.limit]
                print(f"[sync] --limit applied: {len(eligible)} document(s)")

            for index, url in enumerate(eligible, start=1):
                print(f"[sync] {index}/{len(eligible)}")
                for export_format in selected_formats(args):
                    format_args = args_for_format(args, export_format)
                    print(f"[sync] format: {export_format}")
                    # export_one records its own failure and returns, so a failed
                    # format never prevents the remaining formats from running.
                    export_one(page, format_args, url, stats, report_lines)

        finally:
            context.close()

    last_sync = datetime.now().strftime("%Y-%m-%d %H:%M")
    write_report(args.report, stats, args.output_dir, last_sync, report_lines)
    print("[summary]")
    print(f"新增：{stats.added}")
    print(f"更新：{stats.updated}")
    print(f"跳过：{stats.skipped}")
    print(f"失败：{stats.failed}")
    print(f"导出目录：{args.output_dir}")
    print(f"最后同步：{last_sync}")
    return 0 if stats.failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
