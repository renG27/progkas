from sqlalchemy.orm import Session
from app.models.timeline import MerchantTimeline

def log_event(db: Session, merchant_id: str, event_type: str, description: str):
    """
    Mencatat jejak rekam warung ke dalam Timeline.
    Didesain dengan "silent fail" (try-except) agar jika log gagal dicatat, 
    tidak menghentikan proses transaksi utama kasir di lapangan.
    """
    try:
        new_log = MerchantTimeline(
            merchant_id=merchant_id,
            event_type=event_type.upper(), # Contoh: LOGIN, VOICE_SUCCESS, TOPUP
            description=description
        )
        db.add(new_log)
        db.commit()
    except Exception as e:
        db.rollback()
        # Log error ke terminal server, tapi biarkan aplikasi tetap berjalan
        print(f"[TIMELINE ERROR] Gagal mencatat event {event_type} untuk {merchant_id}: {str(e)}")
