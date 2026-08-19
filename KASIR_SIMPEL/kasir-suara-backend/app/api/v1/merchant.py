from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.transaction import Transaction
from app.models.ledger import BalanceLedger
from app.core.dependencies import get_current_merchant

router = APIRouter(prefix="/api/v1/merchant", tags=["Merchant"])

class ToggleStoreRequest(BaseModel):
    is_open: bool

@router.post("/complete-tutorial")
def complete_tutorial(
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    if current_merchant.is_tutorial_completed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tutorial sudah pernah diselesaikan."
        )

    db.query(Transaction).filter(Transaction.merchant_id == current_merchant.id).delete(synchronize_session=False)

    trial_bonus = 14000
    current_merchant.balance += trial_bonus
    current_merchant.is_tutorial_completed = True
    
    db.add(BalanceLedger(
        merchant_id=current_merchant.id,
        amount=trial_bonus,
        description="Welcome Bonus: Kuota Trial 7 Hari"
    ))
    db.commit()
    
    return {"message": "Tutorial selesai. Selamat berjualan!"}


@router.put("/toggle-store")
def toggle_store_status(
    payload: ToggleStoreRequest,
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Sakelar harian untuk membuka dan menutup warung.
    Hanya bisa diakses oleh Owner atau Staff dengan role Manager.
    """
    # Cek hak delegasi
    if current_merchant.current_role == "staff":
        if not current_merchant.current_staff.is_manager:
            raise HTTPException(
                status_code=403, 
                detail="Akses ditolak. Anda tidak memiliki hak akses manajer untuk membuka/menutup warung."
            )
            
    current_merchant.is_store_open = payload.is_open
    db.commit()
    
    status_text = "DIBUKA" if payload.is_open else "DITUTUP"
    return {"message": f"Status warung berhasil diubah menjadi {status_text}."}
