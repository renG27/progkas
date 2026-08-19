import uuid
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from app.db.base_class import Base

class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id"), nullable=False, index=True)
    customer_name = Column(String, nullable=True)
    total_amount = Column(Integer, nullable=False)
    
    # TUNAI, NON_TUNAI, atau NULL (belum bayar)
    payment_method = Column(String, nullable=True) 
    
    # ACTIVE (belum dibayar/antre), COMPLETED (selesai),
    # PROCESSING (sedang diolah worker AI), FAILED (gagal diproses AI),
    # atau CANCELLED (dibatalkan oleh kasir)
    status = Column(String, default="ACTIVE")
    
    # Diisi worker jika status berakhir FAILED, agar kasir tahu alasannya
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class TransactionItem(Base):
    __tablename__ = "transaction_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False)
    
    item_name = Column(String, nullable=False) # Teks mentah dari AI
    qty = Column(Integer, nullable=False, default=1)
    price = Column(Integer, nullable=False) # Harga satuan
    note = Column(String, nullable=True)

class TransactionRevision(Base):
    """
    Menyimpan snapshot riwayat (before/after) setiap kali terjadi Smart Edit.
    Bertindak sebagai audit trail mutlak dan data warehouse untuk ML Ops.
    """
    __tablename__ = "transaction_revisions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Snapshot state keranjang
    before_json = Column(JSONB, nullable=False) 
    after_json = Column(JSONB, nullable=False)  
    
    # Pelaku perubahan (contoh: "VOICE_AI" atau "MANUAL")
    actor_type = Column(String, nullable=False) 
    
    # Menyimpan teks suara asli, prompt, model, dan confidence score
    ai_metadata = Column(JSONB, nullable=True)  
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
