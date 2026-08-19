import uuid
from sqlalchemy import Column, String, Integer, Float, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base_class import Base

class MerchantProduct(Base):
    __tablename__ = "merchant_products"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Nama resmi hasil normalisasi AI (Contoh: "Nasi Goreng")
    canonical_name = Column(String, nullable=False, index=True)
    
    # Kategori otomatis (Contoh: "Makanan", "Minuman")
    category = Column(String, nullable=True)
    
    # Metrik performa & deteksi anomali
    usage_count = Column(Integer, default=0, nullable=False)
    
    # Mencegah Pricing Drift: Menggunakan harga tervalidasi terakhir, bukan rata-rata historis
    latest_price = Column(Integer, default=0, nullable=False) 
    
    # Jejak waktu Living Menu berkembang
    first_seen = Column(DateTime(timezone=True), server_default=func.now())
    last_seen = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relasi ke tabel alias (Kamus jalanan)
    aliases = relationship("MerchantAlias", back_populates="product", cascade="all, delete-orphan")

class MerchantAlias(Base):
    __tablename__ = "merchant_aliases"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("merchant_products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Varian ucapan kasir (Contoh: "nasgor", "ng", "nas gor")
    spoken_name = Column(String, nullable=False, index=True)
    
    # Tingkat keyakinan sistem/konfirmasi manusia (0.0 - 1.0)
    confidence_score = Column(Float, default=1.0, nullable=False)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relasi balik ke produk kanonikal induk
    product = relationship("MerchantProduct", back_populates="aliases")
