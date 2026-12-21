from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from swagger_ui_bundle import swagger_ui_path

from src.account_controls.router import router as account_controls_router
from src.api.agents import router as agents_router
from src.api.auth import router as auth_router
from src.api.biller_routes import get_callback_service
from src.api.biller_routes import router as billers_router
from src.api.commissions import router as commissions_router
from src.api.fees import promotions_router
from src.api.fees import router as fees_router
from src.api.verification import router as verification_router
from src.api.wallet import router as wallet_router
from src.audit.router import router as audit_router
from src.configuration.router import router as configuration_router
from src.db.session import engine
from src.integrations.errors import BillerIntegrationError
from src.notifications.router import router as notifications_router
from src.payments.dependencies import get_topupnet_callback_service
from src.payments.errors import register_exception_handlers
from src.payments.router import router as payments_router
from src.reconciliation.router import router as reconciliation_router

app = FastAPI(
    title="PayLink API",
    description="Digital Wallet and Bill Payment System",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
)

app.openapi_version = "3.0.3"

app.mount(
    "/static",
    StaticFiles(directory=str(swagger_ui_path)),
    name="static",
)

_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount(
        "/ui",
        StaticFiles(directory=str(_FRONTEND_DIR), html=True),
        name="ui",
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
@app.get("/docs", include_in_schema=False)
def custom_swagger_ui():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui.css",
    )


app.include_router(payments_router)
register_exception_handlers(app)


@app.get("/health")
def health_check():
    """Check whether the application process is running."""
    return {"status": "ok"}


@app.get("/health/ready")
def readiness_check():
    """Check whether the application and database are ready."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected",
        }

    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "database": "disconnected",
            },
        )


app.include_router(billers_router)
app.dependency_overrides[get_callback_service] = get_topupnet_callback_service
app.include_router(auth_router)
app.include_router(verification_router)
app.include_router(wallet_router)
app.include_router(fees_router)
app.include_router(promotions_router)
app.include_router(commissions_router)
app.include_router(agents_router)
app.include_router(notifications_router)
app.include_router(account_controls_router)
app.include_router(configuration_router)
app.include_router(audit_router)
app.include_router(reconciliation_router)
