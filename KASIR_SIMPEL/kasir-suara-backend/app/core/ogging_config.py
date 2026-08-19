import logging
import json
import sys
from datetime import datetime, timezone

# ==========================================
# STRUCTURED JSON LOGGING (FASE 5)
# ==========================================
# Sebelumnya: print() tersebar di worker.py, script cleanup, dsb --
# tidak bisa di-parsing/di-filter oleh log aggregator (Loki, CloudWatch,
# ELK, dst), dan tidak ada konteks terstruktur (level, waktu, modul).
#
# Sekarang: satu formatter JSON dipakai konsisten di semua proses
# (API, worker, script), supaya begitu tim butuh log aggregator di masa
# depan, tinggal pasang -- tidak perlu ubah kode lagi.


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        # Field tambahan opsional, contoh: logger.info("...", extra={"merchant_id": "..."})
        for key in ("merchant_id", "transaction_id", "job_id", "request_id", "duration_ms", "status_code", "path"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(service_name: str = "kasir-suara") -> None:
    """
    Dipanggil sekali di awal proses (app/main.py untuk API, worker.py
    untuk worker). Idempotent -- aman dipanggil berkali-kali.
    """
    root = logging.getLogger()
    root.setLevel(logging.INFO)

    # Hindari duplikasi handler kalau setup_logging terpanggil lebih dari sekali
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)

    # Redam log akses default uvicorn yang formatnya plain-text supaya
    # tidak bentrok gaya dengan JSON di atas -- kita punya middleware
    # sendiri (app/core/middleware.py) untuk access log terstruktur.
    logging.getLogger("uvicorn.access").disabled = True

    logging.getLogger(service_name).info(f"Structured logging aktif untuk service: {service_name}")
