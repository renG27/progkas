import re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import List

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.product import MerchantProduct, MerchantAlias
from app.models.seed_models import GlobalSeedCategory, GlobalSeedItem, GlobalSeedAlias
from app.core.dependencies import get_current_merchant
from app.core.redis_client import redis_client

router = APIRouter(prefix="/api/v1/catalog", tags=["Catalog & Anchor"])

class ImportSeedRequest(BaseModel):
    selected_items: List[str]

@router.post("/bulk-add")
def bulk_add_catalog(
    payload: dict, 
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Memecah teks mentah input borongan menggunakan Regex,
    Menjadikannya Paku Bumi di Produk Induk & Kamus Alias AI,
    serta mereset Cache LLM warung tersebut secara instan.
    """
    raw_text = payload.get("text", "")
    if not raw_text:
        raise HTTPException(status_code=400, detail="Teks input borongan tidak boleh kosong.")

    lines = raw_text.split('\n')
    
    # Pola Fleksibel: Menangkap Nama Barang (kiri) dan Harga Angka Murni (kanan)
    # Dipisah oleh tanda sama dengan (=), minus (-), atau titik dua (:)
    pattern = re.compile(r"^(.*?)\s*[:=\-]\s*(\d+)$")
    added = 0
    
    for line in lines:
        match = pattern.match(line.strip())
        if match:
            item_name = match.group(1).strip()
            item_price = int(match.group(2))
            
            # Cek duplikasi: Hindari menumpuk induk yang sama
            existing_product = db.query(MerchantProduct).filter(
                MerchantProduct.merchant_id == current_merchant.id,
                func.lower(MerchantProduct.canonical_name) == item_name.lower()
            ).first()

            if not existing_product:
                # 1. Suntik ke Induk (Tabel Map)
                product = MerchantProduct(
                    merchant_id=current_merchant.id,
                    canonical_name=item_name,
                    latest_price=item_price,
                    usage_count=5 # Bobot Kasta Tinggi (Paku Bumi Mapan)
                )
                db.add(product)
                db.flush() # Mendapatkan ID produk seketika
                
                # 2. Suntik ke Alias (Kamus AI)
                alias = MerchantAlias(
                    product_id=product.id,
                    spoken_name=item_name.lower(),
                    confidence_score=1.0 # God Mode Mutlak
                )
                db.add(alias)
                added += 1
            else:
                # Jika barang sudah ada, cukup update paku harga terakhirnya
                existing_product.latest_price = item_price
                db.add(existing_product)
                
    db.commit()
    
    # Hapus semua memori Cache AI milik warung ini agar AI langsung mereset
    # pengetahuannya dengan kamus yang baru diinput.
    redis_pattern = "kasir:llm_cache:*_{}_*".format(current_merchant.id)
    for key in redis_client.scan_iter(redis_pattern):
        redis_client.delete(key)
    
    return {"status": "success", "added": added}


@router.get("/")
def get_catalog(
    limit: int = 20, 
    offset: int = 0, 
    search: str = Query("", description="Kata kunci pencarian nama barang"),
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Menarik daftar rekapan dengan metode Infinite Scrolling.
    Pencarian diproses langsung di level Database agar DOM browser tidak hang.
    """
    query = db.query(MerchantProduct).filter(MerchantProduct.merchant_id == current_merchant.id)
    
    if search:
        search_term = "%{}%".format(search)
        query = query.filter(MerchantProduct.canonical_name.ilike(search_term))
        
    total_items = query.count()
    products = query.order_by(MerchantProduct.canonical_name.asc()).offset(offset).limit(limit).all()
    
    data = []
    for p in products:
        data.append({
            "id": str(p.id),
            "name": p.canonical_name,
            "price": p.latest_price,
            "usage_count": p.usage_count
        })
        
    return {"data": data, "total": total_items}


# ==========================================
# ENDPOINT BANK MENU (MASTER KAMUS AI)
# ==========================================

@router.get("/seeds/categories")
def get_bank_menu_categories(
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Menampilkan daftar "Bank Menu" (Kategori) yang tersedia dari pusat.
    """
    categories = db.query(GlobalSeedCategory).order_by(GlobalSeedCategory.name.asc()).all()
    return [{"id": str(c.id), "name": c.name} for c in categories]


@router.get("/seeds/categories/{category_id}/items")
def get_bank_menu_items(
    category_id: str, 
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Menampilkan item-item di dalam satu kategori Bank Menu.
    """
    items = db.query(GlobalSeedItem).filter(
        GlobalSeedItem.category_id == category_id
    ).order_by(GlobalSeedItem.canonical_name.asc()).all()
    
    return [{"id": str(i.id), "canonical_name": i.canonical_name} for i in items]


@router.post("/seeds/import")
def import_seed_items(
    payload: ImportSeedRequest, 
    db: Session = Depends(get_db), 
    current_merchant: Merchant = Depends(get_current_merchant)
):
    """
    Menyedot item yang dicentang Bos dari tabel GlobalSeed 
    ke tabel MerchantProduct (dengan harga 0) & MerchantAlias.
    """
    added_count = 0
    
    for item_name in payload.selected_items:
        existing = db.query(MerchantProduct).filter(
            MerchantProduct.merchant_id == current_merchant.id,
            func.lower(MerchantProduct.canonical_name) == item_name.lower()
        ).first()

        if not existing:
            # Cari item ini di Master Kamus Pusat
            global_item = db.query(GlobalSeedItem).filter(
                func.lower(GlobalSeedItem.canonical_name) == item_name.lower()
            ).first()
            
            # Buat produk di warung dengan harga Rp 0
            new_product = MerchantProduct(
                merchant_id=current_merchant.id,
                canonical_name=item_name,
                latest_price=0,
                usage_count=0
            )
            db.add(new_product)
            db.flush() 

            # Suntikkan semua variasi aliasnya dari Master Kamus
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
                # Fallback pengaman jika item tidak punya alias di Master
                new_alias = MerchantAlias(
                    product_id=new_product.id,
                    spoken_name=item_name.lower(),
                    confidence_score=1.0
                )
                db.add(new_alias)

            added_count += 1
            
    db.commit()
    
    # Reset cache LLM agar segera pintar
    redis_pattern = "kasir:llm_cache:*_{}_*".format(current_merchant.id)
    for key in redis_client.scan_iter(redis_pattern):
        redis_client.delete(key)
        
    return {"added": added_count, "message": "Import berhasil. AI warung Anda telah diperbarui."}
