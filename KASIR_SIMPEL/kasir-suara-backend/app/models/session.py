import uuid
from sqlalchemy import Column, String, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class ActiveSession(Base):
    __tablename__ = "active_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # staff_id bisa kosong (NULL) jika yang sedang login adalah Owner
    staff_id = Column(UUID(as_uuid=True), ForeignKey("merchant_staffs.id", ondelete="CASCADE"), nullable=True, index=True)
    
    # Menyimpan info perangkat seperti User-Agent / Model HP untuk ditampilkan ke Owner
    device_info = Column(String, nullable=True)
    
    # Hash dari JWT token. Saat login di HP baru, baris lama milik staff/owner yang sama akan dihapus
    token_hash = Column(String, nullable=False, unique=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_active = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
