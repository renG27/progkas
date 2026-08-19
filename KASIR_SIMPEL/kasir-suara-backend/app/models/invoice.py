import uuid
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class TopUpInvoice(Base):
    __tablename__ = "topup_invoices"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    
    # Keterikatan dengan entitas warung
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Referensi internal sistem kita (Contoh: INV-SOR-12345)
    reference_id = Column(String, unique=True, index=True, nullable=False) 
    
    # Referensi unik dari Tripay (Diisi saat request pembuatan invoice berhasil)
    tripay_reference = Column(String, unique=True, index=True, nullable=True) 
    
    # Nominal top-up yang harus dibayar
    amount = Column(Integer, nullable=False)
    
    # Status siklus hidup tagihan: UNPAID, PAID, FAILED, EXPIRED
    status = Column(String, default="UNPAID", nullable=False)
    
    # Menyimpan URL pembayaran (checkout) agar kasir/owner bisa membukanya kembali jika aplikasi tertutup
    checkout_url = Column(String, nullable=True)
    
    # Audit trail
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
