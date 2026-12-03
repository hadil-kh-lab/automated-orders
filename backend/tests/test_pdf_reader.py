from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import traceback
import unittest
from unittest.mock import MagicMock, Mock, patch

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import pdf_reader
from pdf_reader import PdfTextError, extract_pdf_text


def make_pdf(pages: list[str | None], password: str | None = None) -> bytes:
    """Build small local fixtures entirely in memory."""
    with BytesIO() as stream, PdfWriter() as writer:
        font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }))
        for text in pages:
            page = writer.add_blank_page(width=300, height=300)
            if text is not None:
                page[NameObject("/Resources")] = DictionaryObject({
                    NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
                })
                escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                content = DecodedStreamObject()
                content.set_data(f"BT /F1 12 Tf 20 250 Td ({escaped}) Tj ET".encode("ascii"))
                page[NameObject("/Contents")] = writer._add_object(content)
        if password is not None:
            writer.encrypt(password)
        writer.write(stream)
        return stream.getvalue()


class PdfReaderTests(unittest.TestCase):
    def mock_reader(self, texts: list[str | None]):
        manager = MagicMock()
        reader = manager.__enter__.return_value
        reader.is_encrypted = False
        reader.pages = [Mock() for _ in texts]
        for page, text in zip(reader.pages, texts):
            page.extract_text.return_value = text
        reader_patch = patch.object(pdf_reader, "PdfReader", return_value=manager)
        factory = reader_patch.start()
        self.addCleanup(reader_patch.stop)
        return factory, manager, reader

    def assert_closed(self, factory, manager) -> None:
        manager.__exit__.assert_called_once()
        self.assertTrue(factory.call_args.args[0].closed)

    def test_extracts_real_pdf_in_page_order(self) -> None:
        data = make_pdf(["Order PO-001", "Keyboard quantity 10", "Mouse quantity 20"])
        with patch.object(pdf_reader, "PdfReader", wraps=PdfReader) as factory:
            self.assertEqual(
                extract_pdf_text(data),
                "Order PO-001\nKeyboard quantity 10\nMouse quantity 20",
            )
        self.assertTrue(factory.call_args.args[0].closed)

    def test_rejects_empty_file_before_parsing(self) -> None:
        with patch.object(pdf_reader, "PdfReader") as factory:
            with self.assertRaisesRegex(PdfTextError, "empty"):
                extract_pdf_text(b"")
            factory.assert_not_called()

    def test_rejects_file_larger_than_five_mib_before_parsing(self) -> None:
        with patch.object(pdf_reader, "PdfReader") as factory:
            with self.assertRaisesRegex(PdfTextError, "5 MiB"):
                extract_pdf_text(b"x" * (5 * 1024 * 1024 + 1))
            factory.assert_not_called()

    def test_five_mib_boundary_is_allowed(self) -> None:
        factory, manager, _ = self.mock_reader(["Order text"])
        self.assertEqual(extract_pdf_text(b"x" * (5 * 1024 * 1024)), "Order text")
        self.assert_closed(factory, manager)

    def test_rejects_wrong_input_type(self) -> None:
        for value in (None, "PDF text", 123, bytearray(b"PDF")):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(PdfTextError):
                    extract_pdf_text(value)

    def test_rejects_invalid_pdf_without_exposing_contents(self) -> None:
        for data in (b"Private document contents", b"\xff\xfe\x80invalid"):
            with self.subTest(data_length=len(data)):
                stdout, stderr = StringIO(), StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaisesRegex(PdfTextError, "valid PDF") as raised:
                        extract_pdf_text(data)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(stderr.getvalue(), "")
                self.assertNotIn("Private document contents", str(raised.exception))
                self.assertTrue(raised.exception.__suppress_context__)

    def test_rejects_encrypted_pdf_even_with_empty_password(self) -> None:
        for password in ("test-password", ""):
            with self.subTest(empty_password=password == ""):
                with self.assertRaisesRegex(PdfTextError, "Encrypted PDFs"):
                    extract_pdf_text(make_pdf(["Order text"], password=password))

    def test_rejects_more_than_ten_pages(self) -> None:
        with self.assertRaisesRegex(PdfTextError, "at most 10 pages"):
            extract_pdf_text(make_pdf([None] * 11))

    def test_accepts_ten_readable_pages(self) -> None:
        pages = [f"Page {number}" for number in range(1, 11)]
        self.assertEqual(extract_pdf_text(make_pdf(pages)), "\n".join(pages))

    def test_rejects_pdf_with_zero_pages(self) -> None:
        with self.assertRaisesRegex(PdfTextError, "no readable text.*OCR"):
            extract_pdf_text(make_pdf([]))

    def test_rejects_pdf_without_text_and_explains_ocr(self) -> None:
        with self.assertRaisesRegex(PdfTextError, "no readable text.*OCR"):
            extract_pdf_text(make_pdf([None]))

    def test_rejects_whole_document_if_any_page_is_unreadable(self) -> None:
        for pages in ([None, "Order text"], ["Order text", None], ["Order text", None, "More text"]):
            with self.subTest(blank_page=pages.index(None) + 1):
                with self.assertRaisesRegex(PdfTextError, f"Page {pages.index(None) + 1}.*OCR"):
                    extract_pdf_text(make_pdf(pages))

    def test_whitespace_or_none_page_text_is_unreadable(self) -> None:
        factory, manager, reader = self.mock_reader(["Order text", " \n\t ", "Later page"])
        with self.assertRaisesRegex(PdfTextError, "Page 2.*OCR"):
            extract_pdf_text(b"mock PDF")
        reader.pages[2].extract_text.assert_not_called()
        self.assert_closed(factory, manager)
        reader.pages[1].extract_text.return_value = None
        with self.assertRaisesRegex(PdfTextError, "Page 2.*OCR"):
            extract_pdf_text(b"mock PDF")

    def test_preserves_extracted_whitespace(self) -> None:
        factory, manager, _ = self.mock_reader(["  Order text\n", " Item text "])
        self.assertEqual(extract_pdf_text(b"mock PDF"), "  Order text\n\n Item text ")
        self.assert_closed(factory, manager)

    def test_accepts_twenty_thousand_characters_including_separator(self) -> None:
        factory, manager, _ = self.mock_reader(["x" * 10_000, "y" * 9_999])
        text = extract_pdf_text(b"mock PDF")
        self.assertEqual(len(text), 20_000)
        self.assertEqual(text[10_000], "\n")
        self.assert_closed(factory, manager)

    def test_rejects_text_over_limit_including_separator(self) -> None:
        factory, manager, _ = self.mock_reader(["x" * 10_000, "y" * 10_000])
        with self.assertRaisesRegex(PdfTextError, "20,000 characters"):
            extract_pdf_text(b"mock PDF")
        self.assert_closed(factory, manager)

    def test_stops_after_first_page_exceeds_text_limit(self) -> None:
        factory, manager, reader = self.mock_reader(["x" * 20_001, "Later page"])
        with self.assertRaisesRegex(PdfTextError, "20,000 characters"):
            extract_pdf_text(b"mock PDF")
        reader.pages[1].extract_text.assert_not_called()
        self.assert_closed(factory, manager)

    def test_closes_stream_when_reader_initialization_fails(self) -> None:
        with patch.object(pdf_reader, "PdfReader", side_effect=PdfReadError("Private parser details")) as factory:
            with self.assertRaisesRegex(PdfTextError, "valid PDF"):
                extract_pdf_text(b"mock PDF")
        self.assertTrue(factory.call_args.args[0].closed)

    def test_page_extraction_errors_are_safe_and_resources_close(self) -> None:
        factory, manager, reader = self.mock_reader(["Order text"])
        reader.pages[0].extract_text.side_effect = RuntimeError("Private parser details")
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                extract_pdf_text(b"mock PDF")
            except PdfTextError as error:
                formatted = "".join(traceback.format_exception(error))
            else:
                self.fail("Expected a safe PDF text error")
        self.assertNotIn("Private parser details", formatted)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "")
        self.assert_closed(factory, manager)


if __name__ == "__main__":
    unittest.main()
