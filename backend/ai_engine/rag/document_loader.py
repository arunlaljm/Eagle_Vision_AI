
from pathlib import Path
import pymupdf


# Project paths
BACKEND_DIR = Path(__file__).resolve().parents[2]

DOCUMENT_DIR = BACKEND_DIR / "storage" / "documents"

OUTPUT_DIR = BACKEND_DIR / "storage" / "extracted_text"


def load_pdf_document(pdf_path):

    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"PDF file not found: {pdf_path}"
        )

    extracted_pages = []

    print("\nLoading PDF document...")

    with pymupdf.open(pdf_path) as document:

        print("Total pages:", len(document))

        for page_number, page in enumerate(document, start=1):

            page_text = page.get_text("text", sort=True)

            extracted_pages.append({
                "page": page_number,
                "text": page_text,
                "source": pdf_path.name
            })

            print(
                f"Extracted page {page_number}/{len(document)}"
            )

    total_characters = sum(
        len(page["text"]) for page in extracted_pages
    )

    print("\nPDF extraction completed!")
    print("Total pages:", len(extracted_pages))
    print("Total characters:", total_characters)

    return extracted_pages


def save_extracted_text(extracted_pages, filename):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_path = OUTPUT_DIR / filename

    with open(output_path, "w", encoding="utf-8") as file:

        for page in extracted_pages:

            file.write(
                f"\n\n--- PAGE {page['page']} ---\n\n"
            )

            file.write(page["text"])

    print("\nExtracted text saved to:", output_path)

    return output_path
