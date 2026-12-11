"""Member 4 administrative APIs. Authentication headers are an integration seam."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
import json
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, UploadFile, File, Form
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.db.session import get_db
from src.member4.models import (AuditLog, ConfigSetting, Notification, ReconciliationDifference,
                                ReconciliationReport, SettlementFile, SettlementRecord)
from src.member4.services.reconciliation import parse_settlement_csv, reconcile_with_details
from src.member4.services.rabbitmq import publish_payment_finalized

router = APIRouter(prefix="/api/v1/admin", tags=["Member 4 - Administration"])


def require_admin(x_actor_id: str = Header(...), x_role: str = Header(...)) -> str:
    if x_role.lower() not in {"admin", "support"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return x_actor_id


def require_support(x_actor_id: str = Header(...), x_role: str = Header(...)) -> str:
    if x_role.lower() != "support":
        raise HTTPException(status_code=403, detail="Support permission required")
    return x_actor_id


class ConfigUpdate(BaseModel):
    value: dict = Field(min_length=1)


class BlockRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PaymentFinalizedEvent(BaseModel):
    event_id: UUID
    payment_reference: str = Field(min_length=1, max_length=80)
    status: str
    recipients: dict[str, str]
    details: str = ""

    @field_validator("status")
    @classmethod
    def validate_final_status(cls, value):
        if value not in {"Completed", "Failed"}:
            raise ValueError("status must be Completed or Failed")
        return value


class PayLinkPaymentRecord(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(ge=0)
    status: str = Field(min_length=1, max_length=30)


@router.post("/accounts/{account_id}/block")
def block_account(account_id: UUID, body: BlockRequest, actor: str = Depends(require_support), db: Session = Depends(get_db)):
    from src.models.user import User
    user = db.get(User, account_id)
    if user is None:
        raise HTTPException(404, "Account not found")
    user.status = "blocked"
    db.add(AuditLog(actor_id=actor, action="ACCOUNT_BLOCKED", entity_type="user", entity_reference=str(account_id), outcome="SUCCESS", details={"reason": body.reason}))
    db.commit()
    return {"account_id": str(account_id), "status": "blocked"}


@router.post("/accounts/{account_id}/unblock")
def unblock_account(account_id: UUID, body: BlockRequest, actor: str = Depends(require_support), db: Session = Depends(get_db)):
    from src.models.user import User
    user = db.get(User, account_id)
    if user is None:
        raise HTTPException(404, "Account not found")
    user.status = "active"
    db.add(AuditLog(actor_id=actor, action="ACCOUNT_UNBLOCKED", entity_type="user", entity_reference=str(account_id), outcome="SUCCESS", details={"reason": body.reason}))
    db.commit()
    return {"account_id": str(account_id), "status": "active"}


@router.put("/config/{key}")
def update_config(key: str, body: ConfigUpdate, actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    allowed_keys = {"fee_rules", "payment_limits", "daily_limit_reset_timezone"}
    if key not in allowed_keys:
        raise HTTPException(422, "Unsupported configuration key")
    for field, value in body.value.items():
        if isinstance(value, (int, float, Decimal)) and value < 0:
            raise HTTPException(422, f"{field} must be non-negative")
    setting = db.scalar(select(ConfigSetting).where(ConfigSetting.key == key))
    old_value = setting.value if setting else None
    if setting is None:
        setting = ConfigSetting(key=key, value=body.value, updated_by=actor)
        db.add(setting)
    else:
        setting.value, setting.updated_by = body.value, actor
    db.add(AuditLog(actor_id=actor, action="CONFIG_UPDATED", entity_type="config_setting", entity_reference=key, outcome="SUCCESS", details={"old_value": old_value, "new_value": body.value}))
    db.commit()
    return {"key": key, "value": setting.value}


@router.get("/config")
def list_config(actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(ConfigSetting).order_by(ConfigSetting.key)).all()
    return [{"key": row.key, "value": row.value, "updated_by": row.updated_by, "updated_at": row.updated_at} for row in rows]


@router.get("/audit")
def list_audit_logs(limit: int = Query(100, ge=1, le=500), actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": str(row.id), "actor_id": row.actor_id, "action": row.action, "entity_type": row.entity_type, "entity_reference": row.entity_reference, "outcome": row.outcome, "details": row.details, "created_at": row.created_at} for row in rows]


@router.get("/notifications")
def list_notifications(limit: int = Query(100, ge=1, le=500), status: str | None = None, actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
    if status:
        query = query.where(Notification.status == status)
    rows = db.scalars(query).all()
    return [{"id": str(row.id), "payment_reference": row.payment_reference, "channel": row.channel, "status": row.status, "attempts": row.attempts, "last_error": row.last_error} for row in rows]


@router.get("/notifications/{notification_id}")
def get_notification(notification_id: UUID, actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.get(Notification, notification_id)
    if row is None:
        raise HTTPException(404, "Notification not found")
    return {"id": str(row.id), "payment_reference": row.payment_reference, "channel": row.channel, "status": row.status, "attempts": row.attempts, "last_error": row.last_error, "payload": row.payload}


@router.post("/events/payment-finalized", status_code=202)
async def publish_final_payment_event(body: PaymentFinalizedEvent, actor: str = Depends(require_admin)):
    if body.status not in {"Completed", "Failed"}:
        raise HTTPException(422, "Only final Completed or Failed statuses are accepted")
    if set(body.recipients) - {"sms", "email", "push"}:
        raise HTTPException(422, "Supported recipient channels are sms, email and push")
    try:
        await publish_payment_finalized(body.model_dump(mode="json"))
    except (ValueError, Exception) as exc:
        raise HTTPException(503, f"Could not publish payment event: {exc}") from exc
    return {"accepted": True, "event_id": str(body.event_id)}


@router.post("/reconciliation/upload")
async def upload_settlement_file(biller_code: str = Form(...), business_date: date = Form(...), paylink_records_json: str = Form(...), file: UploadFile = File(...), actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(415, "Settlement file must be CSV")
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Settlement file exceeds 5 MB")
    try:
        content = raw.decode("utf-8-sig")
        rows = parse_settlement_csv(content)
        raw_records = json.loads(paylink_records_json)
        paylink_records = [PayLinkPaymentRecord.model_validate(item) for item in raw_records]
        paylink = {item.payment_reference: {"amount": item.amount, "status": item.status} for item in paylink_records}
        if len(paylink) != len(paylink_records):
            raise ValueError("Duplicate PayLink payment references supplied")
        result = reconcile_with_details(rows, paylink)
    except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(422, str(exc)) from exc

    settlement_file = SettlementFile(filename=file.filename, biller_code=biller_code, business_date=datetime.combine(business_date, time.min, tzinfo=ZoneInfo("Africa/Cairo")), status="Reconciled")
    db.add(settlement_file)
    db.flush()
    for row in rows:
        db.add(SettlementRecord(settlement_file_id=settlement_file.id, payment_reference=row["payment_reference"], amount=row["amount"], biller_status=row["status"], row_number=row["row_number"]))
    report = ReconciliationReport(settlement_file_id=settlement_file.id, total_rows=result["total_rows"], matched_rows=result["matched_rows"], difference_rows=result["difference_rows"])
    db.add(report)
    db.flush()
    for difference in result["differences"]:
        db.add(ReconciliationDifference(report_id=report.id, payment_reference=difference["payment_reference"], difference_type=difference["difference_type"], paylink_amount=difference.get("paylink_amount"), biller_amount=difference.get("biller_amount"), details=difference["details"]))
    db.add(AuditLog(actor_id=actor, action="SETTLEMENT_RECONCILED", entity_type="settlement_file", entity_reference=str(settlement_file.id), outcome="SUCCESS", details={"report_id": str(report.id), "differences": result["difference_rows"]}))
    db.commit()
    return {"settlement_file_id": str(settlement_file.id), "report_id": str(report.id), "total_rows": result["total_rows"], "matched_rows": result["matched_rows"], "difference_rows": result["difference_rows"]}


@router.get("/reconciliation/{report_id}")
def get_reconciliation_report(report_id: UUID, actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    report = db.get(ReconciliationReport, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    differences = db.scalars(select(ReconciliationDifference).where(ReconciliationDifference.report_id == report_id)).all()
    return {"id": str(report.id), "total_rows": report.total_rows, "matched_rows": report.matched_rows, "difference_rows": report.difference_rows, "differences": [{"payment_reference": d.payment_reference, "difference_type": d.difference_type, "paylink_amount": str(d.paylink_amount) if d.paylink_amount is not None else None, "biller_amount": str(d.biller_amount) if d.biller_amount is not None else None, "details": d.details} for d in differences]}


@router.get("/statistics/daily")
def daily_statistics(day: date = Query(default_factory=date.today), actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    # The supplied repository has no Payment model/table or biller association.
    # Do not fabricate totals; report the missing integration explicitly.
    return {"date": day.isoformat(), "timezone": "Africa/Cairo", "status": "payment_read_model_not_available", "billers": [], "message": "Daily payment, fee, commission and failure totals require the payment module read model."}
