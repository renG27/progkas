from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
import pytz
from app.db.database import get_db_read
from app.models.merchant import Merchant
from app.models.transaction import Transaction
from app.core.dependencies import get_current_merchant
from app.schemas.dashboard_schema import DashboardResponse

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])

@router.get("/", response_model=DashboardResponse)
def get_daily_dashboard(
    db: Session = Depends(get_db_read),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    jkt_tz = pytz.timezone('Asia/Jakarta')
    today_date = datetime.now(jkt_tz).date()

    # Hitung total omzet (GMV) hari ini
    revenue_today = db.query(func.sum(Transaction.total_amount)).filter(
        Transaction.merchant_id == current_merchant.id,
        func.date(Transaction.created_at) == today_date,
        Transaction.status == 'COMPLETED' # Hanya yang sudah lunas
    ).scalar() or 0

    # Hitung jumlah pesanan hari ini
    orders_count = db.query(Transaction).filter(
        Transaction.merchant_id == current_merchant.id,
        func.date(Transaction.created_at) == today_date
    ).count()

    return {
        "merchant_phone": current_merchant.phone,
        "current_balance": current_merchant.balance,
        "revenue_today": revenue_today,
        "total_orders_today": orders_count,
        "recent_transactions_count": orders_count
    }
