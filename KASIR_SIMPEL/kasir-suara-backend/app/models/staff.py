import uuid
from sqlalchemy import Column, String, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class MerchantStaff(Base):
    __tablename__ = "merchant_staffs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    
    # Keterikatan dengan tabel merchant
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True)
    
    name = Column(String, nullable=False)
    hashed_pin = Column(String, nullable=False) # PIN 4 Digit
    
    # --- HAK AKSES & DELEGASI (BARU) ---
    is_manager = Column(Boolean, default=False, nullable=False) # True jika berhak membuka/menutup toko
    
    # Untuk fitur hapus/non-aktifkan staf
    is_active = Column(Boolean, default=True, nullable=False)
