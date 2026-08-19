import random
import string
import hashlib
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Header, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
import jwt

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.staff import MerchantStaff
from app.models.session import ActiveSession
from app.schemas import auth_schema
from app.core import security
from app.core.config import settings
from app.core.dependencies import get_current_merchant
from app.services import wa_bot_service

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

# ==========================================
# SKEMA REQUEST LOKAL
# ==========================================
class InternalWAMessage(BaseModel):
    phone: str
    message: str

class ResetPinRequest(BaseModel):
    token: str
    new_pin: str

class StaffLoginRequest(BaseModel):
    merchant_code: str
    name: str
    pin: str

class TransferOwnershipRequest(BaseModel):
    current_pin: str
    new_phone: str

# ==========================================
# HELPER: GENERATE KODE WARUNG AMAN
# ==========================================
def generate_merchant_code(db: Session) -> str:
    safe_chars = "ABCDEFGHJKMNPQRSTUVWXYZ"
    while True:
        digits = f"{random.randint(0, 999999):06d}"
        letters = "".join(random.choices(safe_chars, k=2))
        code = f"MERC{digits}-{letters}"
        
        if not db.query(Merchant).filter(Merchant.merchant_code == code).first():
            return code

# ==========================================
# 1. AUTENTIKASI OWNER (REGISTER & LOGIN)
# ==========================================
@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: auth_schema.RegisterRequest, db: Session = Depends(get_db)):
    existing_merchant = db.query(Merchant).filter(Merchant.phone == payload.phone).first()
    if existing_merchant:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nomor HP ini sudah terdaftar di sistem."
        )
        
    referred_by_id = None
    if payload.referred_by_phone:
        referrer = db.query(Merchant).filter(Merchant.phone == payload.referred_by_phone).first()
        if referrer:
            referred_by_id = referrer.id

    new_merchant = Merchant(
        phone=payload.phone,
        pin_hash=security.get_pin_hash(payload.pin),
        merchant_code=generate_merchant_code(db),
        balance=0,
        current_streak=0,
        is_verified=False,
        is_tutorial_completed=False,
        is_store_open=False, # Default tutup saat daftar
        has_acknowledged_new_price=True, # User baru tidak perlu melihat pengumuman
        referred_by_id=referred_by_id
    )
    
    db.add(new_merchant)
    db.commit()
    
    verif_code = f"VERIF-{payload.phone[-4:]}"
    return {"message": "Registrasi berhasil.", "verif_code": verif_code, "merchant_code": new_merchant.merchant_code}

@router.post("/login")
def login(payload: auth_schema.LoginRequest, request: Request, db: Session = Depends(get_db)):
    merchant = db.query(Merchant).filter(Merchant.phone == payload.phone).first()
    if not merchant or not security.verify_pin(payload.pin, merchant.pin_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nomor HP atau PIN salah."
        )
        
    # Buat JWT Owner (30 Hari)
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = security.create_access_token(
        data={"sub": str(merchant.id), "role": "owner"}, expires_delta=access_token_expires
    )
        
    # ANTI-GHOSTING: Hapus sesi Owner lama di perangkat lain
    db.query(ActiveSession).filter(
        ActiveSession.merchant_id == merchant.id, 
        ActiveSession.staff_id.is_(None)
    ).delete()
    
    # Daftarkan Sesi Baru
    token_hash = hashlib.sha256(access_token.encode()).hexdigest()
    new_session = ActiveSession(
        merchant_id=merchant.id,
        staff_id=None,
        device_info=request.headers.get("User-Agent", "Unknown Device"),
        token_hash=token_hash
    )
    db.add(new_session)
    db.commit()
    
    return {"access_token": access_token, "token_type": "bearer", "role": "owner"}

# ==========================================
# 2. AUTENTIKASI STAFF (MAGICAL JOIN)
# ==========================================
@router.post("/staff/login")
def staff_login(payload: StaffLoginRequest, request: Request, db: Session = Depends(get_db)):
    clean_code = payload.merchant_code.replace(" ", "").upper()
    clean_name = payload.name.strip()
    
    merchant = db.query(Merchant).filter(Merchant.merchant_code == clean_code).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Kode Warung tidak ditemukan.")
        
    staff = db.query(MerchantStaff).filter(
        MerchantStaff.merchant_id == merchant.id,
        MerchantStaff.name.ilike(clean_name),
        MerchantStaff.is_active == True
    ).first()
    
    if not staff or not security.verify_pin(payload.pin, staff.hashed_pin):
        raise HTTPException(status_code=401, detail="Nama atau PIN Staf salah.")
        
    # CEK STATUS TOKO
    if not merchant.is_store_open and not staff.is_manager:
        raise HTTPException(
            status_code=403, 
            detail="Toko belum dibuka oleh Owner. Tunggu instruksi lebih lanjut."
        )
        
    active_count = db.query(ActiveSession).filter(ActiveSession.merchant_id == merchant.id).count()
    if merchant.subscription_tier == "BASIC" and active_count >= 2: # UPDATE: Limit diubah ke 2 untuk Warung Madura
        raise HTTPException(status_code=403, detail="Paket Basic hanya mengizinkan 2 perangkat aktif.")
    if merchant.subscription_tier == "PLUS" and active_count >= 4:
        raise HTTPException(status_code=403, detail="Batas maksimal 4 perangkat aktif tercapai.")

    # Buat JWT Staff (Umur dipaksa 16 Jam, mengabaikan setting global)
    access_token = security.create_access_token(
        data={"sub": str(staff.id), "role": "staff"}, 
        expires_delta=timedelta(hours=16)
    )
        
    db.query(ActiveSession).filter(ActiveSession.staff_id == staff.id).delete()
    
    token_hash = hashlib.sha256(access_token.encode()).hexdigest()
    new_session = ActiveSession(
        merchant_id=merchant.id,
        staff_id=staff.id,
        device_info=request.headers.get("User-Agent", "Unknown Device"),
        token_hash=token_hash
    )
    db.add(new_session)
    db.commit()
    
    return {"access_token": access_token, "token_type": "bearer", "role": "staff"}

# ==========================================
# 3. MANAJEMEN SESI & NOTIFIKASI
# ==========================================
@router.get("/me")
def get_me(current_merchant: Merchant = Depends(get_current_merchant)):
    response_data = {
        "id": str(current_merchant.id),
        "phone": current_merchant.phone,
        "merchant_code": current_merchant.merchant_code,
        "balance": current_merchant.balance,
        "tier": current_merchant.subscription_tier,
        "is_tutorial_completed": current_merchant.is_tutorial_completed,
        "is_store_open": current_merchant.is_store_open,
        "role": current_merchant.current_role,
        # DATA BARU YANG DISELIPKAN UNTUK FRONTEND
        "has_acknowledged_new_price": current_merchant.has_acknowledged_new_price
    }
    
    if current_merchant.current_role == "staff":
        response_data["staff_name"] = current_merchant.current_staff.name
        response_data["is_manager"] = current_merchant.current_staff.is_manager
    else:
        response_data["is_manager"] = True # Owner selalu dianggap manajer mutlak
        
    return response_data

@router.post("/merchant/acknowledge-price")
def acknowledge_new_price(db: Session = Depends(get_db), current_merchant: Merchant = Depends(get_current_merchant)):
    """
    Endpoint khusus yang ditembak PWA saat Bos (Owner) menekan tombol 'Saya Mengerti'
    di pop-up pengumuman perubahan harga.
    """
    if current_merchant.current_role != "owner":
        raise HTTPException(status_code=403, detail="Hanya Pemilik Warung yang bisa menyetujui.")
        
    current_merchant.has_acknowledged_new_price = True
    db.commit()
    return {"message": "Pengumuman harga berhasil disetujui."}

@router.get("/sessions")
def get_active_sessions(db: Session = Depends(get_db), current_merchant: Merchant = Depends(get_current_merchant)):
    if current_merchant.current_role != "owner":
        raise HTTPException(status_code=403, detail="Hanya Pemilik yang dapat melihat sesi aktif.")
        
    sessions = db.query(ActiveSession).filter(ActiveSession.merchant_id == current_merchant.id).all()
    return {"sessions": sessions}

@router.delete("/sessions/{session_id}")
def logout_device(session_id: str, db: Session = Depends(get_db), current_merchant: Merchant = Depends(get_current_merchant)):
    if current_merchant.current_role != "owner":
        raise HTTPException(status_code=403, detail="Akses ditolak.")
        
    session = db.query(ActiveSession).filter(
        ActiveSession.id == session_id, 
        ActiveSession.merchant_id == current_merchant.id
    ).first()
    
    if session:
        db.delete(session)
        db.commit()
    return {"message": "Perangkat berhasil dikeluarkan (Logout paksa)."}

@router.post("/merchant/transfer-ownership")
def transfer_ownership(payload: TransferOwnershipRequest, db: Session = Depends(get_db), current_merchant: Merchant = Depends(get_current_merchant)):
    if current_merchant.current_role != "owner":
        raise HTTPException(status_code=403, detail="Hanya Owner yang dapat memindahkan kepemilikan.")
        
    if not security.verify_pin(payload.current_pin, current_merchant.pin_hash):
        raise HTTPException(status_code=401, detail="PIN saat ini salah.")
        
    existing = db.query(Merchant).filter(Merchant.phone == payload.new_phone).first()
    if existing:
        raise HTTPException(status_code=400, detail="Nomor HP baru sudah terdaftar sebagai warung lain.")
        
    current_merchant.phone = payload.new_phone
    db.commit()
    return {"message": f"Kepemilikan warung sukses dipindah ke nomor {payload.new_phone}."}

# ==========================================
# 4. WEBHOOK WHATSAPP & RESET PIN
# ==========================================
@router.post("/internal/wa-webhook", include_in_schema=False)
def receive_message_from_wa_bot(payload: InternalWAMessage, x_internal_secret: str = Header(None), db: Session = Depends(get_db)):
    if x_internal_secret != settings.INTERNAL_SECRET_KEY:
        raise HTTPException(status_code=403, detail="Akses internal ditolak.")
    text = payload.message.strip().upper()
    sender_phone = payload.phone
    reply_message = ""
    
    if text.startswith('VERIF-'):
        reply_message = wa_bot_service.process_reverse_otp(db, sender_phone)
    elif text == 'RESET PIN':
        reply_message = wa_bot_service.generate_reset_pin_link(db, sender_phone)
    else:
        reply_message = "Perintah tidak dikenali."
    return {"reply": reply_message}

@router.post("/reset-pin")
def execute_reset_pin(payload: ResetPinRequest, db: Session = Depends(get_db)):
    try:
        decoded_data = jwt.decode(payload.token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        phone = decoded_data.get("sub")
        if decoded_data.get("action") != "reset_pin":
            raise HTTPException(status_code=400, detail="Token tidak valid.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Link sudah kedaluwarsa atau tidak valid.")
    merchant = db.query(Merchant).filter(Merchant.phone == phone).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Pedagang tidak ditemukan.")
    merchant.pin_hash = security.get_pin_hash(payload.new_pin)
    
    db.query(ActiveSession).filter(ActiveSession.merchant_id == merchant.id, ActiveSession.staff_id.is_(None)).delete()
    db.commit()
    return {"message": "PIN berhasil diperbarui! Silakan login dengan PIN baru Anda."}
