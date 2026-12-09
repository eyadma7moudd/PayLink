
from . import get_state
from .base import PaymentStateName


class PaymentStateManager:

    @staticmethod
    def can_transition(
        current_state: PaymentStateName,
        target_state: PaymentStateName,
    ) -> bool:
        state = get_state(current_state)
        return state.can_transition_to(target_state)

    @staticmethod
    def transition(
        current_state: PaymentStateName,
        target_state: PaymentStateName,
    ) -> PaymentStateName:

        if not PaymentStateManager.can_transition(
            current_state,
            target_state,
        ):
            raise ValueError(
                f"Invalid payment transition: "
                f"{current_state.value} -> {target_state.value}"
            )

        return target_state
