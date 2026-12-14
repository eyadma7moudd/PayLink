"""Small HTTP transport adapters used by the biller integrations."""

from collections.abc import Mapping

import httpx

from src.integrations.errors import BillerProtocolError, BillerUnavailableError
from src.payments.ports import BillerTimeoutError


class JsonHttpTransport:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client()

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        json: Mapping[str, object],
        timeout: float,
    ) -> Mapping[str, object]:
        try:
            response = self._client.post(
                url, headers=dict(headers), json=dict(json), timeout=timeout
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("Biller request timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailableError(
                f"Biller returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise BillerUnavailableError("Biller request failed") from exc
        except ValueError as exc:
            raise BillerProtocolError("Biller returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise BillerProtocolError("JSON biller response must be an object")
        return payload

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        params: Mapping[str, str],
        timeout: float,
    ) -> Mapping[str, object]:
        try:
            response = self._client.get(
                url, headers=dict(headers), params=dict(params), timeout=timeout
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("Biller request timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailableError(
                f"Biller returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise BillerUnavailableError("Biller request failed") from exc
        except ValueError as exc:
            raise BillerProtocolError("Biller returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise BillerProtocolError("JSON biller response must be an object")
        return payload


class XmlHttpTransport:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client()

    def post_xml(
        self,
        url: str,
        *,
        body: str,
        headers: Mapping[str, str],
        timeout: float,
    ) -> str:
        try:
            response = self._client.post(
                url, headers=dict(headers), content=body, timeout=timeout
            )
            response.raise_for_status()
            return response.text
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("Biller request timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailableError(
                f"Biller returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise BillerUnavailableError("Biller request failed") from exc
