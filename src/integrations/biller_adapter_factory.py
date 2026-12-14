"""Concrete adapter registry for the supported billers."""

from collections.abc import Mapping

from src.billers.contracts import BillerView
from src.integrations.adapters.base import BillerAdapter
from src.integrations.factory import BillerAdapterFactory


class DefaultBillerAdapterFactory(BillerAdapterFactory):
    """Resolve adapters by stable biller code, never by display name."""

    def __init__(self, adapters: Mapping[str, BillerAdapter]) -> None:
        self._adapters = {
            code.strip().upper(): adapter for code, adapter in adapters.items()
        }

    def get_adapter(self, biller: BillerView) -> BillerAdapter:
        return self._adapters[biller.code.strip().upper()]
