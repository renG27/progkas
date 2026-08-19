import redis
from app.core.config import settings

# ==========================================
# CLIENT REDIS TERPUSAT (FASE 1 REDESIGN)
# ==========================================
# Menggantikan dict RAM in-process yang dipakai sync_service & ai_engine.
# Kenapa ini wajib: dict RAM hanya hidup di dalam satu proses Python.
# Begitu backend di-scale ke >1 instance/worker, tiap proses punya
# memori sendiri-sendiri sehingga versi sync & cache LLM tidak akan
# konsisten antar instance. Redis membuat app tier benar-benar stateless.
#
# decode_responses=True agar semua get/set langsung berupa str Python,
# bukan bytes (menyesuaikan gaya kode lain di project yang sudah
# menggunakan tipe data string secara langsung).
redis_client = redis.Redis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=3,
)
