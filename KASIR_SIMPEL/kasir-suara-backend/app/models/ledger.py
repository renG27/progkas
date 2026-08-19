import uuid
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class BalanceLedger(Base):
    __tablename__ = "balance_ledgers"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Nilai transaksi (bisa positif untuk Top Up, negatif untuk pemotongan AI)
    amount = Column(Integer, nullable=False)
    
    # Jenis mutasi: "IN" (Masuk) atau "OUT" (Keluar)
    type = Column(String, default="IN", nullable=False)
    
    description = Column(String, nullable=False)
    
    # ID Referensi dari pihak ketiga (Contoh: Nomor Invoice Tripay, ID Transaksi)
    # Ini krusial untuk mencegah double-crediting
    reference_id = Column(String, nullable=True, index=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # ==========================================
    # SABUK PENGAMAN MUTLAK (THE PHYSICAL WALL)
    # ==========================================
    # Menjamin tidak akan pernah ada mutasi ganda dari webhook yang sama.
    # Postgres secara fisik akan menolak insert jika merchant_id, reference_id, dan type sama.
    # (Catatan: Postgres mengizinkan banyak baris jika reference_id bernilai NULL, 
    # sehingga mutasi manual tanpa referensi tetap aman).
    __table_args__ = (
        UniqueConstraint(
            'merchant_id', 'reference_id', 'type', 
            name='uix_merchant_reference_type_guard'
        ),
    )
