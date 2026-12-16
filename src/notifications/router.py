from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.api.dependencies import get_current_user, require_admin
from src.models.user import User as CurrentUser
from src.notifications.dependencies import get_notification_service
from src.notifications.schemas import (
    MessageTemplateOut,
    NotificationOut,
    RetryRunOut,
    UpsertTemplateBody,
)
from src.notifications.service import NotificationService
from src.payments.dependencies import SUPPORT, require_roles

router = APIRouter(tags=["notifications"])

NotificationSvc = Annotated[NotificationService, Depends(get_notification_service)]
AnyUser = Annotated[CurrentUser, Depends(get_current_user)]
AdminUser = Annotated[CurrentUser, Depends(require_admin)]
StaffUser = Annotated[CurrentUser, Depends(require_roles(SUPPORT, "ADMIN"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/notifications", response_model=list[NotificationOut])
def my_notifications(
    user: AnyUser,
    service: NotificationSvc,
    limit: Limit = 20,
    offset: Offset = 0,
):
    """List the authenticated user's notifications."""
    return [
        NotificationOut.model_validate(n)
        for n in service.list_for_user(user.id, limit, offset)
    ]


@router.post("/notifications/retry", response_model=RetryRunOut)
def trigger_notification_retries(user: StaffUser, service: NotificationSvc):
    """Retry pending failed notifications (up to 3 retries before UNDELIVERED)."""
    return RetryRunOut(processed=service.retry_pending())


@router.get("/notifications/templates", response_model=list[MessageTemplateOut])
def list_templates(user: StaffUser, service: NotificationSvc):
    """List all notification message templates."""
    return [MessageTemplateOut.model_validate(t) for t in service.list_templates()]


@router.post(
    "/notifications/templates",
    response_model=MessageTemplateOut,
    status_code=201,
)
def upsert_template(
    body: UpsertTemplateBody,
    user: AdminUser,
    service: NotificationSvc,
):
    """Create or update a notification message template."""
    template = service.upsert_template(body.code, body.channel, body.body)
    return MessageTemplateOut.model_validate(template)
