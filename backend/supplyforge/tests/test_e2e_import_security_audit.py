"""Evidence-oriented E2E audit for CSV ingestion and data isolation.

The suite uses Django's in-memory test database and a temporary upload root.
It never contacts AWS, S3, Odoo, email, or a merchant database.

Each case verifies a repaired boundary directly: CSV parsing must preserve
valid RFC4180 records, and every data-bearing API must use a verified workspace
context rather than a default or client-supplied tenant.
"""

from __future__ import annotations

import csv
import io
import os
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from supplyforge.models import (
    CapitalExposureAnalysisRecord,
    IngestionSession,
    Order,
    Product,
    RiskExplanationRecord,
    SlowMovingRiskAssessment,
    User,
    Workspace,
    WorkspaceMember,
)
from supplyforge.views.auth import generate_access_token


VALID_CSV = (
    "order_id,item_sku,product_name,quantity,price,cost,order_date\n"
    "ORD-001,SKU-001,Sua bot,2,120000,80000,2026-10-01\n"
    "ORD-002,SKU-002,Ta dan,1,90000,60000,2026-10-02\n"
).encode("utf-8")


class IsolatedAuditCase(TestCase):
    """Shared isolated tenant and storage setup for API-level audit cases."""

    def setUp(self):
        self.upload_root = tempfile.TemporaryDirectory(prefix="supplyforge-e2e-audit-")
        self.settings_override = override_settings(
            STORAGE_BACKEND="local",
            INGESTION_UPLOAD_DIR=self.upload_root.name,
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.upload_root.cleanup)

        self.client = APIClient()
        self.user_a = User.objects.create(
            email="audit-owner-a@example.test",
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
            role=User.ROLE_OWNER,
        )
        self.workspace_a = Workspace.objects.create(
            name="Audit Workspace A",
            owner=self.user_a,
        )
        WorkspaceMember.objects.create(
            workspace=self.workspace_a,
            user=self.user_a,
            role=User.ROLE_OWNER,
        )
        self.user_b = User.objects.create(
            email="audit-owner-b@example.test",
            status=User.STATUS_ACTIVE,
            is_email_verified=True,
            role=User.ROLE_OWNER,
        )
        self.workspace_b = Workspace.objects.create(
            name="Audit Workspace B",
            owner=self.user_b,
        )
        WorkspaceMember.objects.create(
            workspace=self.workspace_b,
            user=self.user_b,
            role=User.ROLE_OWNER,
        )
        self.auth_a = {
            "HTTP_AUTHORIZATION": (
                f"Bearer {generate_access_token(self.user_a, self.workspace_a.id)}"
            )
        }
        self.auth_b = {
            "HTTP_AUTHORIZATION": (
                f"Bearer {generate_access_token(self.user_b, self.workspace_b.id)}"
            )
        }

    def upload(self, content: bytes, filename: str = "orders.csv", **extra):
        payload = {
            "file": SimpleUploadedFile(filename, content, content_type="text/csv"),
            "workspaceId": self.workspace_a.id,
            **extra,
        }
        return self.client.post(
            "/api/v2/ingestion/upload",
            payload,
            format="multipart",
            **self.auth_a,
        )


class CSVImportEndToEndAuditTests(IsolatedAuditCase):
    """Happy-path, malformed, encoding, idempotency and tenant-boundary cases."""

    def test_imp_001_profiles_valid_csv_and_persists_only_in_temporary_root(self):
        response = self.upload(VALID_CSV, "orders-normal.csv")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "PROFILED")
        self.assertIsInstance(body["sessionId"], str)
        self.assertEqual(body["file"]["originalFilename"], "orders-normal.csv")
        self.assertEqual(body["profile"]["totalRows"], 2)
        self.assertEqual(body["profile"]["totalColumns"], 7)
        self.assertEqual(body["profile"]["headers"], [
            "order_id", "item_sku", "product_name", "quantity", "price", "cost", "order_date",
        ])
        self.assertEqual(body["profile"]["validation"]["status"], "VALIDATED")

        session = IngestionSession.objects.get(id=body["sessionId"])
        self.assertTrue(os.path.isfile(session.storage_path))
        self.assertEqual(
            os.path.commonpath([self.upload_root.name, session.storage_path]),
            self.upload_root.name,
        )
        self.assertNotIn("..", os.path.relpath(session.storage_path, self.upload_root.name).split(os.sep))

    def test_imp_002_same_action_key_returns_existing_session_without_duplicate(self):
        first = self.upload(VALID_CSV, idempotencyKey="audit-action-001")
        second = self.upload(VALID_CSV, idempotencyKey="audit-action-001")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["sessionId"], first.json()["sessionId"])
        self.assertTrue(second.json()["idempotent_retry"])
        self.assertEqual(IngestionSession.objects.filter(workspace=self.workspace_a).count(), 1)

    def test_imp_003_requires_authenticated_tenant_context(self):
        response = self.client.post(
            "/api/v2/ingestion/upload",
            {"file": SimpleUploadedFile("orders.csv", VALID_CSV, content_type="text/csv")},
            format="multipart",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "UNAUTHENTICATED")

    def test_imp_004_rejects_client_attempt_to_switch_workspace(self):
        response = self.upload(VALID_CSV, workspaceId=self.workspace_b.id)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "WORKSPACE_MISMATCH")
        self.assertEqual(IngestionSession.objects.count(), 0)

    def test_imp_005_blocks_second_tenant_from_reading_first_tenant_session(self):
        upload = self.upload(VALID_CSV)
        session_id = upload.json()["sessionId"]

        response = self.client.get(
            f"/api/v2/ingestion/sessions/{session_id}",
            **self.auth_b,
        )

        # The route may deliberately return either 403 (explicit authorization
        # denial) or 404 (non-enumerable object).  Both protect the session;
        # the response must not disclose its identifier or profile.
        self.assertIn(response.status_code, {403, 404})
        self.assertNotIn(session_id, response.content.decode("utf-8"))

    def test_imp_006_rejects_empty_binary_duplicate_header_and_missing_sku_header(self):
        cases = {
            "empty.csv": (b"", "File rỗng"),
            "binary.csv": (b"sku\x00,payload\nSKU-1,\x00\n", "dữ liệu nhị phân"),
            "duplicate.csv": (b"sku,quantity,sku\nSKU-1,1,SKU-1\n", "cột trùng lặp"),
            "no-sku.csv": (b"warehouse,created_at\nA,2026-10-01\n", "Thiếu required column"),
        }
        for filename, (content, expected_error) in cases.items():
            with self.subTest(filename=filename):
                response = self.upload(content, filename)
                self.assertEqual(response.status_code, 400)
                body = response.json()
                self.assertEqual(body["status"], "REJECT")
                self.assertIn(expected_error, body["error"])
                self.assertNotIn("Traceback", body["error"])

    def test_imp_007_profiles_unicode_and_quoted_comma(self):
        content = (
            "order_id,item_sku,product_name,quantity,price,cost,order_date\n"
            'ORD-UNICODE,SKU-UNICODE,"Sữa, vị dâu",2,120000,80000,2026-10-01\n'
        ).encode("utf-8")
        response = self.upload(content, "unicode.csv")

        self.assertEqual(response.status_code, 200)
        profile = response.json()["profile"]
        self.assertEqual(profile["validation"]["status"], "VALIDATED")
        self.assertEqual(profile["headers"][0], "order_id")
        self.assertEqual(profile["totalRows"], 1)
        self.assertEqual(profile["previewRows"][0][2], "Sữa, vị dâu")

    def test_imp_007b_strips_utf8_bom_from_first_header(self):
        """UTF-8 BOM is encoding metadata, not part of the canonical header."""
        content = (
            "\ufefforder_id,item_sku,product_name,quantity,price,cost,order_date\n"
            'ORD-BOM,SKU-BOM,"Sữa, vị dâu",2,120000,80000,2026-10-01\n'
        ).encode("utf-8")
        response = self.upload(content, "bom-unicode.csv")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["profile"]["headers"][0], "order_id")

    def test_imp_008_rejects_invalid_session_type_without_creating_session(self):
        response = self.upload(VALID_CSV, sessionType="REPLACE_EVERYTHING")

        self.assertEqual(response.status_code, 400)
        self.assertIn("sessionType", response.json()["error"])
        self.assertEqual(IngestionSession.objects.count(), 0)

    def test_imp_009_sanitizes_filename_before_local_storage(self):
        response = self.upload(VALID_CSV, "../../outside.csv")

        self.assertEqual(response.status_code, 200)
        session = IngestionSession.objects.get(id=response.json()["sessionId"])
        self.assertTrue(os.path.isfile(session.storage_path))
        self.assertEqual(
            os.path.commonpath([self.upload_root.name, session.storage_path]),
            self.upload_root.name,
        )
        self.assertNotEqual(os.path.basename(session.storage_path), "outside.csv")

    def test_imp_010_profiles_semicolon_csv_with_correct_row_shape(self):
        """A detected semicolon delimiter must also be used by the profiler."""
        content = (
            "order_id;item_sku;product_name;quantity;price;cost;order_date\n"
            "ORD-SC;SKU-SC;Sua bot;2;120000;80000;2026-10-01\n"
        ).encode("utf-8")
        response = self.upload(content, "semicolon.csv")

        self.assertEqual(response.status_code, 200)
        profile = response.json()["profile"]
        self.assertEqual(len(profile["previewRows"][0]), 7)
        self.assertEqual(profile["dateRange"]["start"], "2026-10-01")
        self.assertEqual(profile["uniqueSkuCount"], 1)

    def test_imp_011_preserves_rfc4180_quoted_newline_through_import(self):
        """A valid quoted newline must remain one transaction row after processing."""
        content = (
            "order_id,item_sku,product_name,quantity,price,cost,order_date\n"
            'ORD-QN,SKU-QN,"Sữa, vị dâu\nhộp 400g",2,120000,80000,2026-10-01\n'
        ).encode("utf-8")
        profile_response = self.upload(content, "quoted-newline.csv")
        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(profile_response.json()["profile"]["totalRows"], 1)

        process_response = self.client.post(
            "/api/v1/import/process",
            {
                "file": SimpleUploadedFile("quoted-newline.csv", content, content_type="text/csv"),
                "workspaceId": self.workspace_a.id,
                "sessionType": "INITIAL",
            },
            format="multipart",
            **self.auth_a,
        )
        self.assertEqual(process_response.status_code, 200)
        body = process_response.json()
        self.assertEqual(body["rows_received"], 1)
        self.assertEqual(body["rows_valid"], 1)
        self.assertEqual(body["rows_rejected"], 0)


class PublicDataExposureAuditTests(IsolatedAuditCase):
    """Security expectations for records that belong to another tenant."""

    def _create_risk_record(self, product_name="Tenant A confidential product"):
        session = IngestionSession.objects.create(
            workspace=self.workspace_a,
            original_filename="audit.csv",
            file_hash="a" * 64,
            status="PROFILED",
        )
        return SlowMovingRiskAssessment.objects.create(
            session=session,
            sku="AUDIT-SECRET-SKU",
            canonical_sku_id="AUDIT-SECRET-SKU",
            product_name=product_name,
            risk_class="CRITICAL",
            risk_score=0.99,
            evidence={"sales_velocity_90d": 0.01, "dsls": 99},
        )

    def test_sec_001_anonymous_risk_export_must_not_disclose_tenant_a_record(self):
        self._create_risk_record()

        response = self.client.get("/api/v1/export/risk")
        self.assertIn(response.status_code, {401, 403})
        self.assertNotIn("AUDIT-SECRET-SKU", response.content.decode("utf-8-sig"))

    def test_sec_002_export_must_neutralize_spreadsheet_formula_cells(self):
        formula = '=HYPERLINK("https://invalid.test","open")'
        self._create_risk_record(product_name=formula)

        response = self.client.get("/api/v1/export/risk", **self.auth_a)
        self.assertEqual(response.status_code, 200)
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        product_names = [row[1] for row in rows[1:]]
        self.assertTrue(all(not value.startswith(("=", "+", "-", "@")) for value in product_names))

    def test_sec_003_anonymous_capital_analysis_read_must_be_denied(self):
        analysis = CapitalExposureAnalysisRecord.objects.create(
            merchant_id=f"workspace:{self.workspace_a.id}",
            dataset_version="audit-private-v1",
            total_skus=7,
            total_inventory_value=123456.0,
        )

        response = self.client.get(f"/api/capital-exposure/analyses/{analysis.analysis_id}/summary")
        self.assertIn(response.status_code, {401, 403, 404})
        self.assertNotIn(f"workspace:{self.workspace_a.id}", response.content.decode("utf-8"))

        other_workspace_response = self.client.get(
            f"/api/capital-exposure/analyses/{analysis.analysis_id}/summary",
            **self.auth_b,
        )
        self.assertEqual(other_workspace_response.status_code, 404)

    def test_sec_004_anonymous_explanation_read_must_be_denied(self):
        session = IngestionSession.objects.create(
            workspace=self.workspace_a,
            original_filename="audit-explanations.csv",
            file_hash="b" * 64,
            status="PROFILED",
        )
        RiskExplanationRecord.objects.create(
            session=session,
            sku="AUDIT-PRIVATE-EXPLANATION",
            canonical_sku_id="AUDIT-PRIVATE-EXPLANATION",
            product_name="Tenant A explanation",
            risk_class="CRITICAL",
            risk_probability=0.99,
            risk_score=0.99,
            explanation_payload={
                "sku": "AUDIT-PRIVATE-EXPLANATION",
                "risk_assessment": {"risk_class": "CRITICAL", "risk_probability": 0.99},
                "metadata": {"model_version": "audit-v1"},
            },
        )

        response = self.client.get("/api/explanations/AUDIT-PRIVATE-EXPLANATION")
        self.assertIn(response.status_code, {401, 403, 404})
        self.assertNotIn("AUDIT-PRIVATE-EXPLANATION", response.content.decode("utf-8"))

        other_workspace_response = self.client.get(
            "/api/explanations/AUDIT-PRIVATE-EXPLANATION",
            **self.auth_b,
        )
        self.assertEqual(other_workspace_response.status_code, 404)


class LegacyEndpointAccessAuditTests(IsolatedAuditCase):
    """Audit legacy import and DSS routes that must not bypass tenant controls.

    The test patches the DSS calculation boundary only.  It does not load any
    merchant file or model artifact; the view's authorization and cache scope
    are what this audit verifies.
    """

    def setUp(self):
        super().setUp()
        from supplyforge.views import dss_web

        dss_web._CACHE_PAYLOADS.clear()
        dss_web._CACHE_SUMMARY.clear()
        self.addCleanup(dss_web._CACHE_PAYLOADS.clear)
        self.addCleanup(dss_web._CACHE_SUMMARY.clear)

    def test_sec_005_anonymous_legacy_product_sync_must_be_denied(self):
        payload = b'[{"itemSku":"LEGACY-SECRET-SKU","productName":"Private product"}]'
        response = self.client.post(
            "/api/v1/sync/products",
            {"file": SimpleUploadedFile("products.json", payload, content_type="application/json")},
            format="multipart",
        )

        self.assertIn(response.status_code, {401, 403})

    def test_sec_005b_authenticated_legacy_product_sync_uses_active_workspace(self):
        payload = b'[{"itemSku":"LEGACY-SKU-A","productName":"Private product"}]'
        response = self.client.post(
            "/api/v1/sync/products",
            {"file": SimpleUploadedFile("products.json", payload, content_type="application/json")},
            format="multipart",
            **self.auth_a,
        )

        self.assertEqual(response.status_code, 200)
        product = Product.objects.get(item_sku="LEGACY-SKU-A")
        self.assertEqual(product.workspace_id, self.workspace_a.id)
        self.assertEqual(product.user_id, str(self.user_a.id))

    def test_sec_006_anonymous_legacy_order_sync_must_be_denied(self):
        payload = b'{"orders":[{"orderId":"LEGACY-PRIVATE-ORDER","status":"COMPLETED"}]}'
        response = self.client.post(
            "/api/v1/sync/orders",
            {"file": SimpleUploadedFile("orders.json", payload, content_type="application/json")},
            format="multipart",
        )

        self.assertIn(response.status_code, {401, 403})

    def test_sec_006b_authenticated_legacy_order_sync_uses_active_workspace(self):
        payload = b'{"orders":[{"orderId":"LEGACY-ORDER-A","status":"COMPLETED"}]}'
        response = self.client.post(
            "/api/v1/sync/orders",
            {"file": SimpleUploadedFile("orders.json", payload, content_type="application/json")},
            format="multipart",
            **self.auth_a,
        )

        self.assertEqual(response.status_code, 200)
        order = Order.objects.get(order_id="LEGACY-ORDER-A")
        self.assertEqual(order.workspace_id, self.workspace_a.id)
        self.assertEqual(order.user_id, str(self.user_a.id))

    def test_sec_007_dss_cache_must_not_cross_tenant_boundaries(self):
        payloads = [{"itemId": "LEGACY-DSS-SECRET", "risk": "CRITICAL"}]
        summary = {"total_skus": 1, "risk_distribution": {"CRITICAL": 1}}
        card = {"itemId": "LEGACY-DSS-SECRET", "explanation": "Tenant A only"}

        with patch(
            "supplyforge.views.dss_web.MerchantDSSWebService.process_merchant_upload",
            return_value=(payloads, summary),
        ), patch(
            "supplyforge.views.dss_web.MerchantDSSWebService.get_sku_decision_card",
            return_value=card,
        ):
            upload = self.client.post(
                "/api/v1/dss/upload",
                {"file": SimpleUploadedFile("dss.csv", b"sku\nLEGACY-DSS-SECRET\n", content_type="text/csv")},
                format="multipart",
                **self.auth_a,
            )
            self.assertEqual(upload.status_code, 200)

            owner_response = self.client.get(
                "/api/v1/dss/sku/LEGACY-DSS-SECRET",
                **self.auth_a,
            )
            self.assertEqual(owner_response.status_code, 200)
            self.assertEqual(owner_response.json()["explanation"], "Tenant A only")

            response = self.client.get("/api/v1/dss/sku/LEGACY-DSS-SECRET", **self.auth_b)

        self.assertIn(response.status_code, {403, 404, 409})
        self.assertNotIn("Tenant A only", response.content.decode("utf-8"))
