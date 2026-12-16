# Strategy Pattern — Fee Calculation

## Problem

PayLink supports different fee calculation rules depending on the biller service (FR-16):

1. **Fixed Fee:** Electricity and water payments have a fixed fee of 2.50 EGP.
2. **Percentage Fee:** Mobile top-ups have a fee of 1.5% of the amount, with a minimum fee of 1 EGP.
3. **Tiered Fee:** Internet payments have a fee of 2 EGP for amounts up to 200 EGP and 4 EGP for amounts above 200 EGP.
4. **Promotional Fee:** When a biller has an active promotion, the service fee becomes zero during the promotion period.

The original implementation had several problems:

- Fee values were hardcoded inside the strategy classes.
- The `parameters` field in the `FeeRule` model was ignored.
- Promotional logic was implemented as an `if` condition instead of an independent strategy.
- All strategies were implemented inside one file (`fee_service.py`).

This made the system difficult to configure, maintain, and extend. Adding another fee calculation method would require modifying the existing fee service.

We needed a design that allows different fee calculation algorithms to be selected dynamically without changing the main fee calculation workflow.

## Before the refactoring

Originally, all strategies were implemented inside `src/services/fee_service.py`.

The strategies used hardcoded values:

```python
class FixedFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        return Decimal("2.50")


class PercentageFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        fee = amount * Decimal("0.015")
        return max(fee, Decimal("1.00"))


class TieredFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        if amount <= Decimal("200.00"):
            return Decimal("2.00")

        return Decimal("4.00")
```

Promotional logic was handled directly inside `calculate_service_fee()`:

```python
active_promotion = db.scalar(
    select(Promotion.id).where(
        Promotion.biller_id == biller_id,
        Promotion.start_date <= calculation_date,
        Promotion.end_date >= calculation_date,
    ).limit(1)
)

if active_promotion is not None:
    return Decimal("0.00")
```

The fee service also selected strategies using a dictionary of already-created strategy objects.

This implementation worked for the existing requirements, but changing fee values required modifying the source code rather than updating the database configuration.

## AI prompt and critique

**Prompt used:**

> Refactor the PayLink fee calculation service to implement the Strategy design pattern. Create a common FeeStrategy interface and separate FixedFeeStrategy, PercentageFeeStrategy, TieredFeeStrategy, and PromotionalFeeStrategy classes. Move the strategies into a dedicated strategies folder. Make the strategies configurable using the parameters field in the FeeRule model instead of hardcoded constants. Preserve the existing fee calculation requirements, including promotional date validation, minimum percentage fees, tiered thresholds, and rounding. Keep calculate_service_fee() as the main entry point.

**What the AI suggested and our critique:**

- **Hardcoded configuration:** The original implementation used constants inside each strategy. We changed the design so each strategy receives its configuration through `FeeRule.parameters`.
- **Promotional logic outside the Strategy Pattern:** Promotional fees were originally calculated using an `if` condition inside `calculate_service_fee()`. We introduced `PromotionalFeeStrategy` as an independent strategy.
- **Poor organization:** All strategies originally lived in `fee_service.py`. We moved them into separate modules under `src/services/fees/strategies/`.
- **Preserving business rules:** We kept promotion date validation in the fee service because promotion validity depends on database records. The service selects the Promotional strategy only when an active promotion exists.
- **Separation of responsibilities:** The strategies calculate fees, while `calculate_service_fee()` retrieves the fee rule, checks promotions, selects the appropriate strategy, and rounds the result.

The final implementation keeps the existing `calculate_service_fee()` interface, so callers such as `biller_routes.py` do not need to change.

## Final design

### 1. FeeStrategy Interface

`FeeStrategy` (`src/services/fees/strategies/base.py`) defines the common interface for all fee calculation strategies.

```python
from abc import ABC, abstractmethod
from decimal import Decimal


class FeeStrategy(ABC):
    """Base interface for all fee calculation strategies."""

    def __init__(self, parameters: dict):
        self.parameters = parameters

    @abstractmethod
    def calculate(self, amount: Decimal) -> Decimal:
        """Calculate the service fee."""
        raise NotImplementedError
```

Every concrete strategy inherits from `FeeStrategy` and implements `calculate()`.

### 2. Concrete Strategies

Each strategy receives its configuration through the `parameters` dictionary.

**FixedFeeStrategy** (`fixed.py`):

```python
class FixedFeeStrategy(FeeStrategy):
    def calculate(self, amount: Decimal) -> Decimal:
        fee = self.parameters.get("fee")

        if fee is None:
            raise ValueError("Fixed fee parameter 'fee' is required.")

        return Decimal(str(fee))
```

Example configuration:

```json
{
    "fee": "2.50"
}
```

**PercentageFeeStrategy** (`percentage.py`):

```python
class PercentageFeeStrategy(FeeStrategy):
    def calculate(self, amount: Decimal) -> Decimal:
        rate = self.parameters.get("rate")
        minimum = self.parameters.get("minimum")

        if rate is None or minimum is None:
            raise ValueError(
                "Percentage fee requires 'rate' and 'minimum' parameters."
            )

        fee = amount * Decimal(str(rate))
        return max(fee, Decimal(str(minimum)))
```

Example configuration:

```json
{
    "rate": "0.015",
    "minimum": "1.00"
}
```

**TieredFeeStrategy** (`tiered.py`):

```python
class TieredFeeStrategy(FeeStrategy):
    def calculate(self, amount: Decimal) -> Decimal:
        threshold = self.parameters.get("threshold")
        lower_fee = self.parameters.get("lower_fee")
        upper_fee = self.parameters.get("upper_fee")

        if threshold is None or lower_fee is None or upper_fee is None:
            raise ValueError(
                "Tiered fee requires 'threshold', 'lower_fee', "
                "and 'upper_fee' parameters."
            )

        if amount <= Decimal(str(threshold)):
            return Decimal(str(lower_fee))

        return Decimal(str(upper_fee))
```

Example configuration:

```json
{
    "threshold": "200",
    "lower_fee": "2.00",
    "upper_fee": "4.00"
}
```

**PromotionalFeeStrategy** (`promotional.py`):

```python
class PromotionalFeeStrategy(FeeStrategy):
    def calculate(self, amount: Decimal) -> Decimal:
        is_active = self.parameters.get("active", False)

        if not isinstance(is_active, bool):
            raise TypeError("'active' must be a boolean.")

        if is_active:
            return Decimal("0.00")

        raise ValueError("No active promotion is available.")
```

The fee service checks the promotion's start and end dates in the database. If the promotion is active, it selects this strategy and passes `{"active": True}`.

### 3. Fee Calculation Service

`calculate_service_fee()` remains the main entry point.

Its responsibilities are:

1. Determine the calculation date.
2. Check whether the biller has an active promotion.
3. If a promotion exists, select `PromotionalFeeStrategy`.
4. Otherwise, retrieve the biller's fee rule.
5. Select the appropriate strategy based on `strategy_type`.
6. Pass the rule's `parameters` to the selected strategy.
7. Calculate and round the fee to two decimal places.

The strategy selection is implemented using a dictionary of strategy classes:

```python
strategies = {
    "FIXED": FixedFeeStrategy,
    "PERCENTAGE": PercentageFeeStrategy,
    "TIERED": TieredFeeStrategy,
}

strategy_class = strategies.get(fee_rule.strategy_type)

if strategy_class is None:
    raise ValueError(
        f"Unknown fee strategy: {fee_rule.strategy_type}"
    )

strategy = strategy_class(fee_rule.parameters)
return round_fee(strategy.calculate(amount))
```

This allows the fee service to select the appropriate algorithm without knowing the