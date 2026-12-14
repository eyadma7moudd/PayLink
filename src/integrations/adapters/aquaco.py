"""AquaCo SOAP-style XML adapter.

The transport is injected so SOAP/XML exchanges can be tested without a live
provider. XML parsing and AquaCo-specific field mapping remain inside this
adapter.
"""

import xml.etree.ElementTree as ET
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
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

SOAP_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"
ET.register_namespace("soap", SOAP_NAMESPACE)


class AquaCoTransport(Protocol):
    def post_xml(
        self,
        url: str,
        *,
        body: str,
        headers: Mapping[str, str],
        timeout: float,
    ) -> str | bytes:
        ...


class AquaCoAdapter(BillerAdapter):
    def __init__(
        self,
        base_url: str,
        transport: AquaCoTransport,
        timeout_seconds: float = 10.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._timeout_seconds = timeout_seconds

    def with_base_url(self, base_url: str) -> "AquaCoAdapter":
        return AquaCoAdapter(
            base_url=base_url,
            transport=self._transport,
            timeout_seconds=self._timeout_seconds,
        )

    def inquire(self, request: InquiryRequest) -> InquiryResult:
        meter_number = request.input_values.get("meter_number", "").strip()
        if not meter_number:
            raise BillerValidationError("meter_number is required")

        body = self._envelope(
            "InquireBill",
            {
                "ServiceCode": request.service.code,
                "MeterNumber": meter_number,
            },
        )
        response = self._post("/soap/bills", body, "InquireBill")
        status = self._text(response, "Status").upper()
        if status not in {"SUCCESS", "CONFIRMED"}:
            raise BillerValidationError(
                self._optional_text(response, "Reason") or "Inquiry refused"
            )

        reference = self._required_text(response, "BillerReference")
        amount = self._decimal(response, "Amount")
        return InquiryResult(
            biller_reference=reference,
            bill_amount=amount,
            input_values=dict(request.input_values),
        )

    def pay(self, request: BillerPayRequest) -> BillerResult:
        body = self._envelope(
            "PayBill",
            {
                "PaymentReference": request.reference,
                "BillerServiceId": str(request.biller_service_id),
                "Amount": format(request.amount, "f"),
                "InputValues": self._input_values_xml(request.input_values),
            },
        )
        response = self._post("/soap/bills", body, "PayBill")
        return self._to_result(response)

    def query_status(self, biller_service_id: UUID, reference: str) -> BillerResult:
        body = self._envelope(
            "QueryPayment",
            {
                "BillerServiceId": str(biller_service_id),
                "PaymentReference": reference,
            },
        )
        response = self._post("/soap/bills", body, "QueryPayment")
        return self._to_result(response)

    def supports(self, service) -> bool:
        return service.service_type.upper() == "WATER"

    def _post(self, path: str, body: str, action: str) -> ET.Element:
        try:
            raw_response = self._transport.post_xml(
                f"{self._base_url}{path}",
                body=body,
                headers={
                    "Content-Type": "text/xml; charset=utf-8",
                    "SOAPAction": action,
                },
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise BillerTimeoutError("AquaCo request timed out") from exc
        except OSError as exc:
            raise BillerUnavailableError("AquaCo is unavailable") from exc

        try:
            return ET.fromstring(raw_response)
        except ET.ParseError as exc:
            raise BillerProtocolError("AquaCo returned invalid XML") from exc

    @staticmethod
    def _envelope(action: str, fields: Mapping[str, object]) -> str:
        envelope = ET.Element(f"{{{SOAP_NAMESPACE}}}Envelope")
        body = ET.SubElement(envelope, f"{{{SOAP_NAMESPACE}}}Body")
        request = ET.SubElement(body, action)
        for key, value in fields.items():
            if isinstance(value, ET.Element):
                request.append(value)
            else:
                ET.SubElement(request, key).text = str(value)
        return ET.tostring(envelope, encoding="unicode")

    @staticmethod
    def _input_values_xml(input_values: Mapping[str, str]) -> ET.Element:
        container = ET.Element("InputValues")
        for key, value in sorted(input_values.items()):
            field = ET.SubElement(container, "Field")
            ET.SubElement(field, "Name").text = key
            ET.SubElement(field, "Value").text = value
        return container

    @classmethod
    def _to_result(cls, root: ET.Element) -> BillerResult:
        status = cls._text(root, "Status").upper()
        reference = cls._optional_text(root, "BillerReference")
        if status in {"SUCCESS", "CONFIRMED", "PAID"}:
            return BillerResult(BillerStatus.CONFIRMED, reference)
        if status in {"FAILED", "REFUSED", "REJECTED"}:
            return BillerResult(
                BillerStatus.REFUSED,
                reference,
                cls._optional_text(root, "Reason") or "AquaCo refused the payment",
            )
        raise BillerProtocolError(f"Unknown AquaCo status: {status}")

    @staticmethod
    def _text(root: ET.Element, tag: str) -> str:
        value = AquaCoAdapter._optional_text(root, tag)
        if value is None:
            raise BillerProtocolError(f"AquaCo response has no {tag}")
        return value

    @staticmethod
    def _optional_text(root: ET.Element, tag: str) -> str | None:
        for element in root.iter():
            if element.tag.rsplit("}", 1)[-1] == tag:
                value = (element.text or "").strip()
                return value or None
        return None

    @staticmethod
    def _required_text(root: ET.Element, tag: str) -> str:
        value = AquaCoAdapter._optional_text(root, tag)
        if value is None:
            raise BillerProtocolError(f"AquaCo response has no {tag}")
        return value

    @staticmethod
    def _decimal(root: ET.Element, tag: str) -> Decimal:
        value = AquaCoAdapter._required_text(root, tag)
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise BillerProtocolError(f"AquaCo response has invalid {tag}") from exc
        if amount < Decimal(0):
            raise BillerProtocolError(f"AquaCo response has negative {tag}")
        return amount
