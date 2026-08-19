import uuid
from sqlalchemy import Column, String, Boolean, DateTime, JSON
from sqlalchemy.sql import func
from app.db.base_class import Base

class MerchantReport(Base):
    __tablename__ = "merchant_reports"

    # Gunakan UUID agar ID tidak mudah ditebak
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    merchant_id = Column(String, index=True, nullable=False)
    
    # "Printer", "Suara", atau "Lainnya"
    kategori = Column(String, nullable=False)
    
    # Enum ringan: OPEN, WAITING_USER, RESOLVED
    status = Column(String, default="OPEN", index=True)
    
    # Flag pemicu titik merah di HP kasir
    unread_by_merchant = Column(Boolean, default=False)
    
    # Data dari frontend: "Samsung J2 / Chrome 80"
    info_hp_kasir = Column(String, nullable=True)
    
    # MAGIC COLUMN: Seluruh riwayat obrolan masuk ke sini!
    # Format isi: [{"role": "kasir", "msg": "Layar putih"}, {"role": "admin", "msg": "Coba restart"}]
    chat_history = Column(JSON, default=list)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
