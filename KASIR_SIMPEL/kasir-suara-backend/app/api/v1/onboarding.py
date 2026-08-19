from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import List

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.product import MerchantProduct, MerchantAlias
from app.models.seed_models import GlobalSeedItem, GlobalSeedAlias
from app.core.dependencies import get_current_merchant

router = APIRouter(prefix="/api/v1/onboarding", tags=["Stealth Onboarding"])

class SeedRequest(BaseModel):
    selected_items: List[str] 

@router.post("/seed", status_code=status.HTTP_201_CREATED)
def seed_merchant_menu(
    payload: SeedRequest, 
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Menanamkan 'bibit' menu ke memori warung dengan harga Rp 0.
    Menarik data variasi ucapan (alias) secara dinamis 
    langsung dari Master Kamus (GlobalSeed) buatan Admin Pusat.
    """
    added_count = 0
    
    for item_name in payload.selected_items:
        existing = db.query(MerchantProduct).filter(
            MerchantProduct.merchant_id == current_merchant.id,
            func.lower(MerchantProduct.canonical_name) == item_name.lower()
        ).first()
        
        if not existing:
            # 1. Buat Menu Kanonikal (Harga Awal Rp 0)
            new_product = MerchantProduct(
                merchant_id=current_merchant.id,
                canonical_name=item_name,
                latest_price=0,
                usage_count=0
            )
            db.add(new_product)
            db.flush() 
            
            # 2. Tarik Kamus Alias dari Database GlobalSeed Pusat
            global_item = db.query(GlobalSeedItem).filter(
                func.lower(GlobalSeedItem.canonical_name) == item_name.lower()
            ).first()
            
            if global_item:
                global_aliases = db.query(GlobalSeedAlias).filter(
                    GlobalSeedAlias.item_id == global_item.id
                ).all()
                
                for ga in global_aliases:
                    new_alias = MerchantAlias(
                        product_id=new_product.id,
                        spoken_name=ga.spoken_name,
                        confidence_score=1.0
                    )
                    db.add(new_alias)
            else:
                # Fallback pencegah error
                new_alias = MerchantAlias(
                    product_id=new_product.id,
                    spoken_name=item_name.lower(),
                    confidence_score=1.0
                )
                db.add(new_alias)
            
            added_count += 1

    db.commit()
    
    # Tandai tutorial selesai
    current_merchant.is_tutorial_completed = True
    db.commit()

    return {"message": "Stealth Onboarding sukses. {} menu bibit ditanamkan.".format(added_count)}
