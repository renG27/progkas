from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# --- PRIMARY (semua WRITE, dan semua READ yang butuh data terbaru sedetik ini,
# misal auth/get_current_merchant) ---
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# ==========================================
# READ REPLICA (FASE 4)
# ==========================================
# Untuk query read-only yang berat (dashboard, laporan admin) supaya tidak
# membebani primary yang menangani semua write (order, billing). Kalau
# REPLICA_DATABASE_URL belum di-set, fallback ke primary -- jadi endpoint
# yang sudah dipindah ke get_db_read tetap jalan normal sebelum replica
# benar-benar disiapkan.
#
# CATATAN PENTING: karena streaming replication async, replica bisa
# tertinggal beberapa milidetik-detik dari primary. JANGAN pakai
# get_db_read untuk data yang butuh konsistensi instan (contoh: cek saldo
# sebelum potong kuota, atau auth). Aman untuk: dashboard/laporan agregat
# yang wajar kalau telat beberapa detik.
_replica_url = settings.REPLICA_DATABASE_URL or settings.DATABASE_URL
read_engine = create_engine(_replica_url, pool_pre_ping=True)
ReadSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=read_engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_read():
    db = ReadSessionLocal()
    try:
        yield db
    finally:
        db.close()
