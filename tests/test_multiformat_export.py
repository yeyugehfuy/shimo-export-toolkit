import argparse
import tempfile
import unittest
from pathlib import Path

from shimo_export.export_shimo_documents import (
    EXPORT_FORMATS,
    args_for_format,
    configure_interactively,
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
    def interactive_args(self, answers):
        args = parse_args(["--interactive", "--headed", "--limit", "1", "--debug"])
        answers = iter(answers)
        output = []
        proceed = configure_interactively(args, lambda _prompt: next(answers), output.append)
        return args, proceed, output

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
        self.assertTrue(all(byte < 128 for byte in launcher))
        self.assertNotIn(b"\n", launcher.replace(b"\r\n", b""))
        text = launcher.decode("ascii")
        self.assertEqual("@echo off", text.splitlines()[0])
        self.assertIn('cd /d "%~dp0"', text)
        self.assertNotIn("set /p", text.lower())
        self.assertIn("--interactive --headed %*", text)
        self.assertIn('if not exist ".venv\\Scripts\\python.exe"', text)
        self.assertNotIn('set "PYTHON_EXE=python"', text)
        self.assertIn("exit /b 1", text)

    def test_interactive_word_new(self):
        args, proceed, _ = self.interactive_args(["folder", "1", "1"])
        self.assertTrue(proceed)
        self.assertEqual(("word", "new"), (args.format, args.mode))

    def test_interactive_pdf_end_date(self):
        args, proceed, _ = self.interactive_args(["folder", "2", "2", "2026-07-19"])
        self.assertTrue(proceed)
        self.assertEqual(("pdf", "range", "2026-07-19"), (args.format, args.mode, args.end_date.isoformat()))

    def test_interactive_markdown_date_range(self):
        args, proceed, _ = self.interactive_args(["folder", "3", "3", "2026-07-01", "2026-07-19"])
        self.assertTrue(proceed)
        self.assertEqual(("markdown", "2026-07-01", "2026-07-19"), (args.format, args.start_date.isoformat(), args.end_date.isoformat()))

    def test_interactive_image_force(self):
        args, proceed, _ = self.interactive_args(["folder", "4", "4", "FORCE"])
        self.assertTrue(proceed)
        self.assertEqual(("image", "force", True), (args.format, args.mode, args.force))

    def test_interactive_all_formats(self):
        args, proceed, _ = self.interactive_args(["folder", "5", "1"])
        self.assertTrue(proceed)
        self.assertEqual("all", args.format)

    def test_interactive_discover_only(self):
        args, proceed, _ = self.interactive_args(["folder", "2", "5"])
        self.assertTrue(proceed)
        self.assertTrue(args.discover_only)

    def test_interactive_exit(self):
        _args, proceed, _ = self.interactive_args(["folder", "1", "0"])
        self.assertFalse(proceed)

    def test_interactive_invalid_options_retry(self):
        args, proceed, output = self.interactive_args(["folder", "bad", "2", "bad", "1"])
        self.assertTrue(proceed)
        self.assertEqual(("pdf", "new"), (args.format, args.mode))
        self.assertTrue(any("无效" in line for line in output))

    def test_interactive_empty_folder_retries(self):
        args, proceed, output = self.interactive_args(["", "folder", "1", "1"])
        self.assertTrue(proceed)
        self.assertEqual("folder", args.folder_url)
        self.assertTrue(any("不能为空" in line for line in output))

    def test_interactive_preserves_limit_and_debug(self):
        args, proceed, _ = self.interactive_args(["folder", "1", "1"])
        self.assertTrue(proceed)
        self.assertEqual(1, args.limit)
        self.assertTrue(args.debug)


if __name__ == "__main__":
    unittest.main()
