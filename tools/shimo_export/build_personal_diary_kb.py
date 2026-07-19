from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile, BadZipFile
import csv
import hashlib
import json
import re
import shutil
import xml.etree.ElementTree as ET

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent
EXPORT_DIR = PROJECT_ROOT / "exports"
KB_DIR = PROJECT_ROOT / "personal_diary_kb"
DIARY_DIR = KB_DIR / "diaries"
IMAGE_ROOT = KB_DIR / "images"
INDEX_CSV = KB_DIR / "index.csv"
MANIFEST_JSON = KB_DIR / "manifest.json"
SUMMARY_TXT = KB_DIR / "summary.txt"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
W = "{%s}" % NS["w"]
R = "{%s}" % NS["r"]
A = "{%s}" % NS["a"]
PR = "{%s}" % NS["pr"]


def safe_name(name: str, max_len: int = 80) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name)
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    return (name[:max_len] or "untitled").rstrip()


def file_id(path: Path) -> str:
    return hashlib.sha1(str(path).encode("utf-8", errors="ignore")).hexdigest()[:10]


def find_exports_folder() -> Path | None:
    candidates = [
        EXPORT_DIR,
        BASE_DIR / "exports",
        BASE_DIR.parent / "exports",
        Path.cwd() / "exports",
    ]
    found = []
    for p in candidates:
        if p.exists() and p.is_dir():
            n = len(list(p.glob("*.docx")))
            if n:
                found.append((n, p))
    if found:
        return max(found, key=lambda x: x[0])[1]

    try:
        for p in PROJECT_ROOT.rglob("exports"):
            if p.is_dir():
                n = len(list(p.glob("*.docx")))
                if n:
                    found.append((n, p))
    except Exception:
        pass

    return max(found, key=lambda x: x[0])[1] if found else None


def read_relationships(z: ZipFile) -> dict[str, str]:
    rels = {}
    rel_path = "word/_rels/document.xml.rels"
    if rel_path not in z.namelist():
        return rels

    root = ET.fromstring(z.read(rel_path))
    for rel in root:
        rid = rel.attrib.get("Id")
        target = rel.attrib.get("Target")
        if rid and target:
            if target.startswith("../"):
                target = target[3:]
            if not target.startswith("word/"):
                target = "word/" + target.lstrip("/")
            rels[rid] = target
    return rels


def paragraph_text_and_images(p, rels: dict[str, str]):
    parts = []
    image_targets = []

    for node in p.iter():
        if node.tag == W + "t" and node.text:
            parts.append(node.text)
        elif node.tag == W + "tab":
            parts.append("\t")
        elif node.tag in {W + "br", W + "cr"}:
            parts.append("\n")
        elif node.tag == A + "blip":
            rid = node.attrib.get(R + "embed")
            if rid and rid in rels:
                image_targets.append(rels[rid])

    text = "".join(parts).strip()
    return text, image_targets


def table_to_markdown(tbl) -> str:
    rows = []
    for tr in tbl.findall(".//w:tr", NS):
        cells = []
        for tc in tr.findall("./w:tc", NS):
            texts = []
            for t in tc.findall(".//w:t", NS):
                if t.text:
                    texts.append(t.text)
            cells.append(" ".join(texts).replace("|", "\\|").strip())
        if cells:
            rows.append(cells)

    if not rows:
        return ""

    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]

    out = []
    out.append("| " + " | ".join(rows[0]) + " |")
    out.append("| " + " | ".join(["---"] * width) + " |")
    for row in rows[1:]:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out)


def extract_docx(docx_path: Path, md_path: Path, image_dir: Path):
    with ZipFile(docx_path, "r") as z:
        names = set(z.namelist())
        if "word/document.xml" not in names:
            raise RuntimeError("word/document.xml not found")

        rels = read_relationships(z)
        root = ET.fromstring(z.read("word/document.xml"))
        body = root.find("w:body", NS)
        if body is None:
            raise RuntimeError("document body not found")

        md_lines = []
        used_images = []
        extracted_targets = set()

        for child in list(body):
            if child.tag == W + "p":
                text, img_targets = paragraph_text_and_images(child, rels)
                if text:
                    md_lines.append(text)
                    md_lines.append("")

                for target in img_targets:
                    if target not in names:
                        continue

                    image_dir.mkdir(parents=True, exist_ok=True)
                    src_name = Path(target).name
                    out_name = src_name
                    counter = 2
                    while (image_dir / out_name).exists() and target not in extracted_targets:
                        stem = Path(src_name).stem
                        suf = Path(src_name).suffix
                        out_name = f"{stem}_{counter}{suf}"
                        counter += 1

                    if target not in extracted_targets:
                        (image_dir / out_name).write_bytes(z.read(target))
                        extracted_targets.add(target)

                    rel_path = Path("..") / "images" / image_dir.name / out_name
                    md_lines.append(f"![image]({rel_path.as_posix()})")
                    md_lines.append("")
                    used_images.append(out_name)

            elif child.tag == W + "tbl":
                table_md = table_to_markdown(child)
                if table_md:
                    md_lines.append(table_md)
                    md_lines.append("")

        body_text = "\n".join(md_lines).strip()

        # Also extract media files that may not have appeared in the simple paragraph scan.
        media_targets = sorted(
            n for n in names if n.startswith("word/media/") and not n.endswith("/")
        )
        for target in media_targets:
            if target in extracted_targets:
                continue
            image_dir.mkdir(parents=True, exist_ok=True)
            out_name = Path(target).name
            counter = 2
            while (image_dir / out_name).exists():
                stem = Path(out_name).stem
                suf = Path(out_name).suffix
                out_name = f"{stem}_{counter}{suf}"
                counter += 1
            (image_dir / out_name).write_bytes(z.read(target))
            extracted_targets.add(target)
            used_images.append(out_name)

        nonspace_chars = len(re.sub(r"\s+", "", body_text))
        chinese_chars = len(re.findall(r"[\u3400-\u4DBF\u4E00-\u9FFF]", body_text))
        image_count = len(media_targets)

        title = docx_path.stem
        header = [
            f"# {title}",
            "",
            f"- Source: `{docx_path.name}`",
            f"- Non-space characters: {nonspace_chars}",
            f"- Chinese characters: {chinese_chars}",
            f"- Images: {image_count}",
            "",
            "---",
            "",
        ]

        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text("\n".join(header) + body_text + "\n", encoding="utf-8")

        return {
            "title": title,
            "source_file": docx_path.name,
            "markdown_file": str(md_path.relative_to(KB_DIR)).replace("\\", "/"),
            "nonspace_chars": nonspace_chars,
            "chinese_chars": chinese_chars,
            "images": image_count,
        }


def token_estimates(nonspace_chars: int):
    # Rough planning range for Chinese-heavy mixed text.
    low = int(nonspace_chars * 0.8)
    mid = int(nonspace_chars * 1.0)
    high = int(nonspace_chars * 1.3)
    return low, mid, high


def main():
    print("=" * 72)
    print("Build Personal Diary Knowledge Base")
    print("=" * 72)

    export_dir = find_exports_folder()
    if export_dir is None:
        print("ERROR: Could not find an exports folder containing .docx files.")
        print(f"Project root: {PROJECT_ROOT}")
        input("\nPress Enter to exit...")
        return

    docs = sorted(export_dir.glob("*.docx"))
    print(f"Exports folder : {export_dir}")
    print(f"Word files     : {len(docs)}")
    print(f"Knowledge base : {KB_DIR}")
    print()

    DIARY_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_ROOT.mkdir(parents=True, exist_ok=True)

    rows = []
    failed = []

    total_chars = 0
    total_chinese = 0
    total_images = 0
    with_images = 0

    for i, doc in enumerate(docs, 1):
        stem = safe_name(doc.stem, 70)
        uid = file_id(doc)
        md_name = f"{i:04d}_{stem}_{uid}.md"
        img_folder_name = f"{i:04d}_{uid}"
        md_path = DIARY_DIR / md_name
        image_dir = IMAGE_ROOT / img_folder_name

        try:
            info = extract_docx(doc, md_path, image_dir)
            rows.append(info)
            total_chars += info["nonspace_chars"]
            total_chinese += info["chinese_chars"]
            total_images += info["images"]
            if info["images"] > 0:
                with_images += 1

            print(
                f"[{i}/{len(docs)}] OK | chars={info['nonspace_chars']} "
                f"| images={info['images']} | {doc.name}"
            )
        except (BadZipFile, OSError, ET.ParseError, RuntimeError) as e:
            failed.append({"file": doc.name, "error": str(e)})
            print(f"[{i}/{len(docs)}] FAILED | {doc.name} | {e}")

    with INDEX_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "title",
                "source_file",
                "markdown_file",
                "nonspace_chars",
                "chinese_chars",
                "images",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    low_tok, mid_tok, high_tok = token_estimates(total_chars)

    manifest = {
        "source_exports_folder": str(export_dir),
        "word_files_found": len(docs),
        "successfully_converted": len(rows),
        "failed": failed,
        "total_nonspace_chars": total_chars,
        "total_chinese_chars": total_chinese,
        "total_images": total_images,
        "files_with_images": with_images,
        "rough_token_estimate": {
            "low": low_tok,
            "mid": mid_tok,
            "high": high_tok,
            "note": "Rough estimate only. Actual tokenizer varies by model.",
        },
    }
    MANIFEST_JSON.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    summary = f"""Personal Diary Knowledge Base Summary
====================================

Source folder: {export_dir}
Word files found: {len(docs)}
Successfully converted: {len(rows)}
Failed: {len(failed)}

Total non-space characters: {total_chars:,}
Chinese characters: {total_chinese:,}
Total images: {total_images:,}
Files containing images: {with_images}

Rough token planning range:
Low:  {low_tok:,}
Mid:  {mid_tok:,}
High: {high_tok:,}

Note:
- Token count is only a rough planning estimate.
- Actual token usage depends on the exact model/tokenizer.
- The knowledge base keeps each diary as a separate Markdown file.
- Images are extracted into the images folder and linked from Markdown when possible.

Files created:
- diaries/      Markdown diary files
- images/       Extracted images
- index.csv     One row per diary
- manifest.json Machine-readable summary
- summary.txt   Human-readable summary
"""
    SUMMARY_TXT.write_text(summary, encoding="utf-8")

    print("\n" + "=" * 72)
    print("DONE")
    print(f"Converted diaries : {len(rows)}")
    print(f"Failed             : {len(failed)}")
    print(f"Total characters   : {total_chars:,}")
    print(f"Total images       : {total_images:,}")
    print(f"Files with images  : {with_images}")
    print(f"Token estimate     : {low_tok:,} - {high_tok:,}")
    print(f"Knowledge base     : {KB_DIR}")
    print(f"Summary file       : {SUMMARY_TXT}")
    print("=" * 72)

    input("\nPress Enter to exit...")


if __name__ == "__main__":
    main()
