"""Standalone Member 4 service; avoids editing the shared application entrypoint."""
from fastapi import FastAPI
from src.member4.api.router import router

app = FastAPI(title="PayLink Member 4 Service", version="1.0.0")
app.include_router(router)

@app.get("/health")
def health():
    return {"status": "ok", "service": "member4"}
