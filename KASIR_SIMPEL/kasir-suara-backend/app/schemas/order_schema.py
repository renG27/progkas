from pydantic import BaseModel, Field
from typing import List, Optional

class ParsedItem(BaseModel):
    item_name: str
    qty: int
    price: int  # Harga satuan murni
    note: Optional[str] = None

class OrderResult(BaseModel):
    customer_name: Optional[str] = None
    items: List[ParsedItem]
    total_amount: int  # Grand total
    
    # Indikator AI untuk UI/UX PWA
    confidence_score: float = Field(default=1.0, description="Nilai kepercayaan AI (0.0 - 1.0)")
    needs_confirmation: bool = Field(default=False, description="True jika butuh konfirmasi kasir")
    
    # NEW: Indikator transisi otomatis Sticky Checkout (CASH, QRIS, atau NONE)
    payment_intent: str = Field(default="NONE", description="Niat pembayaran: CASH, QRIS, atau NONE")
