import uuid
from sqlalchemy import Column, String, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base_class import Base

class GlobalSeedCategory(Base):
    """
    Kategori Master Kamus AI / Bank Menu (contoh: Warung Madura, Tukang Sayur).
    """
    __tablename__ = "global_seed_categories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    name = Column(String, nullable=False, unique=True, index=True)
    description = Column(String, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    items = relationship("GlobalSeedItem", back_populates="category", cascade="all, delete-orphan")


class GlobalSeedItem(Base):
    """
    Daftar barang resmi (canonical) di dalam sebuah Kategori Master.
    """
    __tablename__ = "global_seed_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    category_id = Column(UUID(as_uuid=True), ForeignKey("global_seed_categories.id", ondelete="CASCADE"), nullable=False, index=True)
    
    canonical_name = Column(String, nullable=False, index=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    category = relationship("GlobalSeedCategory", back_populates="items")
    aliases = relationship("GlobalSeedAlias", back_populates="item", cascade="all, delete-orphan")


class GlobalSeedAlias(Base):
    """
    Variasi ucapan atau nama panggilan (spoken name) untuk barang Master.
    """
    __tablename__ = "global_seed_aliases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    item_id = Column(UUID(as_uuid=True), ForeignKey("global_seed_items.id", ondelete="CASCADE"), nullable=False, index=True)
    
    spoken_name = Column(String, nullable=False, index=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    item = relationship("GlobalSeedItem", back_populates="aliases")
