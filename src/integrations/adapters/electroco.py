"""ElectroCo REST/JSON adapter.

The transport is injected so the adapter can use a mock server in tests. All
ElectroCo-specific field names, signing, and piaster conversion stay here.
"""

import hmac
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from typing import Protocol
from uuid import UUID

from src.billers.contracts import InquiryRequest, InquiryResult
from src.integrations.adapters.base import BillerAdapter
from src.integrations.errors import (
    BillerProtocolError,
    BillerUnavailableError,
    BillerValidationError,
)
from src.payments.ports import (
    BillerPayRequest,
    BillerResult,
    BillerStatus,
    BillerTimeoutError,
)


class ElectroCoTransport(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        json: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        ...

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        params: Mapping[str, str],
        timeout: float,
    ) -> Mapping[str, object]:
        ...


class ElectroCoAdapter(BillerAdapter):
    def __init__(
        self,
        base_url: str,
        api_key: str,
        signing_secret: str,
        transport: ElectroCoTransport,
        timeout_seconds: float = 10.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._signing_secret = signing_secret
        self._transport = transport
        self._timeout_seconds = timeout_seconds

    def with_base_url(self, base_url: str) -> "ElectroCoAdapter":
        return ElectroCoAdapter(
            base_url=base_url,
            api_key=self._api_key,
            signing_secret=self._signing_secret,
            transport=self._transport,
            timeout_seconds=self._timeout_seconds,
        )

    def inquire(self, request: InquiryRequest) -> InquiryResult:
        meter_number = request.input_values.get("meter_number", "").strip()
        if not meter_number:
            raise BillerValidationError("meter_number is required")

        payload = {
            "serviceCode": request.service.code,
            "meterNumber": meter_number,
        }
        response = self._post("/v2/inquiries", payload)
        status = self._status(response)
        if status not in {"SUCCESS", "CONFIRMED"}:
            raise BillerValidationError(self._reason(response, "Inquiry refused"))

        reference = self._string(response, "billerReference")
        amount_piasters = self._integer(response, "amountPiasters")
        return InquiryResult(
            biller_reference=reference,
            bill_amount=(Decimal(amount_piasters) / Decimal(100)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
            input_values=dict(request.input_values),
        )

    def pay(self, request: BillerPayRequest) -> BillerResult:
        amount_piasters = int(
            (request.amount * Decimal(100)).quantize(
                Decimal(1), rounding=ROUND_HALF_UP
            )
        )
        payload = {
            "paymentReference": request.reference,
            "billerServiceId": str(request.biller_service_id),
            "amountPiasters": amount_piasters,
            "inputValues": request.input_values,
        }
        response = self._post("/v2/payments", payload)
        return self._to_result(response)

    def query_status(self, biller_service_id: UUID, reference: str) -> BillerResult:
        response = self._get(
            "/v2/payments/status",
            {
                "billerServiceId": str(biller_service_id),
                "paymentReference": reference,
            },
        )
        return self._to_result(response)

    def supports(self, service) -> bool:
        return service.service_type.upper() == "ELECTRICITY"

    def _post(self, path: str, payload: Mapping[str, object]) -> Mapping[str, object]:
        try:
            return self._transport.post(
                f"{self._base_url}{path}",
                headers=self._headers(payload),
                json=payload,
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise BillerTimeoutError("ElectroCo request timed out") from exc
        except OSError as exc:
            raise BillerUnavailableError("ElectroCo is unavailable") from exc

    def _get(
        self,
        path: str,
        params: Mapping[str, str],
    ) -> Mapping[str, object]:
        try:
            return self._transport.get(
                f"{self._base_url}{path}",
                headers=self._headers(params),
                params=params,
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise BillerTimeoutError("ElectroCo request timed out") from exc
        except OSError as exc:
            raise BillerUnavailableError("ElectroCo is unavailable") from exc

    def _headers(self, payload: Mapping[str, object]) -> dict[str, str]:
        canonical = "&".join(
            f"{key}={payload[key]}" for key in sorted(payload)
        )
        signature = hmac.new(
            self._signing_secret.encode(),
            canonical.encode(),
            sha256,
        ).hexdigest()
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-API-Key": self._api_key,
            "X-Signature": signature,
        }

    @staticmethod
    def _status(response: Mapping[str, object]) -> str:
        value = response.get("status")
        if not isinstance(value, str):
            raise BillerProtocolError("ElectroCo response has no status")
        return value.upper()

    @classmethod
    def _to_result(cls, response: Mapping[str, object]) -> BillerResult:
        status = cls._status(response)
        reference = response.get("billerReference")
        if reference is not None and not isinstance(reference, str):
            raise BillerProtocolError("Invalid ElectroCo biller reference")

        if status in {"SUCCESS", "CONFIRMED", "PAID"}:
            return BillerResult(BillerStatus.CONFIRMED, reference)
        if status in {"FAILED", "REFUSED", "REJECTED"}:
            return BillerResult(
                BillerStatus.REFUSED,
                reference,
                cls._reason(response, "ElectroCo refused the payment"),
            )
        raise BillerProtocolError(f"Unknown ElectroCo status: {status}")

    @staticmethod
    def _string(response: Mapping[str, object], key: str) -> str:
        value = response.get(key)
        if not isinstance(value, str) or not value.strip():
            raise BillerProtocolError(f"ElectroCo response has no {key}")
        return value

    @staticmethod
    def _integer(response: Mapping[str, object], key: str) -> int:
        value = response.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise BillerProtocolError(f"ElectroCo response has invalid {key}")
        return value

    @staticmethod
    def _reason(response: Mapping[str, object], default: str) -> str:
        value = response.get("reason")
        return value.strip() if isinstance(value, str) and value.strip() else default
