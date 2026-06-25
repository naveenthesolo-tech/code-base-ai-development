import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.api.routes import router as api_router
from app.utils.settings import settings
from app.utils.logging_config import setup_logging, logger

setup_logging()

app = FastAPI(
    title="Codebase Chat AI",
    description="Vanilla HTML/CSS/JS frontend + Python FastAPI RAG assistant",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

# Serve vanilla static frontend files directly from /
frontend_path = Path(__file__).resolve().parent.parent.parent / "frontend"

if frontend_path.exists() and frontend_path.is_dir():
    logger.info(f"Serving static frontend files from: {frontend_path}")
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")
else:
    logger.warning(f"Frontend folder not found at {frontend_path}.")

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {str(exc)}"}
    )

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=False)
