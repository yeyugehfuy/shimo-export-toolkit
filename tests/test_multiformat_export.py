import argparse
import tempfile
import unittest
from pathlib import Path

from shimo_export.export_shimo_documents import (
    EXPORT_FORMATS,
    args_for_format,
    downloaded_filename,
    parse_args,
    selected_formats,
    update_backup_state,
    previous_metadata,
    ExportMetadata,
)


class FakeDownload:
    def __init__(self, name):
        self.suggested_filename = name


class MultiFormatArchitectureTests(unittest.TestCase):
    def base_args(self, root: Path, export_format: str = "all"):
        return parse_args([
            "--url", "https://shimo.im/docs/test",
            "--format", export_format,
            "--backup-dir", str(root / "backup"),
            "--output-dir", str(root / "exports"),
            "--limit", "1",
        ])

    def test_each_format_has_isolated_backup_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.base_args(Path(tmp))
            configured = {fmt: args_for_format(args, fmt) for fmt in EXPORT_FORMATS}
            self.assertEqual(4, len({item.backup_json for item in configured.values()}))
            self.assertEqual(4, len({item.output_dir for item in configured.values()}))
            self.assertEqual(
                {"word.json", "pdf.json", "markdown.json", "image.json"},
                {item.backup_json.name for item in configured.values()},
            )
            self.assertEqual(
                {"Word", "PDF", "Markdown", "Images"},
                {item.output_dir.name for item in configured.values()},
            )

    def test_backup_record_is_visible_only_to_its_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.base_args(Path(tmp))
            paths = {fmt: args_for_format(args, fmt).backup_json for fmt in EXPORT_FORMATS}
            metadata = ExportMetadata(
                title="test", url="url", local_filename="test.pdf",
                local_path="test.pdf", downloaded_at="now",
                shimo_updated_at=None, content_hash="hash", export_format="pdf",
            )
            update_backup_state(paths["pdf"], metadata)
            self.assertIsNotNone(previous_metadata(paths["pdf"], "url"))
            for fmt in ("word", "markdown", "image"):
                self.assertIsNone(previous_metadata(paths[fmt], "url"))

    def test_date_range_keeps_format_backup_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = parse_args([
                "--url", "https://shimo.im/docs/test", "--format", "all",
                "--mode", "range", "--start", "2026-07-01",
                "--end", "2026-07-19", "--backup-dir", str(root / "backup"),
            ])
            self.assertEqual("2026-07-01", args.start_date.isoformat())
            self.assertEqual("2026-07-19", args.end_date.isoformat())
            self.assertEqual(
                4,
                len({args_for_format(args, fmt).backup_json for fmt in EXPORT_FORMATS}),
            )

    def test_all_selects_every_format_with_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.base_args(Path(tmp))
            self.assertEqual(EXPORT_FORMATS, selected_formats(args))
            self.assertEqual(1, args.limit)

            for fmt in selected_formats(args):
                format_args = args_for_format(args, fmt)
                update_backup_state(
                    format_args.backup_json,
                    ExportMetadata(
                        title=fmt, url="url", local_filename=f"test-{fmt}",
                        local_path=f"test-{fmt}", downloaded_at="now",
                        shimo_updated_at=None, content_hash=fmt, export_format=fmt,
                    ),
                )
            for fmt in EXPORT_FORMATS:
                record = previous_metadata(args_for_format(args, fmt).backup_json, "url")
                self.assertEqual(fmt, record["export_format"])

    def test_image_preserves_suggested_extension(self):
        for name in ("document.png", "document.jpg", "document.jpeg", "document.zip", "document.webp"):
            self.assertEqual(name, downloaded_filename(FakeDownload(name), "image"))
        self.assertEqual("document.png", downloaded_filename(FakeDownload("document"), "image"))

    def test_windows_launcher_encoding_and_argument_forwarding(self):
        launcher = Path("一键导出石墨文档.cmd").read_bytes()
        self.assertFalse(launcher.startswith(b"\xef\xbb\xbf"))
        self.assertNotEqual(b"\xef\xbb\xbf", launcher[:3])
        self.assertNotIn(b"\n", launcher.replace(b"\r\n", b""))
        text = launcher.decode("utf-8")
        self.assertEqual("@echo off", text.splitlines()[0])
        self.assertEqual("chcp 65001 >nul", text.splitlines()[1])
        self.assertIn('cd /d "%~dp0"', text)
        self.assertIn('set "EXPORT_FORMAT=all"', text)
        self.assertIn("--headed %*", text)

    def test_windows_launcher_sync_menu_argument_mapping(self):
        text = Path("一键导出石墨文档.cmd").read_text(encoding="utf-8")
        for choice, label in (
            ("1", "只同步新增文档"),
            ("2", "同步到指定日期"),
            ("3", "同步指定日期范围"),
            ("4", "强制重新同步全部文档"),
            ("5", "只扫描，不下载"),
            ("0", "退出"),
        ):
            self.assertIn(f"[{choice}] {label}", text)
        self.assertIn("--mode new --headed %*", text)
        self.assertIn('--mode range --end "!END_DATE!" --headed %*', text)
        self.assertIn(
            '--mode range --start "!START_DATE!" --end "!END_DATE!" --headed %*',
            text,
        )
        self.assertIn("--mode force --headed %*", text)
        self.assertIn("--discover-only --headed %*", text)
        self.assertIn('if not "!FORCE_CONFIRM!"=="FORCE"', text)


if __name__ == "__main__":
    unittest.main()
