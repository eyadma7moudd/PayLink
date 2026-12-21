from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.api.dependencies import require_admin
from src.db.session import get_db
from src.models.biller import Biller
from src.models.fee_rule import FeeRule
from src.models.promotion import Promotion
from src.models.user import User
from src.schemas.fee_rule import (
    FeeRuleCreateRequest,
    FeeRuleResponse,
    FeeRuleUpdateRequest,
    PromotionCreateRequest,
    PromotionResponse,
)
from src.services.fees.strategies import (
    FixedFeeStrategy,
    PercentageFeeStrategy,
    TieredFeeStrategy,
)

router = APIRouter(prefix="/fees/rules", tags=["Fee Rules"])
promotions_router = APIRouter(prefix="/fees/promotions", tags=["Fee Promotions"])

STRATEGIES = {
    "FIXED": FixedFeeStrategy,
    "PERCENTAGE": PercentageFeeStrategy,
    "TIERED": TieredFeeStrategy,
}


def validate_fee_parameters(strategy_type: str, parameters: dict) -> None:
    """Validate the configuration required by a fee strategy."""

    strategy_class = STRATEGIES.get(strategy_type)

    if strategy_class is None:
        raise ValueError("Unsupported fee strategy.")

    try:
        strategy = strategy_class(parameters)
        strategy.calculate(Decimal("1.00"))

    except (ValueError, TypeError, InvalidOperation) as exc:
        raise ValueError(str(exc)) from exc


@router.get("", response_model=list[FeeRuleResponse])
def list_fee_rules(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    return db.scalars(
        select(FeeRule).order_by(FeeRule.updated_at.desc())
    ).all()


@router.post(
    "",
    response_model=FeeRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_fee_rule(
    request: FeeRuleCreateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    biller = db.get(Biller, request.biller_id)

    if biller is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Biller not found.",
        )

    existing_rule = db.scalar(
        select(FeeRule).where(
            FeeRule.biller_id == request.biller_id
        )
    )

    if existing_rule is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A fee rule already exists for this biller.",
        )

    try:
        validate_fee_parameters(
            request.strategy_type,
            request.parameters,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    fee_rule = FeeRule(
        biller_id=request.biller_id,
        strategy_type=request.strategy_type,
        parameters=request.parameters,
        updated_at=datetime.now(UTC),
    )

    db.add(fee_rule)

    try:
        db.commit()
        db.refresh(fee_rule)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create fee rule. Check the biller configuration.",
        ) from exc

    return fee_rule


@router.get("/{fee_rule_id}", response_model=FeeRuleResponse)
def get_fee_rule(
    fee_rule_id: UUID,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    fee_rule = db.get(FeeRule, fee_rule_id)

    if fee_rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fee rule not found.",
        )

    return fee_rule


@router.put("/{fee_rule_id}", response_model=FeeRuleResponse)
def update_fee_rule(
    fee_rule_id: UUID,
    request: FeeRuleUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    fee_rule = db.get(FeeRule, fee_rule_id)

    if fee_rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fee rule not found.",
        )

    try:
        validate_fee_parameters(
            request.strategy_type,
            request.parameters,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    fee_rule.strategy_type = request.strategy_type
    fee_rule.parameters = request.parameters
    fee_rule.updated_at = datetime.now(UTC)

    try:
        db.commit()
        db.refresh(fee_rule)
    except Exception:
        db.rollback()
        raise

    return fee_rule


@router.delete(
    "/{fee_rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_fee_rule(
    fee_rule_id: UUID,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    fee_rule = db.get(FeeRule, fee_rule_id)

    if fee_rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fee rule not found.",
        )

    db.delete(fee_rule)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


@promotions_router.get("", response_model=list[PromotionResponse])
def list_promotions(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    return db.scalars(
        select(Promotion).order_by(Promotion.start_date.desc())
    ).all()


@promotions_router.post(
    "",
    response_model=PromotionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_promotion(
    request: PromotionCreateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    biller = db.get(Biller, request.biller_id)
    if biller is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Biller not found.",
        )

    promotion = Promotion(
        biller_id=request.biller_id,
        start_date=request.start_date,
        end_date=request.end_date,
    )
    db.add(promotion)
    try:
        db.commit()
        db.refresh(promotion)
    except Exception:
        db.rollback()
        raise
    return promotion


@promotions_router.delete(
    "/{promotion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_promotion(
    promotion_id: UUID,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    promotion = db.get(Promotion, promotion_id)
    if promotion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Promotion not found.",
        )

    db.delete(promotion)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise