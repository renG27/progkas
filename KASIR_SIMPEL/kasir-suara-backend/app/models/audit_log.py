import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base_class import Base

class AdminAuditLog(Base):
    """
    Tabel Immutabel: Menyimpan jejak rekam aksi admin untuk keamanan.
    Level aplikasi dilarang keras melakukan operasi UPDATE atau DELETE pada tabel ini.
    """
    __tablename__ = "admin_audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    
    # Siapa admin yang melakukan aksi (Bisa username, email, atau ID)
    admin_identifier = Column(String, nullable=False, index=True)
    
    # Kategori aksi (misal: "ADJUST_BALANCE", "SUSPEND_MERCHANT", "UPDATE_SETTING")
    action = Column(String, nullable=False, index=True)
    
    # Sasaran aksi (Warung mana yang diubah). Bisa NULL jika aksinya adalah update setting global.
    target_merchant_id = Column(UUID(as_uuid=True), ForeignKey('merchants.id', ondelete='SET NULL'), nullable=True, index=True)
    
    # Penjelasan manusiawi (misal: "Menambah saldo Rp 50.000 (Kompensasi Error)")
    details = Column(String, nullable=False)
    
    # Jejak digital untuk pelacakan jika akun admin disusupi
    ip_address = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
