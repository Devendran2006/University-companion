
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
import pandas as pd
from docx import Document
from PIL import Image
import pytesseract


# Project base directory
BASE_DIR = Path(__file__).resolve().parent.parent

APPROVED_DIR = BASE_DIR / "uploads" / "approved"


# Tesseract path (Windows)
# If Tesseract is installed in another location,
# change this path.
TESSERACT_PATH = Path(
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

if TESSERACT_PATH.exists():
    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_PATH)


def extract_pdf(file_path):
    """Extract text from PDF. Use OCR for scanned pages."""

    results = []

    pdf = fitz.open(file_path)

    for page_number, page in enumerate(pdf, start=1):

        text = page.get_text("text").strip()

        # If the page has no selectable text, use OCR
        if not text:
            pix = page.get_pixmap(
                matrix=fitz.Matrix(2, 2),
                alpha=False
            )

            image = Image.frombytes(
                "RGB",
                [pix.width, pix.height],
                pix.samples
            )

            try:
                text = pytesseract.image_to_string(
                    image,
                    lang="eng+tam"
                ).strip()
            except Exception as error:
                text = ""

        if text:
            results.append({
                "page_number": page_number,
                "text": text
            })

    pdf.close()

    return results


def extract_docx(file_path):
    """Extract paragraphs and tables from Word documents."""

    document = Document(file_path)

    text_parts = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            text_parts.append(paragraph.text.strip())

    for table_index, table in enumerate(document.tables, start=1):
        text_parts.append(f"Table {table_index}:")

        for row in table.rows:
            row_text = " | ".join(
                cell.text.strip() for cell in row.cells
            )
            text_parts.append(row_text)

    return [{
        "page_number": None,
        "text": "\n".join(text_parts)
    }] if text_parts else []


def extract_txt(file_path):
    """Extract text from TXT files."""

    try:
        with open(file_path, "r", encoding="utf-8-sig") as file:
            text = file.read()
    except UnicodeDecodeError:
        with open(file_path, "r", encoding="cp1252") as file:
            text = file.read()

    text = text.strip()

    return [{
        "page_number": None,
        "text": text
    }] if text else []


def extract_xlsx(file_path):
    """Extract text from Excel sheets."""

    excel_file = pd.ExcelFile(file_path)

    results = []

    for sheet_name in excel_file.sheet_names:

        dataframe = pd.read_excel(
            excel_file,
            sheet_name=sheet_name
        )

        text = dataframe.fillna("").to_string(index=False)

        if text.strip():
            results.append({
                "page_number": None,
                "sheet_name": sheet_name,
                "text": f"Sheet: {sheet_name}\n{text}"
            })

    return results


def extract_image(file_path):
    """Extract text from JPG and PNG using OCR."""

    image = Image.open(file_path).convert("RGB")

    text = pytesseract.image_to_string(
        image,
        lang="eng"
    ).strip()

    return [{
        "page_number": None,
        "text": text
    }] if text else []


def extract_document(document_id, user_id, stored_name, file_type):
    """
    Extract only approved documents from the approved folder.
    """

    with __import__("sqlite3").connect(
        BASE_DIR / "database" / "users.db"
    ) as connection:

        document = connection.execute(
            """
            SELECT original_name, status
            FROM documents
            WHERE id = ? AND user_id = ?
            """,
            (document_id, user_id)
        ).fetchone()

    if not document:
        raise ValueError("Document not found.")

    original_name, status = document

    if status != "approved":
        raise PermissionError(
            "Only approved documents can be processed."
        )

    file_path = APPROVED_DIR / str(user_id) / stored_name

    if not file_path.is_file():
        raise FileNotFoundError("Approved document file not found.")

    extension = file_path.suffix.lower()

    if extension == ".pdf":
        extracted = extract_pdf(file_path)

    elif extension == ".docx":
        extracted = extract_docx(file_path)

    elif extension == ".txt":
        extracted = extract_txt(file_path)

    elif extension == ".xlsx":
        extracted = extract_xlsx(file_path)

    elif extension in [".png", ".jpg", ".jpeg"]:
        extracted = extract_image(file_path)

    else:
        raise ValueError("Unsupported document format.")

    # Add source information to every extracted page/sheet
    for item in extracted:
        item["document_id"] = document_id
        item["user_id"] = user_id
        item["document_name"] = original_name
        item["file_type"] = extension

    return extracted
