import uuid
from sqlalchemy import Column, String, Integer, Float, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base_class import Base

class KnowledgeNode(Base):
    """
    Menampung entitas kata mentah (bisa berupa teks ucapan asli kasir atau nama resmi produk).
    """
    __tablename__ = "sig_knowledge_nodes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    value = Column(String, nullable=False, unique=True, index=True) # Contoh: "nasgor", "Nasi Goreng"
    node_type = Column(String, nullable=False, index=True) # "ALIAS" atau "CANONICAL"
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relasi
    distributions = relationship("KnowledgeDistribution", back_populates="node", cascade="all, delete-orphan")


class KnowledgeRelation(Base):
    """
    Menghubungkan antar-node dalam bentuk graf Parent-Child (Arah: Alias -> Canonical).
    """
    __tablename__ = "sig_knowledge_relations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    parent_node_id = Column(UUID(as_uuid=True), ForeignKey("sig_knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    child_node_id = Column(UUID(as_uuid=True), ForeignKey("sig_knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    
    relation_type = Column(String, default="SYNONYM", nullable=False) # "SYNONYM", "VARIANT", "GRAMMAR"
    confidence_score = Column(Float, default=1.0, nullable=False, index=True) # Skor dinamis hasil voting (0.0 - 1.0)
    usage_count = Column(Integer, default=1, nullable=False)
    
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relasi ke distribusi pencarian kontekstual
    distributions = relationship("KnowledgeDistribution", back_populates="relation", cascade="all, delete-orphan")


class KnowledgePattern(Base):
    """
    Menyimpan pola tata bahasa kasir (Grammar Pattern) untuk ekstraksi logika kuantitas dan harga.
    """
    __tablename__ = "sig_knowledge_patterns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    regex_pattern = Column(String, nullable=False, unique=True) # Contoh: "^(\\d+)\\s+([a-z\\s]+)\\s+(\\d+)\\s+ribuan$"
    meaning_template = Column(String, nullable=False) # Contoh: "qty={1}, item={2}, price={3}*1000"
    confidence_score = Column(Float, default=1.0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class KnowledgeFeedback(Base):
    """
    Merekam jejak rekam koreksi manual atau konfirmasi kasir untuk melatih bobot voting graf.
    """
    __tablename__ = "sig_knowledge_feedbacks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="SET NULL"), nullable=True, index=True)
    
    spoken_value = Column(String, nullable=False, index=True) # Apa yang didengar AI
    resolved_value = Column(String, nullable=False) # Apa tindakan akhir (Diterima/Diubah)
    
    action = Column(String, nullable=False, index=True) # "ACCEPTED", "REJECTED", "CORRECTED"
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class KnowledgeDistribution(Base):
    """
    Penjaga gerbang ruang lingkup data (Scope Isolation Layer).
    Menentukan batas visibilitas sebuah pengetahuan di dalam ekosistem SIG.
    """
    __tablename__ = "sig_knowledge_distributions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    node_id = Column(UUID(as_uuid=True), ForeignKey("sig_knowledge_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_id = Column(UUID(as_uuid=True), ForeignKey("sig_knowledge_relations.id", ondelete="CASCADE"), nullable=True, index=True)
    
    scope = Column(String, nullable=False, index=True) # "GLOBAL", "REGIONAL", "VERTICAL", "PRIVATE"
    
    # Kolom opsional penentu filter kontekstual
    region = Column(String, nullable=True, index=True) # Contoh: "JAWA_TENGAH", "SUMATERA_BARAT"
    merchant_type = Column(String, nullable=True, index=True) # Contoh: "WARTEG", "COFFEE_SHOP", "NASI_GORENG"
    merchant_id = Column(UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=True, index=True)

    # Relasi balik
    node = relationship("KnowledgeNode", back_populates="distributions")
    relation = relationship("KnowledgeRelation", back_populates="distributions")
