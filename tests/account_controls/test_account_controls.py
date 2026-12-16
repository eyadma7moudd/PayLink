from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.account_controls.dependencies import (
    get_account_control_service,
    get_admin_stats_service,
)
from src.account_controls.ports import (
    AccountStatusView,
    BillerFailureCount,
    DailyAdminStats,
)
from src.account_controls.router import router
from src.account_controls.service import AccountControlService, AdminStatsService
from src.api.dependencies import get_current_user, require_admin


class FakeAccountRepo:
    def __init__(self, user_id: UUID) -> None:
        self.statuses = {
            user_id: AccountStatusView(user_id=user_id, status="ACTIVE", blocked_until=None)
        }
        self.commits = 0

    def block_user(self, user_id: UUID, blocked_until: datetime | None):
        if user_id not in self.statuses:
            return None
        view = AccountStatusView(
            user_id=user_id, status="BLOCKED", blocked_until=blocked_until
        )
        self.statuses[user_id] = view
        return view

    def unblock_user(self, user_id: UUID):
        if user_id not in self.statuses:
            return None
        view = AccountStatusView(user_id=user_id, status="ACTIVE", blocked_until=None)
        self.statuses[user_id] = view
        return view

    def commit(self) -> None:
        self.commits += 1


class RecordingAudit:
    def __init__(self) -> None:
        self.entries: list[dict] = []

    def record(self, *, actor_id, action, target_type, target_id, reason=None) -> None:
        self.entries.append(
            {
                "actor_id": actor_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "reason": reason,
            }
        )


class FakeStatsRepo:
    def get_daily_stats(
        self, start_at: datetime, end_at: datetime, date_label: str
    ) -> DailyAdminStats:
        return DailyAdminStats(
            date=date_label,
            total_payments=10,
            completed_payments=8,
            failed_payments=2,
            total_fees_earned=Decimal("20.00"),
            total_commissions_paid=Decimal("4.00"),
            failures_per_biller=[
                BillerFailureCount(
                    biller_code="AQUACO", biller_name="AquaCo", failed_count=2
                )
            ],
        )


def _make_client(role: str, target_user_id: UUID):
    actor = SimpleNamespace(id=uuid4(), role=role, status="ACTIVE")
    audit = RecordingAudit()
    ctrl_service = AccountControlService(
        accounts=FakeAccountRepo(target_user_id),
        audit=audit,
    )
    stats_service = AdminStatsService(FakeStatsRepo())

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_account_control_service] = lambda: ctrl_service
    app.dependency_overrides[get_admin_stats_service] = lambda: stats_service
    if role == "ADMIN":
        app.dependency_overrides[require_admin] = lambda: actor
    return TestClient(app), audit


def test_support_can_block_and_unblock_customer_with_audit():
    target_id = uuid4()
    client, audit = _make_client("SUPPORT", target_id)

    block_resp = client.post(
        f"/accounts/{target_id}/block",
        json={"reason": "Suspicious activity"},
    )
    assert block_resp.status_code == 200
    assert block_resp.json()["status"] == "BLOCKED"
    assert audit.entries[0]["action"] == "ACCOUNT_BLOCKED"

    unblock_resp = client.post(f"/accounts/{target_id}/unblock")
    assert unblock_resp.status_code == 200
    assert unblock_resp.json()["status"] == "ACTIVE"
    assert audit.entries[1]["action"] == "ACCOUNT_UNBLOCKED"


def test_customer_cannot_block_or_view_daily_stats():
    target_id = uuid4()
    client, _ = _make_client("CUSTOMER", target_id)

    assert (
        client.post(f"/accounts/{target_id}/block", json={"reason": "x"}).status_code
        == 403
    )
    assert client.get("/admin/stats/daily").status_code == 403


def test_admin_can_view_daily_stats():
    client, _ = _make_client("ADMIN", uuid4())
    resp = client.get("/admin/stats/daily?date=2026-12-16")

    assert resp.status_code == 200
    body = resp.json()
    assert body["date"] == date(2026, 12, 16).isoformat()
    assert body["total_payments"] == 10
    assert body["failures_per_biller"][0]["biller_code"] == "AQUACO"
