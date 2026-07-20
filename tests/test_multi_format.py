import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shimo_export"))

from export_shimo_documents import (  # noqa: E402
    FORMATS,
    ExportMetadata,
    format_paths,
    now_iso,
    parse_date_input,
    selected_formats,
    should_process,
    suggested_filename,
    update_backup_state,
)


class FakeDownload:
    def __init__(self, name):
        self.suggested_filename = name


class MultiFormatTests(unittest.TestCase):
    def test_all_formats_and_paths_are_isolated(self):
        configs = selected_formats("all")
        self.assertEqual([item.key for item in configs], ["word", "pdf", "markdown", "image"])
        paths = [format_paths(Path("exports"), Path("backup"), item) for item in configs]
        self.assertEqual(len({backup for _, backup in paths}), 4)
        self.assertEqual(paths[3], (Path("exports/Images"), Path("backup/image.json")))

    def test_backup_skip_is_format_specific_and_force_is_only_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            local = root / "exports/Word/a.docx"
            local.parent.mkdir(parents=True)
            local.write_bytes(b"word")
            word_backup = root / "backup/word.json"
            pdf_backup = root / "backup/pdf.json"
            update_backup_state(word_backup, ExportMetadata(
                title="26.7.10", url="https://shimo.im/docs/abc",
                local_filename=local.name, local_path=str(local), downloaded_at=now_iso(),
                shimo_updated_at=None, content_hash="x", export_format="word",
            ))
            common = dict(title="26.7.10", url="https://shimo.im/docs/abc", start=None, end=None)
            self.assertEqual(should_process(backup_path=word_backup, mode="new", **common), (False, "该格式已备份"))
            self.assertEqual(should_process(backup_path=pdf_backup, mode="new", **common), (True, ""))
            self.assertEqual(should_process(backup_path=word_backup, mode="force", **common), (True, ""))

    def test_date_range_still_skips_existing_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            local = root / "a.pdf"
            local.write_bytes(b"pdf")
            backup = root / "pdf.json"
            update_backup_state(backup, ExportMetadata(
                title="26.7.10", url="u", local_filename="a.pdf", local_path=str(local),
                downloaded_at=now_iso(), shimo_updated_at=None, content_hash="x", export_format="pdf",
            ))
            result = should_process(
                title="26.7.10", url="u", backup_path=backup, mode="range",
                start=parse_date_input("2026-07-01"), end=parse_date_input("2026-07-31"),
            )
            self.assertEqual(result, (False, "该格式已备份"))
            outside = should_process(
                title="26.8.10", url="v", backup_path=backup, mode="range",
                start=parse_date_input("2026-07-01"), end=parse_date_input("2026-07-31"),
            )
            self.assertEqual(outside, (False, "日期范围外"))

    def test_missing_folder_title_defers_date_filter_until_page_open(self):
        with tempfile.TemporaryDirectory() as directory:
            result = should_process(
                title="", url="u", backup_path=Path(directory) / "word.json",
                mode="range", start=parse_date_input("2026-07-01"),
                end=parse_date_input("2026-07-31"),
            )
            self.assertEqual(result, (True, ""))

    def test_image_keeps_server_extension(self):
        self.assertEqual(suggested_filename(FakeDownload("日记图片.zip"), FORMATS["image"]), "日记图片.zip")
        self.assertEqual(suggested_filename(FakeDownload("页面.png"), FORMATS["image"]), "页面.png")


class WindowsLauncherTests(unittest.TestCase):
    @staticmethod
    def launcher_text(name):
        data = (ROOT / name).read_bytes()
        if not data.startswith(b"\xef\xbb\xbf"):
            raise AssertionError(f"{name} must use a UTF-8 BOM")
        return data.decode("utf-8-sig")

    def test_export_launcher_requires_project_venv(self):
        text = self.launcher_text("一键导出石墨文档.cmd")
        self.assertIn("chcp 65001", text)
        self.assertIn('if not exist "%VENV_PYTHON%"', text)
        self.assertIn("安装运行环境_Windows.cmd", text)
        self.assertNotIn('set "PYTHON_EXE=python"', text)
        self.assertIn('"%VENV_PYTHON%" "%SCRIPT%"', text)

    def test_installer_detection_order_and_commands(self):
        text = self.launcher_text("安装运行环境_Windows.cmd")
        venv_check = text.index('if exist "%VENV_PYTHON%"')
        py_check = text.index("py -3 --version")
        python_check = text.index('python -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)"')
        self.assertLess(venv_check, py_check)
        self.assertLess(py_check, python_check)
        self.assertIn("%BASE_PYTHON% -m venv .venv", text)
        self.assertIn('"%VENV_PYTHON%" -m pip install -r requirements.txt', text)
        self.assertIn('"%VENV_PYTHON%" -m playwright install chromium', text)

    def test_installer_has_clear_failure_and_new_launcher_message(self):
        text = self.launcher_text("安装运行环境_Windows.cmd")
        self.assertIn("请安装 Python 3，并重新运行安装脚本。", text)
        self.assertIn("一键导出石墨文档.cmd", text)
        self.assertNotIn("一键批量导出石墨Word_稳定版.cmd", text)


if __name__ == "__main__":
    unittest.main()
