# ElectroCo API v2 Change List

## ElectroCo-specific files

These files contain ElectroCo v2 behavior or its container definition:

- `src/integrations/adapters/electroco.py` — v2 REST/JSON field mapping,
  request signing, piaster conversion, status normalization, and error handling.
- `tests/test_electroco_adapter.py` — adapter contract and conversion/signing
  tests.
- `mock_billers/electroco_service.py` — ElectroCo v2 mock endpoints.
- `Dockerfile.electroco` — ElectroCo mock image and health check.

## Shared configuration and integration tests

These files are shared because they register or verify more than one biller;
they contain ElectroCo entries but are not ElectroCo-only modules:

- `src/api/adapter_configuration.py` — registers the ElectroCo adapter from
  environment settings.
- `.env.example` — documents `ELECTROCO_BASE_URL`, `ELECTROCO_API_KEY`, and
  `ELECTROCO_SIGNING_SECRET`.
- `tests/test_mock_biller_services.py` — mock-service contract checks for all
  providers.
- `tests/test_mock_biller_integration.py` — adapter-to-mock integration checks
  for all providers.

## Isolation statement

ElectroCo v2 does not require changes to `src/payments/`, wallet/ledger
services, or the common `BillerGateway` contract. The adapter continues to
return the existing `InquiryResult` and `BillerResult` types.

For the final evidence, make the ElectroCo v2 implementation a dedicated
commit and run `git show --name-only --format='' <commit>`; the output of that
command is the authoritative changed-file list. This working tree also
contains unrelated Member 3 changes, so its complete diff must not be used as
the ElectroCo-only evidence.
