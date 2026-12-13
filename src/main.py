from fastapi import FastAPI

from src.payments.errors import register_exception_handlers
from src.payments.router import router as payments_router

app = FastAPI(
    title="PayLink API",
    description="Digital Wallet and Bill Payment System",
    version="1.0.0",
)

app.include_router(payments_router)
register_exception_handlers(app)

@app.get("/health")
def health_check():
    return {"status": "ok"}
