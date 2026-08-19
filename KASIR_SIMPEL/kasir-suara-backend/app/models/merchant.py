import uuid
from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class SystemSetting(Base):
    __tablename__ = "system_settings"
    
    setting_key = Column(String, primary_key=True, index=True)
    setting_value = Column(String, nullable=False)

class Merchant(Base):
    __tablename__ = "merchants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    phone = Column(String, unique=True, index=True, nullable=False)
    pin_hash = Column(String, nullable=False)
    
    # --- FITUR PAKET & IDENTITAS WARUNG ---
    merchant_code = Column(String, unique=True, index=True, nullable=True) # Contoh: MERC000123-XY
    subscription_tier = Column(String, default="BASIC", nullable=False) # BASIC atau PLUS
    
    # --- STATUS WARUNG (ADMIN CONTROL) ---
    status = Column(String, default="ACTIVE", nullable=False) # ACTIVE atau SUSPENDED
    
    # --- KONTROL OPERASIONAL HARIAN ---
    is_store_open = Column(Boolean, default=False, nullable=False) # Sakelar buka/tutup toko harian
    
    # --------------------------------------
    balance = Column(Integer, default=0)
    current_streak = Column(Integer, default=0)
    
    # 🛡️ PONDASI ARGO 24 JAM (WAKTU ABSOLUT, BUKAN KALENDER)
    last_deduction_time = Column(DateTime(timezone=True), nullable=True) 
    
    is_verified = Column(Boolean, default=False)
    is_tutorial_completed = Column(Boolean, default=False)
    
    # --- FITUR BARU: NOTIFIKASI HARGA ---
    # Default True, agar user yang baru mendaftar tidak kena pop-up pengumuman masa lalu.
    # Nilai ini akan diubah menjadi False oleh Admin saat melakukan update harga global.
    has_acknowledged_new_price = Column(Boolean, default=True, nullable=False)
    
    # Self-referential foreign key untuk sistem referral
    referred_by_id = Column(UUID(as_uuid=True), ForeignKey('merchants.id'), nullable=True)
