from pathlib import Path
from zipfile import ZipFile, BadZipFile
import csv
import re
import xml.etree.ElementTree as ET

BASE_DIR = Path(__file__).resolve().parent
OUT_CSV = BASE_DIR / "diary_stats.csv"
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

def find_exports_folder():
    candidates = []

    # Common locations relative to tools/shimo_export
    for p in [
        BASE_DIR / "exports",
        BASE_DIR.parent / "exports",
        BASE_DIR.parent.parent / "exports",
        Path.cwd() / "exports",
    ]:
        if p.exists() and p.is_dir():
            docx_count = len(list(p.glob("*.docx")))
            if docx_count > 0:
                candidates.append((docx_count, p))

    # Fallback: search project root for folders named exports
    project_root = BASE_DIR.parent.parent if len(BASE_DIR.parents) >= 2 else BASE_DIR
    if project_root.exists():
        try:
            for p in project_root.rglob("exports"):
                if p.is_dir():
                    docx_count = len(list(p.glob("*.docx")))
                    if docx_count > 0:
                        candidates.append((docx_count, p))
        except Exception:
            pass

    # Deduplicate, then choose the folder with the most Word files
    unique = {}
    for count, p in candidates:
        unique[str(p.resolve())] = (count, p)

    if not unique:
        return None

    return max(unique.values(), key=lambda x: x[0])[1]


def extract_stats(path: Path):
    text_parts = []

    with ZipFile(path, "r") as z:
        names = z.namelist()

        image_count = sum(
            1 for name in names
            if name.startswith("word/media/") and not name.endswith("/")
        )

        xml_targets = [
            n for n in names
            if n == "word/document.xml"
            or re.fullmatch(r"word/header\d+\.xml", n)
            or re.fullmatch(r"word/footer\d+\.xml", n)
            or n in {"word/footnotes.xml", "word/endnotes.xml", "word/comments.xml"}
        ]

        for xml_name in xml_targets:
            try:
                root = ET.fromstring(z.read(xml_name))
                for node in root.iter():
                    if node.tag == W_NS + "t" and node.text:
                        text_parts.append(node.text)
            except Exception:
                pass

    text = "\n".join(text_parts)
    nonspace_chars = len(re.sub(r"\s+", "", text))
    chinese_chars = len(re.findall(r"[\u3400-\u4DBF\u4E00-\u9FFF]", text))

    return nonspace_chars, chinese_chars, image_count


def main():
    print("=" * 60)
    print("Diary Word statistics")
    print("=" * 60)

    export_dir = find_exports_folder()

    if export_dir is None:
        print("ERROR: could not find an exports folder containing .docx files.")
        print(f"Script folder: {BASE_DIR}")
        input("\nPress Enter to exit...")
        return

    docs = sorted(export_dir.glob("*.docx"))

    print(f"Found exports folder: {export_dir}")
    print(f"Found Word files: {len(docs)}")
    print()

    rows = []
    total_chars = 0
    total_chinese = 0
    total_images = 0
    docs_with_images = 0
    failed = []

    for i, doc in enumerate(docs, 1):
        try:
            chars, chinese, images = extract_stats(doc)
            rows.append([doc.name, chars, chinese, images])
            total_chars += chars
            total_chinese += chinese
            total_images += images

            if images > 0:
                docs_with_images += 1

            print(f"[{i}/{len(docs)}] {doc.name} | chars={chars} | chinese={chinese} | images={images}")

        except (BadZipFile, OSError, RuntimeError) as e:
            failed.append((doc.name, str(e)))
            print(f"[FAILED] {doc.name}: {e}")

    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["file_name", "nonspace_chars", "chinese_chars", "images"])
        writer.writerows(rows)

    avg_chars = total_chars / len(rows) if rows else 0

    print("\n" + "=" * 60)
    print("DONE")
    print(f"Exports folder: {export_dir}")
    print(f"Word files: {len(docs)}")
    print(f"Successfully scanned: {len(rows)}")
    print(f"Failed: {len(failed)}")
    print(f"Total non-space characters: {total_chars:,}")
    print(f"Chinese characters: {total_chinese:,}")
    print(f"Average characters per file: {avg_chars:,.0f}")
    print(f"Total images: {total_images:,}")
    print(f"Files containing images: {docs_with_images}")
    print(f"CSV report: {OUT_CSV}")
    print("=" * 60)

    input("\nPress Enter to exit...")


if __name__ == "__main__":
    main()
