import time
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST

from app.core.redis_client import redis_client
from app.core.queue import voice_queue

# ==========================================
# METRICS PROMETHEUS (FASE 5)
# ==========================================
# Kenapa ini penting: sebelumnya tidak ada cara sistematis untuk tahu
# "apakah sistem perlu di-scale" selain menunggu keluhan warung (voice
# order lambat / gagal). Dengan metrik ini, kamu bisa pasang alert:
# - antrean menumpuk (voice_queue_depth naik terus) -> tambah replika worker
# - request API lambat (http_request_duration_seconds p95 naik) -> scale backend
# - job worker banyak gagal (voice_jobs_failed_total naik) -> investigasi Groq/Whisper

REGISTRY = CollectorRegistry()

# --- HTTP layer (diisi oleh middleware di app/core/middleware.py) ---
http_requests_total = Counter(
    "http_requests_total",
    "Total request HTTP masuk, per method/path/status",
    ["method", "path", "status_code"],
    registry=REGISTRY,
)

http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "Durasi request HTTP dalam detik, per method/path",
    ["method", "path"],
    registry=REGISTRY,
)

# --- Business metrics: voice processing queue & worker ---
# Gauge di-refresh setiap kali endpoint /metrics di-scrape (pull-based,
# sesuai model Prometheus), bukan terus-menerus di-update di background.
voice_queue_depth = Gauge(
    "voice_queue_depth",
    "Jumlah job voice-processing yang masih menunggu di antrean Redis",
    registry=REGISTRY,
)

voice_jobs_total = Gauge(
    "voice_jobs_processed_total",
    "Total job voice-processing yang sudah selesai diproses worker (sukses + gagal)",
    registry=REGISTRY,
)

voice_jobs_failed_total = Gauge(
    "voice_jobs_failed_total",
    "Total job voice-processing yang gagal diproses worker",
    registry=REGISTRY,
)

voice_job_duration_seconds_avg = Gauge(
    "voice_job_duration_seconds_avg",
    "Rata-rata durasi pemrosesan 1 job voice (Whisper + Groq) dalam detik",
    registry=REGISTRY,
)

# Key Redis yang diisi oleh worker (app/services/voice_tasks.py) setiap
# kali job selesai -- lihat catatan di voice_tasks.py.
_METRIC_KEY_JOBS_TOTAL = "kasir:metrics:voice_jobs_total"
_METRIC_KEY_JOBS_FAILED = "kasir:metrics:voice_jobs_failed_total"
_METRIC_KEY_DURATION_SUM = "kasir:metrics:voice_job_duration_seconds_sum"
_METRIC_KEY_DURATION_COUNT = "kasir:metrics:voice_job_duration_seconds_count"


def refresh_business_metrics() -> None:
    """Tarik angka terbaru dari Redis & antrean RQ sebelum di-scrape Prometheus."""
    try:
        voice_queue_depth.set(voice_queue.count)
    except Exception:
        # Redis/queue lagi down -- jangan sampai /metrics ikut 500,
        # cukup laporkan 0 supaya alert Prometheus lain tetap jalan.
        voice_queue_depth.set(0)

    jobs_total = int(redis_client.get(_METRIC_KEY_JOBS_TOTAL) or 0)
    jobs_failed = int(redis_client.get(_METRIC_KEY_JOBS_FAILED) or 0)
    duration_sum = float(redis_client.get(_METRIC_KEY_DURATION_SUM) or 0)
    duration_count = int(redis_client.get(_METRIC_KEY_DURATION_COUNT) or 0)

    voice_jobs_total.set(jobs_total)
    voice_jobs_failed_total.set(jobs_failed)
    voice_job_duration_seconds_avg.set(duration_sum / duration_count if duration_count > 0 else 0)


def record_voice_job_metrics(duration_seconds: float, failed: bool) -> None:
    """
    Dipanggil oleh worker (voice_tasks.py) setiap kali job selesai.
    Simpan sebagai counter Redis sederhana (bukan langsung ke Prometheus
    client) karena worker adalah proses terpisah tanpa server HTTP --
    pola ini konsisten dengan sync_service.py & llm cache di Fase 1.
    """
    pipe = redis_client.pipeline()
    pipe.incr(_METRIC_KEY_JOBS_TOTAL)
    if failed:
        pipe.incr(_METRIC_KEY_JOBS_FAILED)
    pipe.incrbyfloat(_METRIC_KEY_DURATION_SUM, duration_seconds)
    pipe.incr(_METRIC_KEY_DURATION_COUNT)
    pipe.execute()


def generate_metrics_response() -> tuple[bytes, str]:
    refresh_business_metrics()
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
