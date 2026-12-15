# Factory Pattern — Biller Adapter Selection

## Problem

The catalog stores a stable biller code, while each provider needs a different
adapter. Callers should not construct adapters or select them using display
names. Provider selection must also be normalized so unsupported billers return
one domain error.

## Before the refactoring

Without a factory, every caller would contain a growing `if`/`elif` chain such
as `if code == "ELECTROCO"`. Those chains would be duplicated across inquiry,
payment, and status flows, and a new provider would require edits in multiple
modules.

## Final design

`DefaultBillerAdapterFactory` receives an adapter registry once, normalizes
registry keys and incoming biller codes to uppercase, and returns the matching
adapter. `require_supported_adapter` converts a missing registry entry into
`UnsupportedBillerError`.

Adding a provider therefore consists of creating its adapter and registering
its stable code in the integration configuration. Existing adapters and
Payment Processing remain unchanged; hard case #8 verifies this behavior.

## AI prompt and critique

The genuine Phase 2 prompt was recorded in `docs/prompt-log.md` on 14/12/2026:

> Add an automated test for hard case #8 showing that a new biller can be
> supported by registering a new adapter under its stable code, while existing
> adapters and payment-facing modules remain unchanged.

The final review rejected display-name selection because names are editable
catalog data. It also rejected allowing a raw `KeyError` to escape through the
API; unsupported providers are normalized to `UnsupportedBillerError` at the
integration boundary. The test demonstrates the registry seam, while the
runtime factory additionally applies the biller URL stored in the catalog.

## Folder mapping

- Factory protocol and error normalization: `src/integrations/factory.py`
- Concrete registry: `src/integrations/biller_adapter_factory.py`
- Adapter configuration: `src/api/adapter_configuration.py`
- Factory tests: `tests/test_adapter_factory.py`
- Extensibility test: `test_hard_case_8_new_biller_needs_only_a_registry_entry`
