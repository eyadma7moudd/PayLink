from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, require_admin
from src.reconciliation.dependencies import get_reconciliation_service
from src.reconciliation.router import router
from src.reconciliation.service import (
    ReconciliationDifferenceNotFoundError,
    ReconciliationReportNotFoundError,
)


class FakeReconciliationService:
    def __init__(self):
        self.report_id = uuid4()
        self.difference_id = uuid4()
        self.uploads = []
        self.reviewed = False

    def reconcile_csv(self, content, **kwargs):
        self.uploads.append((content, kwargs))
        report = SimpleNamespace(
            id=self.report_id,
            settlement_file_id=uuid4(),
            run_date=date(2026, 12, 18),
        )
        difference = SimpleNamespace(
            id=self.difference_id,
            report_id=self.report_id,
            payment_id=None,
            settlement_record_id=uuid4(),
            difference_type="UNEXPECTED_SETTLEMENT",
            note="Needs review",
            reviewed=False,
        )
        return SimpleNamespace(report=report, differences=(difference,))

    def get_report(self, report_id):
        if report_id != self.report_id:
            raise ReconciliationReportNotFoundError(str(report_id))
        return SimpleNamespace(
            id=self.report_id,
            settlement_file_id=uuid4(),
            run_date=date(2026, 12, 18),
        )

    def list_differences(self, report_id):
        if report_id != self.report_id:
            raise ReconciliationReportNotFoundError(str(report_id))
        return []

    def review_difference(self, difference_id, *, reviewed, actor_id):
        if difference_id != self.difference_id:
            raise ReconciliationDifferenceNotFoundError(str(difference_id))
        self.reviewed = reviewed
        return SimpleNamespace(
            id=self.difference_id,
            report_id=self.report_id,
            payment_id=None,
            settlement_record_id=uuid4(),
            difference_type="UNEXPECTED_SETTLEMENT",
            note="Needs review",
            reviewed=reviewed,
        )


def make_client(role="ADMIN"):
    user = SimpleNamespace(id=uuid4(), role=role, status="ACTIVE")
    service = FakeReconciliationService()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_reconciliation_service] = lambda: service
    if role == "ADMIN":
        app.dependency_overrides[require_admin] = lambda: user
    return TestClient(app), service


def test_admin_can_upload_csv_and_receive_report():
    client, service = make_client()

    response = client.post(
        "/admin/reconciliation/reports",
        json={
            "biller_id": str(uuid4()),
            "file_date": "2026-12-18",
            "file_name": "daily.csv",
            "content": "biller_reference,amount,status\nEC-1,100.00,SETTLED\n",
        },
    )

    assert response.status_code == 201
    assert response.json()["differences"][0]["difference_type"] == (
        "UNEXPECTED_SETTLEMENT"
    )
    assert service.uploads


def test_non_admin_cannot_upload_reconciliation_file():
    client, _ = make_client("CUSTOMER")

    response = client.post(
        "/admin/reconciliation/reports",
        json={
            "biller_id": str(uuid4()),
            "file_date": "2026-12-18",
            "file_name": "daily.csv",
            "content": "biller_reference,amount,status\nEC-1,100.00,SETTLED\n",
        },
    )

    assert response.status_code == 403


def test_admin_can_read_report_and_mark_difference_reviewed():
    client, service = make_client()

    report_response = client.get(
        f"/admin/reconciliation/reports/{service.report_id}"
    )
    assert report_response.status_code == 200
    assert report_response.json()["id"] == str(service.report_id)

    review_response = client.patch(
        f"/admin/reconciliation/differences/{service.difference_id}",
        json={"reviewed": True},
    )
    assert review_response.status_code == 200
    assert review_response.json()["reviewed"] is True
