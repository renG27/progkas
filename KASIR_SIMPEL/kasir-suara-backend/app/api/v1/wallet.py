from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.ledger import BalanceLedger
from app.core.dependencies import get_current_merchant

router = APIRouter(prefix="/api/v1/wallet", tags=["Wallet"])

@router.get("/history")
def get_wallet_history(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    # Ambil 20 mutasi terakhir dari yang paling baru
    ledgers = db.query(BalanceLedger).filter(
        BalanceLedger.merchant_id == current_merchant.id
    ).order_by(BalanceLedger.created_at.desc()).limit(limit).all()

    history = []
    for row in ledgers:
        history.append({
            "id": str(row.id),
            "amount": row.amount,
            "type": "IN" if row.amount > 0 else "OUT",
            "description": row.description,
            "created_at": row.created_at.strftime("%Y-%m-%d %H:%M")
        })

    return {
        "current_balance": current_merchant.balance,
        "history": history
    }
