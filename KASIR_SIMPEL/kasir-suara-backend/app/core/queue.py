from redis import Redis
from rq import Queue
from app.core.config import settings

# ==========================================
# ANTREAN REDIS UNTUK VOICE PROCESSING (FASE 2)
# ==========================================
# Kenapa ini penting: sebelumnya Whisper + Groq dijalankan LANGSUNG di
# dalam siklus request-response endpoint /orders/voice, dibatasi
# semaphore global (audio_queue_lock) di ai_engine.py -- artinya
# seluruh sistem cuma bisa proses 1 audio bersamaan, apa pun jumlah
# warung yang pakai barengan.
#
# Sekarang endpoint hanya melempar job ke sini, lalu worker terpisah
# (worker.py) yang benar-benar mengerjakannya. Mau tingkatkan kapasitas?
# Tinggal jalankan lebih banyak replika worker -- tidak perlu ubah kode.
redis_conn = Redis.from_url(settings.REDIS_URL)
voice_queue = Queue("voice_processing", connection=redis_conn)
