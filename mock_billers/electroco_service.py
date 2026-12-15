"""ElectroCo v2 mock provider using the production JSON contract."""

import hashlib
import hmac
import os
import time
from collections.abc import Mapping

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field


class InquiryRequest(BaseModel):
    serviceCode: str = Field(min_length=1)
    meterNumber: str = Field(min_length=1)


class PaymentRequest(BaseModel):
    paymentReference: str = Field(min_length=1)
    billerServiceId: str = Field(min_length=1)
    amountPiasters: int = Field(gt=0)
    inputValues: dict[str, str] = {}


app = FastAPI(title="ElectroCo v2 Mock Biller", version="2.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "provider": "electroco"}


@app.post("/v2/inquiries")
def inquire(request: InquiryRequest, http_request: Request) -> dict[str, object]:
    payload = request.model_dump()
    _validate_signature(http_request, payload)
    _apply_configured_delay()
    return {
        "status": "SUCCESS",
        "billerReference": f"EC-{request.meterNumber}",
        "amountPiasters": 12345,
    }


@app.post("/v2/payments")
def pay(request: PaymentRequest, http_request: Request) -> dict[str, str]:
    payload = request.model_dump()
    _validate_signature(http_request, payload)
    _apply_configured_delay()
    return {
        "status": "PAID",
        "billerReference": f"EC-{request.paymentReference}",
    }


@app.get("/v2/payments/status")
def payment_status(
    billerServiceId: str,
    paymentReference: str,
    http_request: Request,
) -> dict[str, str]:
    _validate_signature(
        http_request,
        {
            "billerServiceId": billerServiceId,
            "paymentReference": paymentReference,
        },
    )
    _apply_configured_delay()
    if not billerServiceId or not paymentReference:
        raise HTTPException(status_code=400, detail="Payment identifiers are required")
    return {
        "status": "PAID",
        "billerReference": f"EC-{paymentReference}",
    }


def _apply_configured_delay() -> None:
    """Delay responses when explicitly configured for resilience testing."""
    raw_delay = os.getenv("ELECTROCO_MOCK_DELAY_SECONDS", "0")
    try:
        delay_seconds = float(raw_delay)
    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail="ELECTROCO_MOCK_DELAY_SECONDS must be numeric",
        ) from exc
    if delay_seconds < 0:
        raise HTTPException(
            status_code=500,
            detail="ELECTROCO_MOCK_DELAY_SECONDS cannot be negative",
        )
    time.sleep(delay_seconds)


def _validate_signature(
    request: Request,
    payload: Mapping[str, object],
) -> None:
    secret = os.getenv("ELECTROCO_MOCK_SIGNING_SECRET", "").strip()
    expected_api_key = os.getenv("ELECTROCO_MOCK_API_KEY", "").strip()
    if not secret and not expected_api_key:
        return

    if expected_api_key and request.headers.get("X-API-Key") != expected_api_key:
        raise HTTPException(status_code=401, detail="Invalid ElectroCo API key")

    provided_signature = request.headers.get("X-Signature", "")
    canonical = "&".join(
        f"{key}={payload[key]}" for key in sorted(payload)
    )
    expected_signature = hmac.new(
        secret.encode(), canonical.encode(), hashlib.sha256
    ).hexdigest()
    if not secret or not hmac.compare_digest(provided_signature, expected_signature):
        raise HTTPException(status_code=401, detail="Invalid ElectroCo signature")
