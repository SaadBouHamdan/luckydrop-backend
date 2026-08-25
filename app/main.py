from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import admin, auth, draws, entries, prizes, winners


app = FastAPI(
    title="LuckyDrop API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(prizes.router)
app.include_router(auth.router)
app.include_router(entries.router)
app.include_router(admin.router)
app.include_router(winners.router)
app.include_router(draws.router)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok"}
