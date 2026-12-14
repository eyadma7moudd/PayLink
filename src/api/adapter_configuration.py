"""Build configured biller adapters without opening a database connection."""

from src.core.config import Settings
from src.integrations.adapters.aquaco import AquaCoAdapter
from src.integrations.adapters.electroco import ElectroCoAdapter
from src.integrations.adapters.topupnet import TopUpNetAdapter
from src.integrations.biller_http_transports import JsonHttpTransport, XmlHttpTransport


def build_biller_adapters(settings: Settings) -> dict:
    """Create adapters from settings; the caller owns their HTTP clients."""

    json_transport = JsonHttpTransport()
    xml_transport = XmlHttpTransport()
    return {
        "ELECTROCO": ElectroCoAdapter(
            base_url=settings.ELECTROCO_BASE_URL,
            api_key=settings.ELECTROCO_API_KEY,
            signing_secret=settings.ELECTROCO_SIGNING_SECRET,
            transport=json_transport,
        ),
        "AQUACO": AquaCoAdapter(
            base_url=settings.AQUACO_BASE_URL,
            transport=xml_transport,
        ),
        "TOPUPNET": TopUpNetAdapter(
            base_url=settings.TOPUPNET_BASE_URL,
            api_key=settings.TOPUPNET_API_KEY,
            callback_base_url=settings.TOPUPNET_CALLBACK_BASE_URL,
            transport=json_transport,
        ),
    }
