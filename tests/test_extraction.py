import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


from pathlib import Path

import pymupdf as fitz
import pandas as pd

from docx import Document
from PIL import Image, ImageDraw, ImageFont

from document_processing.extraction_service import (
    extract_pdf,
    extract_docx,
    extract_txt,
    extract_xlsx,
    extract_image
)


BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "extraction_samples"
SAMPLE_DIR.mkdir(exist_ok=True)


# 1. Create TXT sample
txt_path = SAMPLE_DIR / "sample.txt"
txt_path.write_text(
    "Bharathidasan University document extraction test.",
    encoding="utf-8"
)


# 2. Create DOCX sample
docx_path = SAMPLE_DIR / "sample.docx"

document = Document()
document.add_heading("BDU Test Document", level=1)
document.add_paragraph("This is a document extraction test.")
document.save(docx_path)


# 3. Create XLSX sample
xlsx_path = SAMPLE_DIR / "sample.xlsx"

data = pd.DataFrame({
    "Department": ["CSE", "IT"],
    "Course": ["Computer Science", "Information Technology"]
})

data.to_excel(xlsx_path, index=False)


# 4. Create PDF with selectable text
pdf_path = SAMPLE_DIR / "sample.pdf"

pdf = fitz.open()
page = pdf.new_page()
page.insert_text(
    (50, 80),
    "BDU PDF Text Extraction Test",
    fontsize=18
)
pdf.save(pdf_path)
pdf.close()


# 5. Create image for OCR test
image_path = SAMPLE_DIR / "sample.png"

image = Image.new("RGB", (1400, 300), "white")
draw = ImageDraw.Draw(image)

try:
    font = ImageFont.truetype("arial.ttf", 60)
except OSError:
    font = ImageFont.load_default()

draw.text(
    (50, 100),
    "BDU UNIVERSITY OCR TEST",
    fill="black",
    font=font
)

image.save(image_path)


# 6. Create scanned PDF using the image
scanned_pdf_path = SAMPLE_DIR / "scanned.pdf"

pdf = fitz.open()
page = pdf.new_page(width=700, height=150)
page.insert_image(
    page.rect,
    filename=str(image_path)
)
pdf.save(scanned_pdf_path)
pdf.close()


# Run extraction tests
tests = [
    ("TXT", extract_txt(txt_path)),
    ("DOCX", extract_docx(docx_path)),
    ("XLSX", extract_xlsx(xlsx_path)),
    ("PDF", extract_pdf(pdf_path)),
    ("IMAGE OCR", extract_image(image_path)),
    ("SCANNED PDF OCR", extract_pdf(scanned_pdf_path))
]


print("\n========== BDU EXTRACTION TEST RESULTS ==========\n")

for name, results in tests:
    print(f"\n--- {name} ---")

    if results:
        for item in results:
            print("Page:", item.get("page_number"))
            print("Text:", item["text"][:500])
        print("STATUS: SUCCESS")
    else:
        print("STATUS: NO TEXT EXTRACTED")

print("\n========== TEST COMPLETED ==========")
