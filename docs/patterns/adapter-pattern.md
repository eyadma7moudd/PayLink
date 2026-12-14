# Adapter Pattern — Biller Integrations

## Problem

ElectroCo uses REST/JSON and signed piaster amounts, AquaCo uses SOAP-style
XML, and TopUpNet uses REST/JSON with asynchronous results. Payment Processing
must not know these provider-specific protocols, field names, units, or error
formats.

## Before the refactoring

Without an adapter boundary, payment code would need provider conditionals for
requests, response parsing, amount conversion, timeout handling, and callback
status mapping. Adding a provider would then modify an existing payment flow
and increase the risk of changing another biller accidentally.

## Final design

`BillerAdapter` defines the common operations:

```text
inquire(InquiryRequest) -> InquiryResult
pay(BillerPayRequest) -> BillerResult
query_status(service_id, reference) -> BillerResult
supports(service) -> bool
```

The concrete adapters hide provider details:

- `ElectroCoAdapter` signs requests, maps v2 field names, and converts EGP to
  piasters.
- `AquaCoAdapter` serializes and parses SOAP-style XML.
- `TopUpNetAdapter` maps asynchronous acceptance and final callback statuses.

Each adapter receives a transport through dependency injection, so protocol
behavior can be tested against test doubles or the runnable mock services.

## AI prompt and critique

The genuine Phase 2 prompt was recorded in `docs/prompt-log.md` on 14/12/2026:

> Implement three standalone FastAPI mock biller services matching the existing
> ElectroCo v2, AquaCo SOAP-style XML, and TopUpNet asynchronous adapter
> contracts. Include health endpoints and contract tests without changing
> payment modules.

The resulting design was reviewed for three risks: leaking provider fields into
payment code, converting monetary units in the wrong layer, and treating a
timeout as a definitive refusal. The first AquaCo integration run exposed an
invalid unbound SOAP namespace; that was corrected before acceptance. The final
implementation keeps provider details inside the adapters and preserves the
existing payment-facing contract.

## Folder mapping

- Interface: `src/integrations/adapters/base.py`
- ElectroCo: `src/integrations/adapters/electroco.py`
- AquaCo: `src/integrations/adapters/aquaco.py`
- TopUpNet: `src/integrations/adapters/topupnet.py`
- Shared transport wrappers: `src/integrations/biller_http_transports.py`
- Adapter tests: `tests/test_electroco_adapter.py`, `tests/test_aquaco_adapter.py`,
  `tests/test_topupnet.py`, and `tests/test_mock_biller_integration.py`
