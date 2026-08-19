import os
import sys
from datetime import datetime, timedelta

# Menambahkan root project ke sys.path agar bisa import modul app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.database import SessionLocal
from app.models.timeline import MerchantTimeline
from app.models.transaction import Transaction

def run_cleanup():
    db = SessionLocal()
    try:
        print(f"[{datetime.now()}] Memulai proses pembersihan database (Data Retention 7 Hari)...")
        
        # Hitung batas waktu: 7 hari yang lalu dari sekarang
        cutoff_date = datetime.now() - timedelta(days=7)
        
        # 1. Hapus Merchant Timeline yang kedaluwarsa
        deleted_timelines = db.query(MerchantTimeline).filter(
            MerchantTimeline.created_at < cutoff_date
        ).delete(synchronize_session=False)
        print(f"[-] Menghapus {deleted_timelines} baris dari merchant_timelines.")

        # CATATAN FASE 4: Admin Audit Log SENGAJA TIDAK dihapus di sini lagi.
        # Sebelumnya baris ini menghapus admin_audit_logs setelah 7 hari,
        # padahal model-nya sendiri didokumentasikan sebagai "Tabel Immutabel"
        # untuk jejak keamanan -- retensi 7 hari jelas kontraproduktif untuk
        # audit trail. Sekarang immutabilitasnya juga ditegakkan di level
        # database lewat trigger (lihat db/init-scripts/01_audit_log_immutable.sql),
        # jadi bahkan proses ini pun akan DITOLAK Postgres kalau nekat mencoba.
        
        # OPTIONAL: Jika kamu ingin menghapus transaksi yang dibatalkan/error (BUKAN yang lunas)
        # deleted_failed_trx = db.query(Transaction).filter(
        #     Transaction.status == "FAILED",
        #     Transaction.created_at < cutoff_date
        # ).delete(synchronize_session=False)
        
        db.commit()
        print(f"[{datetime.now()}] Pembersihan selesai.")

    except Exception as e:
        db.rollback()
        print(f"[{datetime.now()}] ERROR saat pembersihan: {str(e)}")
    finally:
        db.close()

if __name__ == "__main__":
    run_cleanup()
