import os
import logging
import requests
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.merchant import Merchant
from app.core import security
from datetime import timedelta

logger = logging.getLogger(__name__)

def process_reverse_otp(db: Session, sender_phone: str) -> str:
    """
    Logika saat pedagang mengirim pesan 'VERIF-...' ke bot.
    Fungsi ini dipanggil oleh endpoint internal kita.
    """
    # Cari pedagang berdasarkan nomor asli dari WhatsApp (sender_phone)
    merchant = db.query(Merchant).filter(Merchant.phone == sender_phone).first()
    
    if not merchant:
        return "❌ Nomor Anda belum terdaftar. Silakan daftar dulu di aplikasi."
    
    if merchant.is_verified:
        return "✅ Nomor Anda sudah terverifikasi sebelumnya. Silakan login."
    
    # Ubah status verifikasi
    merchant.is_verified = True
    db.commit()
    
    return f"✅ Akun Kasir Suara (Nomor: {sender_phone}) berhasil diverifikasi!\nSilakan kembali ke aplikasi untuk login."

def generate_reset_pin_link(db: Session, sender_phone: str, domain: str = None) -> str:
    """
    Logika saat pedagang mengetik 'RESET PIN'.
    Sistem mengecek DB, lalu membuat JWT super pendek (15 menit).
    """
    if domain is None:
        # FASE 3: domain sekarang bisa diatur lewat .env (FRONTEND_DOMAIN),
        # supaya tidak lupa diganti dari placeholder saat deploy produksi.
        domain = os.getenv("FRONTEND_DOMAIN", "https://kasir.domainmu.com")
    merchant = db.query(Merchant).filter(Merchant.phone == sender_phone).first()
    
    if not merchant:
        return "❌ Nomor ini tidak ditemukan di sistem Kasir Suara."
    
    # Buat Token JWT Stateless khusus untuk reset (Expired dalam 15 menit)
    reset_data = {"sub": sender_phone, "action": "reset_pin"}
    reset_token = security.create_access_token(
        data=reset_data, 
        expires_delta=timedelta(minutes=15)
    )
    
    reset_link = f"{domain}/reset?token={reset_token}"
    
    pesan_balasan = (
        "Permintaan ganti PIN disetujui. 🔐\n\n"
        "Klik link di bawah ini untuk membuat PIN baru (Link hangus dalam 15 menit):\n"
        f"{reset_link}\n\n"
        "*JANGAN BERIKAN LINK INI KE SIAPAPUN!*"
    )
    
    return pesan_balasan

def broadcast_to_owners(db: Session, message: str) -> int:
    """
    Mengirim pesan WhatsApp massal secara proaktif ke semua Owner warung yang aktif.
    Sangat disarankan untuk dieksekusi di Background Task (RQ) agar API Admin tidak Timeout.
    """
    # Ambil nomor HP dari semua owner yang akunnya tidak di-suspend
    merchants = db.query(Merchant).filter(Merchant.status == "ACTIVE").all()
    
    success_count = 0
    # Asumsi: Service wa-bot memiliki endpoint internal untuk broadcast di port 3000
    WA_BOT_BROADCAST_URL = os.getenv("WA_BOT_BROADCAST_URL", "http://wa-bot:3000/broadcast")
    INTERNAL_SECRET = os.getenv("INTERNAL_SECRET_KEY", "KunciRahasiaAntarService123")

    for merchant in merchants:
        try:
            # Memanggil API internal WA Bot NodeJS untuk menyuruhnya mengirim pesan
            response = requests.post(
                WA_BOT_BROADCAST_URL,
                json={"phone": merchant.phone, "message": message},
                headers={"X-Internal-Secret": INTERNAL_SECRET},
                timeout=5
            )
            
            if response.status_code == 200:
                success_count += 1
        except Exception as e:
            logger.error(f"Gagal mengirim broadcast WA ke {merchant.phone}: {e}")
            
    return success_count
