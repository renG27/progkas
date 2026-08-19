import time
from app.core.redis_client import redis_client

# ==========================================
# VERSIONED REDIS POLLING MEMORY (FASE 1)
# ==========================================
# Sebelumnya: dict RAM in-process (_merchant_versions).
# Cepat, tapi tidak konsisten kalau backend punya >1 instance/worker
# karena tiap proses Python punya memori sendiri.
#
# Sekarang: Redis. Tetap sangat cepat (baca/tulis key tunggal, bukan
# query ke Postgres), tapi dibagi oleh SEMUA instance backend, jadi
# app tier bisa di-scale horizontal tanpa masalah state.
VERSION_KEY_PREFIX = "kasir:sync:version:"


def get_current_timestamp() -> int:
    """Mengembalikan waktu saat ini dalam format Unix Epoch (integer)."""
    return int(time.time())


def mark_data_updated(merchant_id) -> None:
    """
    Dipanggil SETIAP KALI ada perubahan data (Pesanan baru, Pelunasan, Hapus).
    Memperbarui versi warung di Redis ke detik ini, langsung terlihat
    oleh instance backend mana pun yang menerima polling berikutnya.
    """
    key = f"{VERSION_KEY_PREFIX}{merchant_id}"
    redis_client.set(key, get_current_timestamp())


def get_merchant_version(merchant_id) -> int:
    """
    Dipanggil saat HP klien (PWA) bertanya via polling 3 detik.
    Jika warung belum ada di Redis, otomatis diisi timestamp saat ini
    (perilaku sama seperti versi RAM sebelumnya).
    """
    merch_id = str(merchant_id)
    key = f"{VERSION_KEY_PREFIX}{merch_id}"

    value = redis_client.get(key)
    if value is None:
        now = get_current_timestamp()
        redis_client.set(key, now)
        return now

    return int(value)
