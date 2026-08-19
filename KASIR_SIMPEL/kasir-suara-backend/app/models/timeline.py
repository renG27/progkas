import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class MerchantTimeline(Base):
    """
    Menyimpan jejak rekam kronologis warung.
    Sangat berguna untuk Customer Support melacak kejadian ("Kenapa pesanan saya hilang?").
    """
    __tablename__ = "merchant_timelines"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    
    # Terikat langsung dengan warung
    merchant_id = Column(UUID(as_uuid=True), ForeignKey('merchants.id', ondelete='CASCADE'), nullable=False, index=True)
    
    # Jenis kejadian untuk pengelompokan UI (LOGIN, VOICE_SUCCESS, VOICE_ERROR, TOPUP, PAYMENT)
    event_type = Column(String, nullable=False, index=True)
    
    # Detail cerita (misal: 'Voice: "Nasgor ayam dua..."', 'Login dari Android', 'Top up Rp50.000')
    description = Column(String, nullable=False)
    
    # Waktu kejadian. Di-index agar pembersihan data (Data Retention Policy > 7 hari) berjalan sangat cepat.
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
