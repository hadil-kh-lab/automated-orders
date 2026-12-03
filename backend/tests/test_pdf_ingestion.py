import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import httpx
from fastapi import HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile as StarletteUploadFile
from supabase import AuthApiError
from supabase_auth import User

from pdf_reader import PdfTextError, extract_pdf_text
from test_pdf_reader import make_pdf


TEST_SETTINGS = SimpleNamespace(
    supabase_url="https://supabase.example.com",
    supabase_publishable_key="test-publishable-key",
)
config = ModuleType("config")
config.settings = TEST_SETTINGS
# Substitute only configuration while importing; never read the real .env.
original_config = sys.modules.get("config")
sys.modules["config"] = config
try:
    import auth
    import ingestion
    import orders
    from main import app
finally:
    if original_config is None:
        del sys.modules["config"]
    else:
        sys.modules["config"] = original_config


USER_ID = "11111111-1111-4111-8111-111111111111"
ORDER_ID = "22222222-2222-4222-8222-222222222222"
MAX_SIZE = 5 * 1024 * 1024


class TrackingStream(BytesIO):
    def __init__(self, value: bytes) -> None:
        super().__init__(value)
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


class PdfIngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.token = "test-user-token"
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.user = User(
            id=USER_ID, email="employee@example.com", aud="authenticated",
            created_at="2026-12-02T00:00:00Z", app_metadata={}, user_metadata={},
        )
        self.credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=self.token)
        self.result = ingestion.IngestionResult(id=ORDER_ID, status="completed", review_reasons=[])
        self.closed_uploads = []

        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

        for module in (auth, ingestion, orders):
            settings_patch = patch.object(module, "settings", TEST_SETTINGS)
            settings_patch.start()
            self.addCleanup(settings_patch.stop)

        # Authentication still runs, but its external SDK call and HTTP resource are mocks.
        http_patch = patch.object(httpx, "Client", return_value=MagicMock())
        http_patch.start()
        self.addCleanup(http_patch.stop)
        self.auth_client = Mock()
        self.auth_client.auth.get_user.return_value = SimpleNamespace(user=self.user)
        auth_patch = patch.object(auth, "create_client", return_value=self.auth_client)
        self.auth_factory = auth_patch.start()
        self.addCleanup(auth_patch.stop)

        pdf_patch = patch.object(orders, "extract_pdf_text", return_value="Extracted order text")
        self.extract = pdf_patch.start()
        self.addCleanup(pdf_patch.stop)
        ingest_patch = patch.object(orders, "ingest_order", return_value=self.result)
        self.ingest = ingest_patch.start()
        self.addCleanup(ingest_patch.stop)

        # Guard against accidentally reaching real AI or database calls in these endpoint tests.
        for name in ("extract_order", "create_client"):
            guard = patch.object(ingestion, name, side_effect=AssertionError("External calls disabled"))
            guard.start()
            self.addCleanup(guard.stop)

        original_close = StarletteUploadFile.close
        closed_uploads = self.closed_uploads

        async def record_close(upload):
            closed_before_framework_cleanup = upload.file.closed
            await original_close(upload)
            closed_uploads.append((upload, closed_before_framework_cleanup))

        close_patch = patch.object(StarletteUploadFile, "close", record_close)
        close_patch.start()
        self.addCleanup(close_patch.stop)

    def tearDown(self) -> None:
        for upload, _ in self.closed_uploads:
            self.assertTrue(upload.file.closed)

    def upload(self, data: bytes = b"mock PDF"):
        return self.client.post(
            "/orders/pdf", files={"file": ("order.pdf", data, "application/pdf")}, headers=self.headers
        )

    def call_route(self, stream: BytesIO):
        return orders.create_order_from_pdf(
            file=UploadFile(file=stream, filename="order.pdf"),
            _user=self.user,
            credentials=self.credentials,
        )

    def test_success_forwards_text_and_verified_token(self) -> None:
        response = self.upload()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"id": ORDER_ID, "status": "completed", "review_reasons": []})
        self.auth_client.auth.get_user.assert_called_once_with(jwt=self.token)
        self.extract.assert_called_once_with(b"mock PDF")
        self.ingest.assert_called_once_with("Extracted order text", self.token, source_type="pdf")
        self.assertEqual(len(self.closed_uploads), 1)
        self.assertTrue(self.closed_uploads[0][1])
        self.assertNotIn(self.token, response.text)
        self.assertNotIn("Extracted order text", response.text)

    def test_pdf_parsing_and_ingestion_run_without_an_event_loop(self) -> None:
        def verify_worker(*args):
            with self.assertRaises(RuntimeError):
                asyncio.get_running_loop()
            return "Order text"

        def ingest_in_worker(*args, **kwargs):
            verify_worker()
            return self.result

        self.extract.side_effect = verify_worker
        self.ingest.side_effect = ingest_in_worker
        self.assertEqual(self.upload().status_code, 201)

    def test_missing_or_malformed_auth_prevents_processing(self) -> None:
        for authorization in (None, "Basic invalid", "Bearer", "Bearer    "):
            with self.subTest(authorization=authorization):
                response = self.client.post(
                    "/orders/pdf", files={"file": ("order.pdf", b"mock PDF", "application/pdf")},
                    headers={"Authorization": authorization} if authorization else {},
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.auth_factory.assert_not_called()
        self.extract.assert_not_called()
        self.ingest.assert_not_called()
        self.assertEqual(len(self.closed_uploads), 4)

    def test_invalid_token_prevents_processing(self) -> None:
        self.auth_client.auth.get_user.side_effect = AuthApiError("Private auth details", 401, "bad_jwt")
        response = self.upload()
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.extract.assert_not_called()
        self.ingest.assert_not_called()
        self.assertEqual(len(self.closed_uploads), 1)

    def test_missing_file_is_422(self) -> None:
        response = self.client.post("/orders/pdf", headers=self.headers)
        self.assertEqual(response.status_code, 422)
        self.extract.assert_not_called()
        self.ingest.assert_not_called()

    def test_wrong_multipart_field_is_422_and_closed(self) -> None:
        response = self.client.post(
            "/orders/pdf", files={"document": ("order.pdf", b"mock PDF", "application/pdf")},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)
        self.extract.assert_not_called()
        self.ingest.assert_not_called()
        self.assertEqual(len(self.closed_uploads), 1)

    def test_oversized_upload_is_413_without_processing(self) -> None:
        response = self.upload(b"x" * (MAX_SIZE + 1))
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json(), {"detail": "The PDF file must not exceed 5 MiB."})
        self.extract.assert_not_called()
        self.ingest.assert_not_called()
        self.assertTrue(self.closed_uploads[0][1])

    def test_route_reads_at_most_limit_plus_one_and_closes(self) -> None:
        stream = TrackingStream(b"x" * (MAX_SIZE + 100))
        with self.assertRaises(HTTPException) as raised:
            self.call_route(stream)
        self.assertEqual(raised.exception.status_code, 413)
        self.assertEqual(stream.read_sizes, [MAX_SIZE + 1])
        self.assertTrue(stream.closed)
        self.extract.assert_not_called()

    def test_exact_size_limit_is_allowed_and_file_is_closed(self) -> None:
        stream = TrackingStream(b"x" * MAX_SIZE)
        self.assertEqual(self.call_route(stream), self.result)
        self.assertEqual(stream.read_sizes, [MAX_SIZE + 1])
        self.assertEqual(len(self.extract.call_args.args[0]), MAX_SIZE)
        self.assertTrue(stream.closed)

    def test_real_invalid_encrypted_and_unreadable_pdfs_are_422(self) -> None:
        fixtures = [
            (b"Not a PDF", "valid PDF"),
            (make_pdf(["Order text"], password="test-password"), "Encrypted PDFs"),
            (make_pdf([None]), "OCR"),
            (make_pdf(["Order text", None]), "Page 2"),
            (b"", "empty"),
        ]
        with patch.object(orders, "extract_pdf_text", wraps=extract_pdf_text):
            for data, message in fixtures:
                with self.subTest(expected_message=message):
                    response = self.upload(data)
                    self.assertEqual(response.status_code, 422)
                    self.assertIn(message, response.json()["detail"])
        self.ingest.assert_not_called()
        self.assertTrue(all(was_closed for _, was_closed in self.closed_uploads))

    def test_pdf_validation_error_prevents_ingestion_and_closes_file(self) -> None:
        self.extract.side_effect = PdfTextError("Scanned pages need OCR before processing.")
        stream = TrackingStream(b"mock PDF")
        with self.assertRaises(HTTPException) as raised:
            self.call_route(stream)
        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(raised.exception.detail, "Scanned pages need OCR before processing.")
        self.assertTrue(stream.closed)
        self.ingest.assert_not_called()

    def test_ingestion_http_errors_and_headers_are_preserved(self) -> None:
        for status, message, headers in (
            (401, "Invalid or missing authentication credentials", {"WWW-Authenticate": "Bearer"}),
            (422, "The submitted text is not a purchase order.", None),
            (503, "Order extraction is temporarily unavailable", None),
            (503, "Order storage is temporarily unavailable", None),
        ):
            with self.subTest(status=status, message=message):
                self.ingest.side_effect = HTTPException(status_code=status, detail=message, headers=headers)
                response = self.upload()
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json(), {"detail": message})
                if headers:
                    self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.assertTrue(all(was_closed for _, was_closed in self.closed_uploads))

    def test_file_closes_in_finally_when_ingestion_fails(self) -> None:
        error = HTTPException(status_code=503, detail="Order storage is temporarily unavailable")
        self.ingest.side_effect = error
        stream = TrackingStream(b"mock PDF")
        with self.assertRaises(HTTPException) as raised:
            self.call_route(stream)
        self.assertIs(raised.exception, error)
        self.assertTrue(stream.closed)

    def test_read_failure_is_safe_and_file_is_closed(self) -> None:
        stream = TrackingStream(b"mock PDF")
        stdout, stderr = StringIO(), StringIO()
        with patch.object(stream, "read", side_effect=OSError("Private file details")):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                with self.assertRaises(HTTPException) as raised:
                    self.call_route(stream)
        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(raised.exception.detail, "The uploaded PDF could not be read.")
        self.assertTrue(stream.closed)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "")
        self.extract.assert_not_called()
        self.ingest.assert_not_called()

    def test_existing_json_post_orders_is_unchanged(self) -> None:
        response = self.client.post("/orders", json={"source_text": "Email text"}, headers=self.headers)
        self.assertEqual(response.status_code, 201)
        self.ingest.assert_called_once_with("Email text", self.token)
        self.extract.assert_not_called()


if __name__ == "__main__":
    unittest.main()
