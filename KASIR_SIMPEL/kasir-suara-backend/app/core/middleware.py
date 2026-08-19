import time
import logging
import re
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.metrics import http_requests_total, http_request_duration_seconds

access_logger = logging.getLogger("kasir-suara.access")

# Normalisasi path dinamis (mis. /orders/<uuid>/complete) jadi satu
# label ("/orders/{id}/complete") supaya kardinalitas metrik Prometheus
# tidak meledak seiring bertambahnya jumlah transaksi/merchant.
_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def _normalize_path(path: str) -> str:
    return _UUID_RE.sub("{id}", path)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = None
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.time() - start
            path_label = _normalize_path(request.url.path)

            http_requests_total.labels(
                method=request.method, path=path_label, status_code=str(status_code)
            ).inc()
            http_request_duration_seconds.labels(
                method=request.method, path=path_label
            ).observe(duration)

            access_logger.info(
                f"{request.method} {request.url.path} -> {status_code} ({duration * 1000:.1f}ms)",
                extra={
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round(duration * 1000, 1),
                },
            )
