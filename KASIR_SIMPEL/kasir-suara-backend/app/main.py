import os
import time
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging_config import setup_logging
from app.core.middleware import ObservabilityMiddleware
from app.core.metrics import generate_metrics_response
from app.db.database import engine
from app.db.base_class import Base

setup_logging(service_name="kasir-suara-api")
logger = logging.getLogger("kasir-suara.cleanup")

from app.models import merchant as merchant_model
from app.models import transaction as transaction_model
from app.models import ledger as ledger_model
from app.models import product as product_model
from app.models import report as report_model 

VOICE_UPLOAD_DIR = os.getenv("VOICE_UPLOAD_DIR", "/app/voice_uploads")

async def periodic_audio_cleanup():
    """
    Berjalan di background (event loop) untuk menghapus file audio usang.
    """
    while True:
        try:
            now = time.time()
            cutoff = now - (15 * 60) 
            
            if os.path.exists(VOICE_UPLOAD_DIR):
                for filename in os.listdir(VOICE_UPLOAD_DIR):
                    filepath = os.path.join(VOICE_UPLOAD_DIR, filename)
                    if os.path.isfile(filepath):
                        file_mtime = os.path.getmtime(filepath)
                        if file_mtime < cutoff:
                            os.remove(filepath)
                            logger.info("File audio kadaluarsa dihapus: {}".format(filename))
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error pada Garbage Collector: {}".format(e))
        
        await asyncio.sleep(15 * 60)

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    cleanup_task = asyncio.create_task(periodic_audio_cleanup())
    logger.info("Background Garbage Collector diaktifkan.")
    
    yield 
    
    cleanup_task.cancel()
    logger.info("Mematikan Background Garbage Collector...")


from app.api.v1 import auth, orders, webhooks, admin, merchant, dashboard, wallet, sync, onboarding, health, reports, catalog

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API Minimalis untuk Kasir Suara UMKM",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(ObservabilityMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(orders.router)
app.include_router(webhooks.router)
app.include_router(admin.router)
app.include_router(merchant.router)
app.include_router(dashboard.router)
app.include_router(wallet.router)
app.include_router(sync.router)
app.include_router(onboarding.router)
app.include_router(health.router)
app.include_router(reports.router)
app.include_router(catalog.router)

@app.get("/")
def root_health_check():
    return {"status": "ONLINE", "message": "Kasir Suara API is running."}

@app.get("/metrics")
def metrics():
    body, content_type = generate_metrics_response()
    return Response(content=body, media_type=content_type)
