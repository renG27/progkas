from fastapi import APIRouter, Response
from sqlalchemy import text

from app.db.database import SessionLocal
from app.core.redis_client import redis_client

router = APIRouter(tags=["Observability"])


@router.get("/health")
def liveness():
    """
    Liveness probe: 'apakah proses ini masih hidup & bisa jawab HTTP'.
    SENGAJA tidak cek dependency eksternal (DB/Redis) -- kalau DB lagi
    hiccup sebentar, kita TIDAK mau orkestrator langsung bunuh & restart
    container backend (itu tugas readiness probe, bukan liveness).
    """
    return {"status": "alive"}


@router.get("/health/ready")
def readiness(response: Response):
    """
    Readiness probe: 'apakah instance ini siap menerima trafik nyata'.
    Dipakai orkestrator (Docker Swarm/Kubernetes) untuk memutuskan boleh
    tidaknya load balancer mengarahkan trafik ke instance ini -- kalau
    DB atau Redis putus, instance ditandai NOT READY (dikeluarkan dari
    rotasi) sampai pulih, TANPA di-restart paksa seperti liveness gagal.
    """
    checks = {"database": False, "redis": False}

    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        checks["database"] = True
    except Exception:
        pass

    try:
        redis_client.ping()
        checks["redis"] = True
    except Exception:
        pass

    all_ok = all(checks.values())
    response.status_code = 200 if all_ok else 503
    return {"status": "ready" if all_ok else "not_ready", "checks": checks}
