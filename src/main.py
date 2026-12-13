from fastapi import FastAPI

from src.api.biller_routes import router as billers_router

app = FastAPI(
    title="PayLink API",
    description="Digital Wallet and Bill Payment System",
    version="1.0.0",
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


app.include_router(billers_router)
