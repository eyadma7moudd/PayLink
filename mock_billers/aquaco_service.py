"""AquaCo SOAP-style XML mock provider."""

import os
import xml.etree.ElementTree as ET

from fastapi import FastAPI, Request, Response

app = FastAPI(title="AquaCo Mock Biller", version="1.0")
SOAP_NAMESPACE = "http://schemas.xmlsoap.org/soap/envelope/"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "provider": "aquaco"}


@app.post("/soap/bills")
async def bills(request: Request) -> Response:
    body = await request.body()
    action, values = _parse_request(body)
    response = _soap_response(action, values)
    return Response(content=response, media_type="text/xml")


def _parse_request(body: bytes) -> tuple[str, dict[str, str]]:
    root = ET.fromstring(body)
    action_element = next(
        (element for element in root.iter() if element.tag.rsplit("}", 1)[-1] in {
            "InquireBill",
            "PayBill",
            "QueryPayment",
        }),
        None,
    )
    if action_element is None:
        return "InquireBill", {}
    values = {
        child.tag.rsplit("}", 1)[-1]: (child.text or "")
        for child in action_element
        if child.tag.rsplit("}", 1)[-1] != "InputValues"
    }
    return action_element.tag.rsplit("}", 1)[-1], values


def _soap_response(action: str, values: dict[str, str]) -> str:
    envelope = ET.Element(f"{{{SOAP_NAMESPACE}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NAMESPACE}}}Body")
    result = ET.SubElement(body, f"{action}Response")
    reference_input = values.get("MeterNumber") or values.get("PaymentReference", "AQ-UNKNOWN")
    ET.SubElement(result, "BillerReference").text = f"AQ-{reference_input}"
    if action == "PayBill" and _refusal_enabled():
        ET.SubElement(result, "Status").text = "REFUSED"
        ET.SubElement(result, "Reason").text = os.getenv(
            "AQUACO_MOCK_REFUSAL_REASON", "AquaCo rejected the payment"
        )
        return ET.tostring(envelope, encoding="unicode")

    ET.SubElement(result, "Status").text = "SUCCESS"
    if action == "InquireBill":
        ET.SubElement(result, "Amount").text = "75.00"
    return ET.tostring(envelope, encoding="unicode")


def _refusal_enabled() -> bool:
    return os.getenv("AQUACO_MOCK_REFUSE_PAYMENTS", "false").lower() in {
        "1",
        "true",
        "yes",
    }
