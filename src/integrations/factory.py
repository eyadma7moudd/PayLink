from typing import Protocol

from src.billers.contracts import BillerView
from src.integrations.adapters.base import BillerAdapter
from src.integrations.errors import UnsupportedBillerError


class BillerAdapterFactory(Protocol):
    def get_adapter(self, biller: BillerView) -> BillerAdapter:
        ...


def require_supported_adapter(
    factory: BillerAdapterFactory,
    biller: BillerView,
) -> BillerAdapter:
    """Resolve an adapter and normalize missing registrations to one error."""
    try:
        adapter = factory.get_adapter(biller)
    except KeyError as exc:
        raise UnsupportedBillerError(biller.code) from exc

    if adapter is None:
        raise UnsupportedBillerError(biller.code)
    return adapter
