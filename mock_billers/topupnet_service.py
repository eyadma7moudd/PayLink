"""TopUpNet asynchronous JSON mock provider."""

import asyncio
import os

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field


class InquiryRequest(BaseModel):
    serviceCode: str = Field(min_length=1)
    phoneNumber: str = Field(min_length=1)


class TopUpRequest(BaseModel):
    paymentReference: str = Field(min_length=1)
    serviceId: str = Field(min_length=1)
    amount: str = Field(min_length=1)
    inputValues: dict[str, str] = {}
    callbackUrl: str = Field(min_length=1)


app = FastAPI(title="TopUpNet Mock Biller", version="1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "provider": "topupnet"}


@app.post("/v1/topups/inquiry")
def inquire(request: InquiryRequest) -> dict[str, str]:
    return {
        "status": "SUCCESS",
        "billerReference": f"TU-{request.phoneNumber}",
        "amount": "50.00",
    }


@app.post("/v1/topups")
def create_topup(
    request: TopUpRequest,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    callback_url = _callback_url(request.callbackUrl)
    if _callbacks_enabled() and callback_url:
        background_tasks.add_task(
            _send_success_callback,
            callback_url,
            request.paymentReference,
        )
    return {
        "status": "ACCEPTED",
        "billerReference": f"TU-{request.paymentReference}",
    }


def _callbacks_enabled() -> bool:
    return os.getenv("TOPUPNET_MOCK_CALLBACKS_ENABLED", "false").lower() in {
        "1",
        "true",
        "yes",
    }


def _callback_url(callback_url: str) -> str | None:
    if callback_url.startswith(("http://", "https://")):
        return callback_url
    base_url = os.getenv("TOPUPNET_CALLBACK_BASE_URL", "").strip()
    if not base_url:
        return None
    return f"{base_url.rstrip('/')}/{callback_url.lstrip('/')}"


async def _send_success_callback(callback_url: str, payment_reference: str) -> None:
    delay = float(os.getenv("TOPUPNET_MOCK_CALLBACK_DELAY_SECONDS", "0"))
    if delay < 0:
        raise ValueError("TOPUPNET_MOCK_CALLBACK_DELAY_SECONDS cannot be negative")
    if delay:
        await asyncio.sleep(delay)
    async with httpx.AsyncClient() as client:
        response = await client.post(
            callback_url,
            json={
                "callback_id": f"cb-{payment_reference}",
                "payment_reference": payment_reference,
                "status": "success",
                "biller_reference": f"TU-{payment_reference}",
            },
            timeout=10.0,
        )
        response.raise_for_status()


@app.get("/v1/topups/status")
def topup_status(serviceId: str, paymentReference: str) -> dict[str, str]:
    if not serviceId or not paymentReference:
        raise HTTPException(status_code=400, detail="Top-up identifiers are required")
    return {
        "status": "ACCEPTED",
        "billerReference": f"TU-{paymentReference}",
    }
