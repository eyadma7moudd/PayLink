from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.api.dependencies import require_admin
from src.db.session import get_db
from src.models.user import User
from src.schemas.agent import CreateAgentRequest
from src.services.agent_service import create_agent

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_agent_endpoint(
    data: CreateAgentRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    try:
        agent = create_agent(db, data)
        db.commit()

        return {
            "message": "Agent created successfully.",
            "agent": {
                "id": str(agent.id),
                "full_name": agent.full_name,
                "phone_number": agent.phone_number,
                "email": agent.email,
                "role": agent.role,
                "status": agent.status,
            },
        }

    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    except Exception:
        db.rollback()
        raise