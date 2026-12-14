# Biller Integration Interface Agreement

This document defines the boundaries for the Biller Catalog and Biller
Integration modules. It is intentionally independent of database repositories
and mock-biller implementations.

## Internal conventions

- Internal money values use `Decimal` in EGP.
- Payment Processing continues to use `BillerGateway` from
  `src/payments/ports.py`.
- Adapters normalize external responses into `BillerResult`.
- A normal biller refusal is a `BillerResult` with status `REFUSED`.
- A transport timeout raises `BillerTimeoutError`, which already belongs to
  the payment-facing contract.
- The biller integration module does not change payment states or wallet balances.
- The catalog `BillerView.base_url` is the runtime endpoint source of truth.
  Environment configuration supplies credentials and default adapter clients;
  the Factory applies the stored catalog URL when resolving an adapter.

## Catalog views

`BillerView` contains the stable biller code, protocol, base URL, and active
flag. `BillerServiceView` contains required input field names and amount
limits. Customers should only receive active billers and active services.

## Adapter contract

Every adapter supports:

```text
inquire(InquiryRequest) -> InquiryResult
pay(BillerPayRequest) -> BillerResult
query_status(service_id, reference) -> BillerResult
```

The adapter hides REST/JSON, XML, callback, field-name, and unit-conversion
details from Payment Processing.

## Factory contract

The Factory selects an adapter using a stable biller code such as
`ELECTROCO`, `AQUACO`, or `TOPUPNET`. Display names are not selection keys.

## TopUpNet callback contract

The callback contains a provider callback ID, PayLink payment reference,
status, optional biller reference, and an optional failure reason. Duplicate
callbacks must be safe to acknowledge and must not cause a second payment
state transition.

## ElectroCo v2 boundary

ElectroCo v2 field names, piaster conversion, and request signing remain
inside the ElectroCo adapter and its mock server. The common adapter contract
and Payment Processing must remain unchanged.
