from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from src.api.biller_routes import router as billers_router
from src.integrations.errors import BillerIntegrationError

app = FastAPI(
    title="PayLink API",
    description="Digital Wallet and Bill Payment System",
    version="1.0.0",
)


@app.exception_handler(BillerIntegrationError)
async def biller_integration_error_handler(
    request: Request,
    exc: BillerIntegrationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": str(exc), "type": "biller_integration_error"},
    )


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(
    request: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database service is temporarily unavailable",
            "type": "database_unavailable",
        },
    )


@app.get("/health")
def health_check():
    return {"status": "ok"}


app.include_router(billers_router)
