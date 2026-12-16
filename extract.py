import json
from pathlib import Path
import pymupdf

DOWNLOADS = Path.home() / "Downloads"
MIN_CHARS = 50


def parse_pdf(pdf_path):
    doc = pymupdf.open(pdf_path)
    pages = []
    flagged = []

    for i, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        char_count = len("".join(text.split()))
        is_scanned = char_count < MIN_CHARS

        if is_scanned:
            flagged.append(i)

        pages.append({
            "page": i,
            "char_count": char_count,
            "flagged": is_scanned,
            "text": text,
        })

    doc.close()
    return {
        "file": pdf_path.name,
        "total_pages": len(pages),
        "flagged_pages": flagged,
        "pages": pages,
    }


if __name__ == "__main__":
    files = [
        DOWNLOADS / "text_sample.pdf",
        DOWNLOADS / "scanned_sample.pdf",
    ]

    for file_path in files:
        if not file_path.exists():
            print(f"Missing: {file_path}")
            continue

        output = parse_pdf(file_path)
        print(json.dumps(output, indent=2))