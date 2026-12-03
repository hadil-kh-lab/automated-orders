from io import BytesIO

from pypdf import PdfReader


class PdfTextError(Exception):
    """A safe PDF validation or extraction failure."""


def extract_pdf_text(pdf_bytes: bytes) -> str:
    if not isinstance(pdf_bytes, bytes):
        raise PdfTextError("PDF file data must be provided as bytes.")
    if not pdf_bytes:
        raise PdfTextError("The PDF file must not be empty.")
    if len(pdf_bytes) > 5 * 1024 * 1024:
        raise PdfTextError("The PDF file must not exceed 5 MiB.")

    try:
        with BytesIO(pdf_bytes) as stream:
            with PdfReader(stream, strict=True) as reader:
                if reader.is_encrypted:
                    raise PdfTextError("Encrypted PDFs are not supported. Upload an unencrypted PDF.")

                page_count = len(reader.pages)
                if page_count > 10:
                    raise PdfTextError("PDFs may contain at most 10 pages.")
                if page_count == 0:
                    raise PdfTextError("The PDF has no readable text. Scanned pages need OCR before processing.")

                parts: list[str] = []
                text_length = 0
                for page_number, page in enumerate(reader.pages, start=1):
                    text = page.extract_text() or ""
                    if not text.strip():
                        raise PdfTextError(
                            f"Page {page_number} has no readable text. "
                            "Scanned pages need OCR before processing."
                        )
                    text_length += len(text) + (1 if parts else 0)
                    if text_length > 20_000:
                        raise PdfTextError("Extracted PDF text must not exceed 20,000 characters.")
                    parts.append(text)

                return "\n".join(parts)
    except PdfTextError:
        raise
    except Exception:
        # Malformed PDFs can raise exceptions beyond pypdf's own error classes.
        raise PdfTextError("The file could not be read as a valid PDF.") from None
