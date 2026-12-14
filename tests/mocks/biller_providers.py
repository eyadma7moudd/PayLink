"""Dependency-free mock transports for the biller adapters."""

from collections.abc import Mapping
from urllib.parse import urlsplit


class JsonBillerProviderMock:
    """Route-based JSON transport implementing the adapter transport contract."""

    def __init__(self, responses: Mapping[tuple[str, str], Mapping[str, object]]):
        self._responses = dict(responses)
        self.calls: list[tuple[str, str, Mapping[str, object]]] = []

    def post(self, url, *, headers, json, timeout):
        return self._respond("POST", url, json)

    def get(self, url, *, headers, params, timeout):
        return self._respond("GET", url, params)

    def _respond(self, method, url, payload):
        path = urlsplit(url).path
        self.calls.append((method, path, payload))
        response = self._responses.get((method, path))
        if response is None:
            raise AssertionError(f"No mock response configured for {method} {path}")
        return dict(response)


class XmlBillerProviderMock:
    """Route-based XML transport implementing the AquaCo transport contract."""

    def __init__(self, responses: Mapping[str, str]):
        self._responses = dict(responses)
        self.calls: list[tuple[str, str]] = []

    def post_xml(self, url, *, body, headers, timeout):
        path = urlsplit(url).path
        self.calls.append((path, body))
        response = self._responses.get(path)
        if response is None:
            raise AssertionError(f"No mock response configured for POST {path}")
        return response
