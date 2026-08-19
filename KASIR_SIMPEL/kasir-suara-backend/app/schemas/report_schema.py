from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

class ReportCreate(BaseModel):
    kategori: str = Field(..., description="Kategori keluhan (Printer, Suara, Lainnya)")
    message: str = Field(..., min_length=5, description="Pesan pertama keluhan")
    info_hp_kasir: Optional[str] = None

class ReportReply(BaseModel):
    # Role idealnya didapat dari Token JWT. Kita sediakan di sini untuk fleksibilitas.
    # Isi dengan "kasir" atau "admin"
    role: str 
    message: str = Field(..., min_length=2)

class ReportResponse(BaseModel):
    id: str
    merchant_id: str
    kategori: str
    status: str
    unread_by_merchant: bool
    info_hp_kasir: Optional[str]
    chat_history: List[Dict[str, Any]]
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True # pengganti orm_mode di Pydantic v2
