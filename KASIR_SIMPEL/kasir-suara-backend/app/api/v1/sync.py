from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.core.dependencies import get_current_merchant
from app.models.merchant import Merchant
from app.models.report import MerchantReport
from app.services import sync_service

router = APIRouter(prefix="/api/v1/sync", tags=["Live Synchronization"])

@router.get("/check")
def check_for_updates(
    v: int, 
    response: Response,
    current_merchant: Merchant = Depends(get_current_merchant),
    db: Session = Depends(get_db) # Injeksikan sesi database
):
    """
    Endpoint Polling Super Cepat.
    PWA akan memanggil ini setiap 3 detik. 
    Sekarang ikut mengecek apakah ada tiket bantuan (MQA) yang dibalas admin.
    """
    # 1. Ambil versi terakhir warung ini dari memori RAM Server
    server_version = sync_service.get_merchant_version(current_merchant.id)
    
    # 2. Cek apakah ada balasan admin yang belum dibaca kasir
    # (Query ini sangat ringan karena menggunakan indeks di database)
    unread_ticket = db.query(MerchantReport).filter(
        MerchantReport.merchant_id == current_merchant.id,
        MerchantReport.unread_by_merchant == True
    ).first()
    
    has_unread = unread_ticket is not None
    
    # 3. Logika Hemat Kuota (Adaptive Polling)
    # Jika tidak ada pesanan baru DAN tidak ada pesan dari admin -> Tolak (304)
    if v == server_version and not has_unread:
        response.status_code = status.HTTP_304_NOT_MODIFIED
        return None
        
    # Jika ada pesanan baru ATAU admin membalas pesan -> Kirim JSON utuh (200 OK)
    return {
        "latest_version": server_version,
        "has_unread_ticket": has_unread
    }
