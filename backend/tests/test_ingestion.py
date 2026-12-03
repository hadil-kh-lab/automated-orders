from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import httpx
from datetime import datetime
from httpx import Client as RealHttpClient
from fastapi import HTTPException
from fastapi.testclient import TestClient
from supabase import AuthApiError, PostgrestAPIError
from supabase import ClientOptions, create_client as real_create_client
from supabase_auth import User

from extraction import ExtractedOrder, ExtractionError


TEST_SETTINGS = SimpleNamespace(
    supabase_url="https://supabase.example.com",
    supabase_publishable_key="test-publishable-key",
)
config = ModuleType("config")
config.settings = TEST_SETTINGS
# Import the app without reading real settings or .env credentials.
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


def extracted_order(**updates) -> ExtractedOrder:
    data = {
        "classification": "order",
        "order_number": None,
        "customer_name": "Example Company",
        "customer_address": "12 Example Street, Berlin",
        "order_date": "2026-12-02",
        "items": [{
            "product_code": "KB-001", "description": None,
            "quantity": 10.0, "unit": "pieces",
        }],
    }
    return ExtractedOrder.model_validate({**data, **updates})


class IngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source_text = "  Fictional purchase order\nOriginal text preserved.\n"
        self.headers = {"Authorization": "Bearer test-user-token"}
        self.http_clients = []

        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

        for module in (auth, ingestion, orders):
            settings_patch = patch.object(module, "settings", TEST_SETTINGS)
            settings_patch.start()
            self.addCleanup(settings_patch.stop)

        http_patch = patch.object(httpx, "Client", side_effect=self.make_http_client)
        http_patch.start()
        self.addCleanup(http_patch.stop)

        self.auth_client = Mock()
        self.auth_client.auth.get_user.return_value = SimpleNamespace(user=User(
            id=USER_ID, email="employee@example.com", aud="authenticated",
            created_at="2026-12-02T00:00:00Z", app_metadata={}, user_metadata={},
        ))
        auth_patch = patch.object(auth, "create_client", return_value=self.auth_client)
        self.auth_factory = auth_patch.start()
        self.addCleanup(auth_patch.stop)

        extract_patch = patch.object(ingestion, "extract_order", return_value=extracted_order())
        self.extract = extract_patch.start()
        self.addCleanup(extract_patch.stop)
        # A stray call to the actual extractor must fail instead of using the network.
        ai_guard = patch("extraction.OpenAI", side_effect=AssertionError("Real AI calls disabled"))
        ai_guard.start()
        self.addCleanup(ai_guard.stop)

        self.storage = Mock()
        self.storage.rpc.return_value.execute.return_value = SimpleNamespace(data=ORDER_ID)
        storage_patch = patch.object(ingestion, "create_client", return_value=self.storage)
        self.storage_factory = storage_patch.start()
        self.addCleanup(storage_patch.stop)
        get_patch = patch.object(orders, "create_client", return_value=self.storage)
        get_patch.start()
        self.addCleanup(get_patch.stop)

    def make_http_client(self, *args, **kwargs):
        resource = MagicMock()
        resource.__enter__.return_value = resource
        self.http_clients.append(resource)
        return resource

    def tearDown(self) -> None:
        for resource in self.http_clients:
            resource.__exit__.assert_called_once()

    def submit(self):
        return self.client.post(
            "/orders", json={"source_text": self.source_text}, headers=self.headers
        )

    def parameters(self) -> dict:
        name, parameters = self.storage.rpc.call_args.args
        self.assertEqual(name, "create_order_with_items")
        return parameters

    def test_missing_or_malformed_authentication_is_rejected(self) -> None:
        for authorization in (None, "Basic invalid", "Bearer", "Bearer    "):
            with self.subTest(authorization=authorization):
                response = self.client.post(
                    "/orders", json={"source_text": self.source_text},
                    headers={"Authorization": authorization} if authorization else {},
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.extract.assert_not_called()
        self.storage_factory.assert_not_called()
        self.auth_factory.assert_not_called()

    def test_rejected_token_is_401_without_extraction_or_storage(self) -> None:
        self.auth_client.auth.get_user.side_effect = AuthApiError(
            "Private authentication details", 401, "bad_jwt"
        )
        response = self.submit()
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.extract.assert_not_called()
        self.storage_factory.assert_not_called()

    def test_complete_order_is_created_with_atomic_rpc(self) -> None:
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {
            "id": ORDER_ID, "status": "completed", "review_reasons": [],
        })
        self.extract.assert_called_once_with(self.source_text)
        self.auth_client.auth.get_user.assert_called_once_with(jwt="test-user-token")
        self.storage.table.assert_called_once_with("order_extraction_attempts")
        self.storage.table.return_value.insert.assert_called_once_with(
            {"succeeded": True}, returning="minimal"
        )
        self.storage.rpc.assert_called_once()
        self.storage.rpc.return_value.execute.assert_called_once()
        self.assertEqual(self.parameters(), {
            "p_order": {
                "order_number": None, "customer_name": "Example Company",
                "customer_address": "12 Example Street, Berlin", "order_date": "2026-12-02",
                "source_text": self.source_text, "source_type": "email", "status": "completed",
            },
            "p_items": [{
                "product_code": "KB-001", "description": None,
                "quantity": 10.0, "unit": "pieces",
            }],
        })
        args, kwargs = self.storage_factory.call_args
        self.assertEqual(args, (TEST_SETTINGS.supabase_url, TEST_SETTINGS.supabase_publishable_key))
        options = kwargs["options"]
        self.assertEqual(options.headers["Authorization"], "Bearer test-user-token")
        self.assertFalse(options.persist_session)
        self.assertFalse(options.auto_refresh_token)
        self.assertFalse(options.postgrest_client_retry)
        self.assertIs(options.httpx_client, self.http_clients[-1])

    def test_each_missing_order_field_requires_review(self) -> None:
        for field in ("customer_name", "customer_address", "order_date"):
            values = (None,) if field == "order_date" else (None, " \n ")
            for value in values:
                with self.subTest(field=field, value=value):
                    self.extract.return_value = extracted_order(**{field: value})
                    response = self.submit()
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual(response.json()["status"], "needs_review")
                    self.assertEqual(response.json()["review_reasons"], [f"Missing {field}."])
                    self.assertIsNone(self.parameters()["p_order"][field])

    def test_each_missing_item_field_requires_review(self) -> None:
        for field in ("product_code", "quantity", "unit"):
            values = (None,) if field == "quantity" else (None, " \t ")
            for value in values:
                with self.subTest(field=field, value=value):
                    item = extracted_order().items[0].model_dump()
                    item[field] = value
                    self.extract.return_value = extracted_order(items=[item])
                    response = self.submit()
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual(response.json()["status"], "needs_review")
                    self.assertEqual(response.json()["review_reasons"], [f"Missing items[0].{field}."])
                    self.assertIsNone(self.parameters()["p_items"][0][field])

    def test_no_items_is_saved_for_review(self) -> None:
        self.extract.return_value = extracted_order(items=[])
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "needs_review")
        self.assertEqual(response.json()["review_reasons"], ["Missing items."])
        self.assertEqual(self.parameters()["p_items"], [])

    def test_incomplete_second_item_is_reported(self) -> None:
        first = extracted_order().items[0].model_dump()
        second = {**first, "product_code": "MS-002", "quantity": None}
        self.extract.return_value = extracted_order(items=[first, second])
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "needs_review")
        self.assertEqual(response.json()["review_reasons"], ["Missing items[1].quantity."])
        self.assertEqual(self.parameters()["p_items"], [first, second])

    def test_uncertain_classification_always_requires_review(self) -> None:
        self.extract.return_value = extracted_order(classification="uncertain")
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "needs_review")
        self.assertEqual(response.json()["review_reasons"], ["Order classification is uncertain."])
        self.assertEqual(self.parameters()["p_order"]["status"], "needs_review")

    def test_optional_blank_number_and_description_do_not_block_completion(self) -> None:
        item = extracted_order().items[0].model_dump()
        item["description"] = "  "
        self.extract.return_value = extracted_order(order_number="  ", items=[item])
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "completed")
        self.assertIsNone(self.parameters()["p_order"]["order_number"])
        self.assertIsNone(self.parameters()["p_items"][0]["description"])

    def test_non_order_is_not_saved(self) -> None:
        self.extract.return_value = extracted_order(classification="not_order")
        response = self.submit()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "The submitted text is not a purchase order."})
        self.storage.table.return_value.insert.assert_called_once_with(
            {"succeeded": True}, returning="minimal"
        )
        self.storage.rpc.assert_not_called()

    def test_invalid_request_never_extracts_or_saves(self) -> None:
        for payload in (
            {}, {"source_text": ""}, {"source_text": " \n\t "},
            {"source_text": "x" * 20_001}, {"source_text": None}, {"source_text": 123},
            {"source_text": "Test order", "status": "completed"},
            {"source_text": "Test order", "created_by": USER_ID}, ["Test order"],
        ):
            with self.subTest(payload_type=type(payload).__name__):
                response = self.client.post("/orders", json=payload, headers=self.headers)
                self.assertEqual(response.status_code, 422)
        self.extract.assert_not_called()
        self.storage_factory.assert_not_called()

    def test_reusable_ingestion_validates_input_before_extraction(self) -> None:
        for source_text in ("", " \n ", "x" * 20_001, None):
            with self.subTest(input_type=type(source_text).__name__):
                with self.assertRaises(HTTPException) as raised:
                    ingestion.ingest_order(source_text, "test-user-token")
                self.assertEqual(raised.exception.status_code, 422)
        self.extract.assert_not_called()
        self.storage_factory.assert_not_called()

    def test_input_at_limit_is_accepted(self) -> None:
        self.source_text = "x" * 20_000
        self.assertEqual(self.submit().status_code, 201)
        self.extract.assert_called_once_with(self.source_text)

    def test_extraction_failure_is_generic_and_not_saved(self) -> None:
        self.extract.side_effect = ExtractionError("Private extraction details test-user-token")
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            response = self.submit()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Order extraction is temporarily unavailable"})
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "")
        self.storage.table.return_value.insert.assert_called_once_with(
            {"succeeded": False}, returning="minimal"
        )
        self.storage.rpc.assert_not_called()

    def test_missing_attempt_telemetry_does_not_block_saving_order(self) -> None:
        self.storage.table.return_value.insert.return_value.execute.side_effect = httpx.ReadTimeout(
            "Private network details"
        )
        with self.assertLogs("ingestion") as captured:
            response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.storage.rpc.assert_called_once()
        self.assertEqual(len(captured.output), 1)
        self.assertNotIn("Private network details", captured.output[0])

    def test_storage_and_network_failures_are_generic(self) -> None:
        errors = [
            PostgrestAPIError({"code": "PGRST000", "message": "Private database details test-user-token"}),
            httpx.ConnectError("Private connection details"),
            httpx.ReadTimeout("Private timeout details"),
        ]
        for error in errors:
            with self.subTest(error_type=type(error).__name__):
                self.storage.rpc.return_value.execute.side_effect = error
                response = self.submit()
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {"detail": "Order storage is temporarily unavailable"})
        self.assertEqual(self.storage.rpc.return_value.execute.call_count, len(errors))

    def test_storage_rejected_token_remains_401(self) -> None:
        self.storage.rpc.return_value.execute.side_effect = PostgrestAPIError({
            "code": "PGRST303", "message": "Private rejected token details",
        })
        response = self.submit()
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_storage_result_must_be_a_uuid(self) -> None:
        for value in (None, "invalid-id", [], {}, 123):
            with self.subTest(value_type=type(value).__name__):
                self.storage.rpc.return_value.execute.return_value = SimpleNamespace(data=value)
                response = self.submit()
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {"detail": "Order storage is temporarily unavailable"})

    def test_requests_use_separate_client_options_and_http_resources(self) -> None:
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.storage_factory.call_count, 2)
        first, second = [call.kwargs["options"] for call in self.storage_factory.call_args_list]
        self.assertIsNot(first, second)
        self.assertIsNot(first.httpx_client, second.httpx_client)
        self.assertIsNot(first.storage, second.storage)

    def test_existing_routes_are_preserved(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        response = self.client.get("/me", headers=self.headers)
        self.assertEqual(response.json(), {"id": USER_ID, "email": "employee@example.com"})

        summary = {
            "id": ORDER_ID, "created_by": USER_ID, "order_number": None,
            "customer_name": "Example Company", "order_date": "2026-12-02",
            "status": "completed", "created_at": "2026-12-02T10:00:00Z",
        }
        query = self.storage.table.return_value.select.return_value
        query.order.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[summary])
        response = self.client.get("/orders", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [summary])


    def test_kpis_are_shared_aggregates_and_require_authentication(self) -> None:
        kpis = {
            "total_orders": 4,
            "orders_today": 2,
            "needs_review": 2,
            "awaiting_review_over_24_hours": 1,
            "submitting_employees_30d": 2,
            "email_orders": 1,
            "pdf_orders": 2,
            "unknown_source_orders": 1,
            "oldest_awaiting_review": {"order_number": "PO-002", "wait_seconds": 172_800},
            "possible_duplicate_groups": 1,
            "extraction_attempts": 5,
            "successful_extractions": 4,
        }
        self.assertEqual(self.client.get("/orders/kpis").status_code, 401)
        self.storage.rpc.assert_not_called()

        self.storage.rpc.return_value.execute.return_value = SimpleNamespace(data=kpis)
        response = self.client.get("/orders/kpis", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), kpis)
        self.storage.rpc.assert_called_once_with("get_order_dashboard_kpis")

    def test_dashboard_report_uses_inclusive_calendar_dates_and_requires_authentication(self) -> None:
        path = "/orders/dashboard?start_date=2020-03-28&end_date=2020-03-30"
        self.assertEqual(self.client.get(path).status_code, 401)
        self.storage.rpc.assert_not_called()
        report = {
            "kpis": {
                "total_orders": 4, "completed_orders": 2, "needs_review": 2,
                "awaiting_review_over_24_hours": 1, "submitting_employees": 2,
                "email_orders": 1, "pdf_orders": 2, "unknown_source_orders": 0,
                "oldest_awaiting_review": {"order_number": "PO-002", "wait_seconds": 172800},
                "possible_duplicate_groups": 1, "extraction_attempts": 5, "successful_extractions": 4,
            },
            "order_trend": [
                {"date": "2020-03-28", "count": 0},
                {"date": "2020-03-29", "count": 3},
                {"date": "2020-03-30", "count": 1},
            ],
        }
        self.storage.rpc.return_value.execute.return_value = SimpleNamespace(data=report)
        response = self.client.get(path, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), report)
        self.storage.rpc.assert_called_once_with("get_order_dashboard_report", {
            "p_start_date": "2020-03-28", "p_end_date": "2020-03-30",
        })

    def test_dashboard_report_without_migration_filters_and_paginates_existing_tables(self) -> None:
        rows = [
            {"id": ORDER_ID, "created_by": USER_ID, "customer_name": " Example Company ",
             "order_number": " PO-1 ", "status": "needs_review", "source_type": "email",
             "created_at": "2020-03-27T23:00:00Z"},
            {"id": "33333333-3333-4333-8333-333333333333", "created_by": USER_ID,
             "customer_name": "example company", "order_number": "po-1", "status": "completed",
             "source_type": "demo", "created_at": "2020-03-28T23:00:00Z"},
            {"id": "44444444-4444-4444-8444-444444444444", "created_by": ORDER_ID,
             "customer_name": "Second customer", "order_number": "PO-2", "status": "completed",
             "source_type": "pdf", "created_at": "2020-03-29T01:30:00Z"},
            {"id": "55555555-5555-4555-8555-555555555555",
             "created_by": "33333333-3333-4333-8333-333333333333", "customer_name": None,
             "order_number": None, "status": "failed", "source_type": None,
             "created_at": "2020-03-30T21:59:59Z"},
        ]
        outside = [
            {**rows[0], "created_at": "2020-03-27T22:59:59Z"},
            {**rows[0], "created_at": "2020-03-30T22:00:00Z"},
        ]
        attempts = [
            {"created_at": "2020-03-27T23:00:00Z", "succeeded": True},
            {"created_at": "2020-03-29T01:30:00Z", "succeeded": False},
            {"created_at": "2020-03-30T21:59:59Z", "succeeded": True},
        ]
        requests = []

        def respond(request):
            requests.append(request)
            self.assertEqual(request.headers["Authorization"], "Bearer test-user-token")
            if request.url.path.endswith("/rpc/get_order_dashboard_report"):
                return httpx.Response(404, json={"code": "PGRST202", "message": "Function missing"})
            self.assertEqual(request.url.params.get_list("created_at")[:2], [
                "gte.2020-03-27T23:00:00+00:00", "lt.2020-03-30T22:00:00+00:00",
            ])
            self.assertEqual(request.url.params["order"], "created_at.asc,id.asc")
            source = rows + outside if request.url.path.endswith("/orders") else attempts
            start = datetime.fromisoformat("2020-03-27T23:00:00+00:00")
            end = datetime.fromisoformat("2020-03-30T22:00:00+00:00")
            matching = [row for row in source if start <= datetime.fromisoformat(row["created_at"]) < end]
            offset = int(request.url.params["offset"])
            # Simulate a database row cap smaller than the requested page size.
            return httpx.Response(200, json=matching[offset:offset + 2])

        with RealHttpClient(transport=httpx.MockTransport(respond)) as http_client:
            client = real_create_client(TEST_SETTINGS.supabase_url, TEST_SETTINGS.supabase_publishable_key,
                options=ClientOptions(httpx_client=http_client, headers=self.headers,
                                      persist_session=False, auto_refresh_token=False))
            orders.create_client.return_value = client
            response = self.client.get(
                "/orders/dashboard?start_date=2020-03-28&end_date=2020-03-30", headers=self.headers,
            )
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["order_trend"], [
            {"date": "2020-03-28", "count": 1}, {"date": "2020-03-29", "count": 2},
            {"date": "2020-03-30", "count": 1},
        ])
        for field, expected in {
            "total_orders": 4, "completed_orders": 2, "needs_review": 1,
            "awaiting_review_over_24_hours": 1, "submitting_employees": 3,
            "email_orders": 1, "pdf_orders": 1, "unknown_source_orders": 1,
            "possible_duplicate_groups": 1, "extraction_attempts": 3, "successful_extractions": 2,
        }.items():
            self.assertEqual(report["kpis"][field], expected, field)
        self.assertEqual(report["kpis"]["oldest_awaiting_review"]["order_number"], " PO-1 ")
        self.assertEqual(len(requests), 7)  # RPC + three pages per table, including empty final pages.

    def test_dashboard_report_without_migration_returns_zero_metrics_for_empty_period(self) -> None:
        self.storage.rpc.return_value.execute.side_effect = PostgrestAPIError({
            "code": "PGRST202", "message": "Function missing",
        })
        query = self.storage.table.return_value.select.return_value
        query.gte.return_value.lt.return_value.lte.return_value.order.return_value.order.return_value.range.return_value.execute.return_value = SimpleNamespace(data=[])
        response = self.client.get(
            "/orders/dashboard?start_date=2020-01-01&end_date=2020-01-01", headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["order_trend"], [{"date": "2020-01-01", "count": 0}])
        self.assertEqual(response.json()["kpis"]["total_orders"], 0)
        self.assertEqual(response.json()["kpis"]["extraction_attempts"], 0)
        self.assertIsNone(response.json()["kpis"]["oldest_awaiting_review"])

    def test_dashboard_report_rejects_invalid_ranges_before_querying_storage(self) -> None:
        for query in (
            "start_date=2020-02-30&end_date=2020-03-01",
            "start_date=2020-03-02&end_date=2020-03-01",
            "start_date=2020-03-01&end_date=9999-12-31",
            "start_date=2000-01-01&end_date=2020-03-01",
            "start_date=2020-03-01",
        ):
            with self.subTest(query=query):
                response = self.client.get(f"/orders/dashboard?{query}", headers=self.headers)
                self.assertEqual(response.status_code, 422)
        self.storage.rpc.assert_not_called()

    def test_dashboard_report_storage_failures_do_not_expose_details(self) -> None:
        self.storage.rpc.return_value.execute.side_effect = httpx.ReadTimeout("Private database details")
        response = self.client.get(
            "/orders/dashboard?start_date=2020-01-01&end_date=2020-01-01", headers=self.headers,
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Dashboard metrics are temporarily unavailable"})

    def order_details(self) -> dict:
        return {
            "id": ORDER_ID, "created_by": USER_ID, "order_number": "PO-123",
            "customer_name": "Example Company", "customer_address": "12 Example Street, Berlin",
            "order_date": "2026-12-02", "status": "needs_review",
            "created_at": "2026-12-02T10:00:00Z", "source_type": "email",
            "source_text": "Original purchase order", "items": [
                {"id": "33333333-3333-4333-8333-333333333333", "line_number": 2,
                 "product_code": None, "description": "Mouse", "quantity": None, "unit": None},
                {"id": "44444444-4444-4444-8444-444444444444", "line_number": 1,
                 "product_code": "KB-001", "description": "Keyboard", "quantity": 2.5, "unit": "pieces"},
            ],
        }

    def test_order_details_require_authentication(self) -> None:
        response = self.client.get(f"/orders/{ORDER_ID}")
        self.assertEqual(response.status_code, 401)
        self.storage.table.assert_not_called()

    def test_order_details_return_selected_order_and_sorted_items(self) -> None:
        details = self.order_details()
        query = self.storage.table.return_value.select.return_value
        query.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[details])
        response = self.client.get(f"/orders/{ORDER_ID}", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {**details, "items": list(reversed(details["items"]))})
        self.storage.table.assert_called_once_with("orders")
        query.eq.assert_called_once_with("id", ORDER_ID)
        query.eq.return_value.limit.assert_called_once_with(1)
        options = orders.create_client.call_args.kwargs["options"]
        self.assertEqual(options.headers["Authorization"], "Bearer test-user-token")

    def test_order_details_allow_missing_fields_and_no_items(self) -> None:
        details = {**self.order_details(), "customer_address": None, "source_type": None,
                   "source_text": None, "items": []}
        query = self.storage.table.return_value.select.return_value
        query.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[details])
        response = self.client.get(f"/orders/{ORDER_ID}", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), details)

    def test_order_details_missing_order_returns_404(self) -> None:
        query = self.storage.table.return_value.select.return_value
        query.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])
        response = self.client.get(f"/orders/{ORDER_ID}", headers=self.headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Order not found"})

    def test_order_details_invalid_id_does_not_query_storage(self) -> None:
        response = self.client.get("/orders/not-a-uuid", headers=self.headers)
        self.assertEqual(response.status_code, 422)
        self.storage.table.assert_not_called()

    def test_order_details_storage_failure_is_safe(self) -> None:
        query = self.storage.table.return_value.select.return_value
        query.eq.return_value.limit.return_value.execute.side_effect = httpx.ReadTimeout("Private details")
        response = self.client.get(f"/orders/{ORDER_ID}", headers=self.headers)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Order details are temporarily unavailable"})

    def test_order_details_invalid_payload_is_unavailable(self) -> None:
        query = self.storage.table.return_value.select.return_value
        query.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[{"id": ORDER_ID}])
        response = self.client.get(f"/orders/{ORDER_ID}", headers=self.headers)
        self.assertEqual(response.status_code, 503)

    def test_demo_requires_authentication_and_saves_without_extraction(self) -> None:
        self.assertEqual(self.client.post("/orders/demo").status_code, 401)
        self.storage.rpc.assert_not_called()

        response = self.client.post("/orders/demo", headers=self.headers)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {
            "id": ORDER_ID, "status": "completed", "review_reasons": [],
        })
        self.auth_client.auth.get_user.assert_called_once_with(jwt="test-user-token")
        self.extract.assert_not_called()
        self.storage.table.assert_not_called()
        self.storage.rpc.assert_called_once()
        data = self.parameters()
        self.assertTrue(data["p_order"]["order_number"].startswith("DEMO-"))
        self.assertEqual(data["p_order"]["source_type"], "demo")
        self.assertEqual(data["p_order"]["status"], "completed")
        self.assertEqual(len(data["p_items"]), 1)
        self.assertEqual(data["p_items"][0]["quantity"], 2)

    def test_demo_storage_failure_returns_service_unavailable(self) -> None:
        self.storage.rpc.return_value.execute.side_effect = httpx.ReadTimeout("Private timeout details")
        response = self.client.post("/orders/demo", headers=self.headers)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Demo order storage is temporarily unavailable"})
        self.extract.assert_not_called()

    def test_demo_saves_manual_edits_and_items_without_extraction(self) -> None:
        draft = {
            "order_number": "  DEMO-EDITED  ",
            "customer_name": "My Office",
            "customer_address": "25 New Street, Berlin",
            "order_date": "2026-12-03",
            "items": [
                {"product_code": "KB-02", "description": "Wireless keyboard", "quantity": 3, "unit": "pieces"},
                {"product_code": "CB-01", "description": "Cable", "quantity": 1.5, "unit": "metres"},
            ],
        }
        response = self.client.post("/orders/demo", headers=self.headers, json=draft)
        self.assertEqual(response.status_code, 201)
        data = self.parameters()
        for field in ("order_number", "customer_name", "customer_address", "order_date"):
            self.assertEqual(data["p_order"][field], draft[field].strip())
        self.assertEqual(data["p_items"], draft["items"])
        self.assertIn("KB-02 | Wireless keyboard | 3 pieces", data["p_order"]["source_text"])
        self.assertIn("CB-01 | Cable | 1.5 metres", data["p_order"]["source_text"])
        self.assertEqual(data["p_order"]["source_type"], "demo")
        self.assertEqual(data["p_order"]["status"], "completed")
        self.extract.assert_not_called()

    def test_invalid_demo_edits_are_not_saved(self) -> None:
        draft = {
            "order_number": "DEMO-TEST", "customer_name": "Demo Office",
            "customer_address": "10 Example Street", "order_date": "2026-12-03",
            "items": [{"product_code": "KB-01", "description": "Keyboard", "quantity": 2, "unit": "pieces"}],
        }
        invalid_edits = [
            {"customer_name": "  "}, {"customer_address": "  "},
            {"order_date": "2026-02-30"}, {"items": []},
            {"items": draft["items"] * 51},
            *({"items": [{**draft["items"][0], "quantity": quantity}]} for quantity in (0, -2, "NaN", "Infinity")),
            {"items": [{**draft["items"][0], "product_code": "  "}]},
        ]
        for edit in invalid_edits:
            with self.subTest(edit=edit):
                response = self.client.post("/orders/demo", headers=self.headers, json={**draft, **edit})
                self.assertEqual(response.status_code, 422)
        self.storage.rpc.assert_not_called()
        self.extract.assert_not_called()


if __name__ == "__main__":
    unittest.main()
