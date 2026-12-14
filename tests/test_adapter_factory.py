from uuid import uuid4

import pytest

from src.billers.contracts import BillerProtocol, BillerView
from src.integrations.biller_adapter_factory import DefaultBillerAdapterFactory
from src.integrations.errors import UnsupportedBillerError
from src.integrations.factory import require_supported_adapter


class FakeAdapter:
    pass


class ConfigurableFakeAdapter:
    def __init__(self, base_url=None):
        self.base_url = base_url

    def with_base_url(self, base_url):
        return ConfigurableFakeAdapter(base_url)


def make_biller(code, name="Different display name"):
    return BillerView(
        id=uuid4(),
        code=code,
        name=name,
        protocol=BillerProtocol.REST_JSON,
        base_url="https://example.test",
        is_active=True,
    )


def test_factory_selects_adapter_by_stable_code():
    electro = FakeAdapter()
    aqua = FakeAdapter()
    factory = DefaultBillerAdapterFactory(
        {"ELECTROCO": electro, "AQUACO": aqua}
    )

    assert factory.get_adapter(make_biller("electroco")) is electro
    assert factory.get_adapter(make_biller("AQUACO", "ElectroCo")) is aqua


def test_unknown_code_is_normalized_to_supported_biller_error():
    factory = DefaultBillerAdapterFactory({})

    with pytest.raises(UnsupportedBillerError):
        require_supported_adapter(factory, make_biller("UNKNOWN"))


def test_hard_case_8_new_biller_needs_only_a_registry_entry():
    electro = FakeAdapter()
    aqua = FakeAdapter()
    topupnet = FakeAdapter()
    new_biller = FakeAdapter()
    factory = DefaultBillerAdapterFactory(
        {
            "ELECTROCO": electro,
            "AQUACO": aqua,
            "TOPUPNET": topupnet,
            "NEWCO": new_biller,
        }
    )

    assert require_supported_adapter(factory, make_biller("NEWCO")) is new_biller
    assert factory.get_adapter(make_biller("ELECTROCO")) is electro
    assert factory.get_adapter(make_biller("AQUACO")) is aqua
    assert factory.get_adapter(make_biller("TOPUPNET")) is topupnet


def test_factory_uses_database_biller_base_url():
    factory = DefaultBillerAdapterFactory(
        {"ELECTROCO": ConfigurableFakeAdapter("https://env.example")}
    )

    adapter = factory.get_adapter(make_biller("ELECTROCO"))

    assert adapter.base_url == "https://example.test"
