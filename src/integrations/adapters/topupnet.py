"""TopUpNet asynchronous REST/JSON adapter."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Protocol
from urllib.parse import urljoin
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


class TopUpNetTransport(Protocol):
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


class TopUpNetAdapter(BillerAdapter):
    def __init__(
        self,
        base_url: str,
        api_key: str,
        transport: TopUpNetTransport,
        callback_base_url: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._transport = transport
        self._callback_base_url = callback_base_url
        self._timeout_seconds = timeout_seconds

    def with_base_url(self, base_url: str) -> "TopUpNetAdapter":
        return TopUpNetAdapter(
            base_url=base_url,
            api_key=self._api_key,
            transport=self._transport,
            timeout_seconds=self._timeout_seconds,
        )

    def inquire(self, request: InquiryRequest) -> InquiryResult:
        phone_number = request.input_values.get("phone_number", "").strip()
        if not phone_number:
            raise BillerValidationError("phone_number is required")

        response = self._post(
            "/v1/topups/inquiry",
            {
                "serviceCode": request.service.code,
                "phoneNumber": phone_number,
            },
        )
        if self._status(response) not in {"SUCCESS", "CONFIRMED"}:
            raise BillerValidationError(
                self._reason(response, "TopUpNet inquiry refused")
            )

        return InquiryResult(
            biller_reference=self._required_string(response, "billerReference"),
            bill_amount=self._decimal(response, "amount"),
            input_values=dict(request.input_values),
        )

    def pay(self, request: BillerPayRequest) -> BillerResult:
        response = self._post(
            "/v1/topups",
            {
                "paymentReference": request.reference,
                "serviceId": str(request.biller_service_id),
                "amount": str(request.amount),
                "inputValues": request.input_values,
                "callbackUrl": self._callback_url(),
            },
        )
        return self._to_result(response)

    def query_status(self, biller_service_id: UUID, reference: str) -> BillerResult:
        response = self._get(
            "/v1/topups/status",
            {
                "serviceId": str(biller_service_id),
                "paymentReference": reference,
            },
        )
        return self._to_result(response)

    def supports(self, service) -> bool:
        return service.service_type.upper() in {"MOBILE_TOPUP", "TOPUP"}

    def _post(self, path: str, payload: Mapping[str, object]) -> Mapping[str, object]:
        try:
            return self._transport.post(
                f"{self._base_url}{path}",
                headers=self._headers(),
                json=payload,
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise BillerTimeoutError("TopUpNet request timed out") from exc
        except OSError as exc:
            raise BillerUnavailableError("TopUpNet is unavailable") from exc

    def _get(
        self,
        path: str,
        params: Mapping[str, str],
    ) -> Mapping[str, object]:
        try:
            return self._transport.get(
                f"{self._base_url}{path}",
                headers=self._headers(),
                params=params,
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise BillerTimeoutError("TopUpNet request timed out") from exc
        except OSError as exc:
            raise BillerUnavailableError("TopUpNet is unavailable") from exc

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        if self._api_key.strip():
            headers["Authorization"] = f"Bearer {self._api_key}"

        return headers

    def _callback_url(self) -> str:
        path = "/integrations/topupnet/callback"
        if not self._callback_base_url:
            return path
        return urljoin(f"{self._callback_base_url.rstrip('/')}/", path.lstrip('/'))

    @classmethod
    def _to_result(cls, response: Mapping[str, object]) -> BillerResult:
        status = cls._status(response)
        reference = response.get("billerReference")
        if reference is not None and not isinstance(reference, str):
            raise BillerProtocolError("Invalid TopUpNet biller reference")

        if status in {"ACCEPTED", "PENDING"}:
            return BillerResult(BillerStatus.ACCEPTED, reference)
        if status in {"SUCCESS", "CONFIRMED", "PAID"}:
            return BillerResult(BillerStatus.CONFIRMED, reference)
        if status in {"FAILED", "REFUSED", "REJECTED"}:
            return BillerResult(
                BillerStatus.REFUSED,
                reference,
                cls._reason(response, "TopUpNet refused the top-up"),
            )
        raise BillerProtocolError(f"Unknown TopUpNet status: {status}")

    @staticmethod
    def _status(response: Mapping[str, object]) -> str:
        value = response.get("status")
        if not isinstance(value, str) or not value.strip():
            raise BillerProtocolError("TopUpNet response has no status")
        return value.upper()

    @staticmethod
    def _required_string(response: Mapping[str, object], key: str) -> str:
        value = response.get(key)
        if not isinstance(value, str) or not value.strip():
            raise BillerProtocolError(f"TopUpNet response has no {key}")
        return value

    @staticmethod
    def _decimal(response: Mapping[str, object], key: str) -> Decimal:
        value = response.get(key)
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise BillerProtocolError(f"TopUpNet response has invalid {key}") from exc
        if amount < Decimal(0):
            raise BillerProtocolError(f"TopUpNet response has negative {key}")
        return amount

    @staticmethod
    def _reason(response: Mapping[str, object], default: str) -> str:
        value = response.get("reason")
        return value.strip() if isinstance(value, str) and value.strip() else default
