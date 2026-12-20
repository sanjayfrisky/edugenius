
from pypdf import PdfReader
from io import BytesIO
import logging

logger = logging.getLogger(__name__)


def extract_pdf_text(pdf_file):

    try:
        # Read uploaded PDF
        pdf_bytes = BytesIO(pdf_file)
        reader = PdfReader(pdf_bytes)

        # Count pages
        total_pages = len(reader.pages)

        # Validate page limit
        if total_pages == 0:
            return None, "The uploaded PDF is empty."

        if total_pages > 15:
            return None, "PDF exceeds the maximum limit of 15 pages."

        # Extract text from all pages
        extracted_text = ""

        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""

            extracted_text += (
                f"\n\n--- Page {page_number} ---\n"
                + page_text
            )

        # Validate extracted content
        if not extracted_text.strip():
            return None, "No readable text found in this PDF."

        return extracted_text, None

    except Exception as error:
        logger.error("PDF parsing failed (error_type=%s).", type(error).__name__)
        return None, "The PDF could not be read. Please check the file and try again."
