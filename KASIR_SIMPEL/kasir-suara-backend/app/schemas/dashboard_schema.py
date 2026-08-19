from pydantic import BaseModel
from typing import List

class LedgerItem(BaseModel):
    amount: int
    description: str
    date: str

class DashboardResponse(BaseModel):
    merchant_phone: str
    current_balance: int
    revenue_today: int
    total_orders_today: int
    recent_transactions_count: int

    class Config:
        from_attributes = True
