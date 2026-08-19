import os
import tempfile
from fastapi import APIRouter, Depends, HTTPException, status, Request, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import pytz

from app.db.database import get_db, get_db_read
from app.models.merchant import Merchant, SystemSetting
from app.models.ledger import BalanceLedger
from app.models.audit_log import AdminAuditLog
from app.models.report import MerchantReport 
from app.models.seed_models import GlobalSeedCategory, GlobalSeedItem, GlobalSeedAlias
from app.core.dependencies import verify_admin_token
from app.core.redis_client import redis_client
from app.services import wa_bot_service 

router = APIRouter(
    prefix="/api/v1/admin", 
    tags=["Admin Command Center"],
    dependencies=[Depends(verify_admin_token)]
)

class AdjustBalanceRequest(BaseModel):
    amount: int
    description: str

class SuspendRequest(BaseModel):
    action: str
    reason: str

class PricingUpdateRequest(BaseModel):
    fee_basic: int
    fee_plus: int

class BroadcastRequest(BaseModel):
    message: str

# SCHEMAS UNTUK MASTER KAMUS AI
class SeedCategoryCreate(BaseModel):
    name: str

class SeedItemCreate(BaseModel):
    canonical_name: str

class SeedAliasCreate(BaseModel):
    spoken_name: str


@router.get("/dashboard")
def get_dashboard_metrics(db: Session = Depends(get_db_read)):
    jkt_tz = pytz.timezone('Asia/Jakarta')
    today_date = datetime.now(jkt_tz).date()

    total_merchants = db.query(Merchant).count()
    active_merchants_today = db.query(Merchant).filter(func.date(Merchant.last_deduction_time) == today_date).count()

    revenue_today = db.query(func.sum(BalanceLedger.amount)).filter(
        BalanceLedger.amount < 0,
        func.date(BalanceLedger.created_at) == today_date
    ).scalar() or 0

    topup_today = db.query(func.sum(BalanceLedger.amount)).filter(
        BalanceLedger.amount > 0,
        func.date(BalanceLedger.created_at) == today_date
    ).scalar() or 0

    return {
        "merchants_total": total_merchants,
        "merchants_active_today": active_merchants_today,
        "revenue_today_rp": abs(revenue_today),
        "topup_today_rp": topup_today,
        "server_health": "Healthy"
    }

@router.get("/merchants")
def search_merchants(query: Optional[str] = None, limit: int = 50, db: Session = Depends(get_db_read)):
    db_query = db.query(Merchant)
    if query:
        db_query = db_query.filter(
            or_(
                Merchant.phone.ilike("%{}%".format(query)),
                Merchant.merchant_code.ilike("%{}%".format(query))
            )
        )
    merchants = db_query.order_by(Merchant.id.desc()).limit(limit).all()
    
    return [{
        "id": str(m.id),
        "phone": m.phone,
        "merchant_code": m.merchant_code,
        "tier": m.subscription_tier,
        "status": m.status,
        "balance": m.balance
    } for m in merchants]

@router.post("/merchants/{merchant_id}/adjust-balance")
def adjust_merchant_balance(merchant_id: str, payload: AdjustBalanceRequest, request: Request, db: Session = Depends(get_db), admin_identifier: str = Depends(verify_admin_token)):
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant tidak ditemukan.")

    merchant.balance += payload.amount
    
    ledger_entry = BalanceLedger(merchant_id=merchant.id, amount=payload.amount, description="Admin Adjust: {}".format(payload.description))
    db.add(ledger_entry)
    
    client_ip = request.client.host if request.client else "Unknown"
    audit_entry = AdminAuditLog(admin_identifier=admin_identifier, action="ADJUST_BALANCE", target_merchant_id=merchant.id, details="Nominal: {}. Alasan: {}".format(payload.amount, payload.description), ip_address=client_ip)
    db.add(audit_entry)
    
    db.commit()
    return {"message": "Saldo berhasil dikoreksi dan dicatat ke Audit Log."}

@router.post("/merchants/{merchant_id}/suspend")
def toggle_merchant_status(merchant_id: str, payload: SuspendRequest, request: Request, db: Session = Depends(get_db), admin_identifier: str = Depends(verify_admin_token)):
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant tidak ditemukan.")

    if payload.action not in ["SUSPEND", "ACTIVATE"]:
        raise HTTPException(status_code=400, detail="Aksi tidak valid.")

    new_status = "SUSPENDED" if payload.action == "SUSPEND" else "ACTIVE"
    merchant.status = new_status
    
    client_ip = request.client.host if request.client else "Unknown"
    audit_entry = AdminAuditLog(admin_identifier=admin_identifier, action="MERCHANT_{}".format(new_status), target_merchant_id=merchant.id, details="Alasan: {}".format(payload.reason), ip_address=client_ip)
    db.add(audit_entry)
    
    db.commit()
    return {"message": "Status warung berhasil diubah menjadi {}.".format(new_status)}

# ==========================================
# GLOBAL SETTINGS (PRICING & NOTIFICATIONS)
# ==========================================

@router.put("/settings/pricing")
def update_global_pricing(payload: PricingUpdateRequest, request: Request, db: Session = Depends(get_db), admin_identifier: str = Depends(verify_admin_token)):
    current_basic_str = redis_client.get("global_config:fee_basic")
    current_basic = int(current_basic_str) if current_basic_str else 2000
    
    if payload.fee_basic > current_basic * 5:
        raise HTTPException(status_code=400, detail="Kenaikan tidak wajar (Lebih dari 500%). Harap cek kembali nominal: Rp {}".format(payload.fee_basic))

    for key, value in [("fee_basic", payload.fee_basic), ("fee_plus", payload.fee_plus)]:
        setting = db.query(SystemSetting).filter(SystemSetting.setting_key == key).first()
        if not setting:
            setting = SystemSetting(setting_key=key, setting_value=str(value))
            db.add(setting)
        else:
            setting.setting_value = str(value)

    client_ip = request.client.host if request.client else "Unknown"
    audit_entry = AdminAuditLog(
        admin_identifier=admin_identifier, 
        action="UPDATE_PRICING_SILENT", 
        target_merchant_id=None,
        details="Harga baru disave diam-diam: Basic={}, Plus={}.".format(payload.fee_basic, payload.fee_plus), 
        ip_address=client_ip
    )
    db.add(audit_entry)
    db.commit()

    redis_client.set("global_config:fee_basic", payload.fee_basic)
    redis_client.set("global_config:fee_plus", payload.fee_plus)

    return {"message": "Harga baru berhasil disimpan ke Database dan disinkronisasi ke Redis secara diam-diam."}

@router.post("/settings/broadcast")
def broadcast_price_update(payload: BroadcastRequest, request: Request, db: Session = Depends(get_db), admin_identifier: str = Depends(verify_admin_token)):
    db.query(Merchant).update({"has_acknowledged_new_price": False})

    client_ip = request.client.host if request.client else "Unknown"
    audit_entry = AdminAuditLog(
        admin_identifier=admin_identifier, 
        action="BROADCAST_PRICING", 
        target_merchant_id=None,
        details="Broadcast dikirim ke semua warung: {}".format(payload.message), 
        ip_address=client_ip
    )
    db.add(audit_entry)
    db.commit()

    success_count = wa_bot_service.broadcast_to_owners(db, payload.message)
    return {"message": "Pengumuman berhasil disebar. Pop-up PWA aktif, dan {} pesan WA sedang dikirim.".format(success_count)}

# ==========================================
# PUSAT BANTUAN (IN-APP SUPPORT TICKETS)
# ==========================================
@router.get("/reports")
def get_all_reports(db: Session = Depends(get_db_read)):
    reports = db.query(MerchantReport).order_by(
        MerchantReport.status.asc(),
        MerchantReport.created_at.desc()
    ).limit(50).all()
    
    return reports

# ==========================================
# 5. AI PLAYGROUND (LAB DIAGNOSTIK INTERNAL)
# ==========================================
@router.post("/ai/playground")
async def ai_playground_test(audio: UploadFile = File(...), db: Session = Depends(get_db)):
    from app.services import ai_engine

    file_size = 0
    with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as tmp_file:
        tmp_path = tmp_file.name
        while chunk := await audio.read(1024 * 50):
            file_size += len(chunk)
            if file_size > 500 * 1024:
                os.remove(tmp_path)
                raise HTTPException(status_code=400, detail="File terlalu besar untuk Playground (Maks 500KB).")
            tmp_file.write(chunk)

    try:
        test_merchant = db.query(Merchant).first()
        test_id = str(test_merchant.id) if test_merchant else "DUMMY_ID"
        
        xray_result = await ai_engine.process_voice_order(tmp_path, db, test_id, verbose=True)
        return xray_result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

# ==========================================
# MASTER KAMUS AI (BANK MENU) ENDPOINTS
# ==========================================

@router.get("/seeds/categories")
def get_seed_categories(db: Session = Depends(get_db_read)):
    categories = db.query(GlobalSeedCategory).order_by(GlobalSeedCategory.name.asc()).all()
    result = []
    for cat in categories:
        total_items = db.query(GlobalSeedItem).filter(GlobalSeedItem.category_id == cat.id).count()
        result.append({
            "id": str(cat.id),
            "name": cat.name,
            "total_items": total_items
        })
    return result

@router.post("/seeds/categories")
def create_seed_category(payload: SeedCategoryCreate, db: Session = Depends(get_db)):
    existing = db.query(GlobalSeedCategory).filter(func.lower(GlobalSeedCategory.name) == payload.name.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Kategori dengan nama tersebut sudah ada.")
        
    new_cat = GlobalSeedCategory(name=payload.name)
    db.add(new_cat)
    db.commit()
    return {"message": "Kategori berhasil dibuat."}

@router.delete("/seeds/categories/{category_id}")
def delete_seed_category(category_id: str, db: Session = Depends(get_db)):
    cat = db.query(GlobalSeedCategory).filter(GlobalSeedCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan.")
        
    db.delete(cat)
    db.commit()
    return {"message": "Kategori dan seluruh isinya berhasil dihapus."}

@router.get("/seeds/categories/{category_id}/items")
def get_seed_items(category_id: str, db: Session = Depends(get_db_read)):
    items = db.query(GlobalSeedItem).filter(GlobalSeedItem.category_id == category_id).order_by(GlobalSeedItem.canonical_name.asc()).all()
    result = []
    for item in items:
        aliases = db.query(GlobalSeedAlias).filter(GlobalSeedAlias.item_id == item.id).all()
        result.append({
            "id": str(item.id),
            "canonical_name": item.canonical_name,
            "aliases": [{"id": str(a.id), "spoken_name": a.spoken_name} for a in aliases]
        })
    return result

@router.post("/seeds/categories/{category_id}/items")
def create_seed_item(category_id: str, payload: SeedItemCreate, db: Session = Depends(get_db)):
    existing = db.query(GlobalSeedItem).filter(
        GlobalSeedItem.category_id == category_id,
        func.lower(GlobalSeedItem.canonical_name) == payload.canonical_name.lower()
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Item dengan nama induk tersebut sudah ada di kategori ini.")
        
    new_item = GlobalSeedItem(category_id=category_id, canonical_name=payload.canonical_name)
    db.add(new_item)
    db.flush()
    
    default_alias = GlobalSeedAlias(item_id=new_item.id, spoken_name=payload.canonical_name.lower())
    db.add(default_alias)
    db.commit()
    
    return {"message": "Item berhasil ditambahkan."}

@router.delete("/seeds/items/{item_id}")
def delete_seed_item(item_id: str, db: Session = Depends(get_db)):
    item = db.query(GlobalSeedItem).filter(GlobalSeedItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item tidak ditemukan.")
        
    db.delete(item)
    db.commit()
    return {"message": "Item berhasil dihapus."}

@router.post("/seeds/items/{item_id}/aliases")
def create_seed_alias(item_id: str, payload: SeedAliasCreate, db: Session = Depends(get_db)):
    existing = db.query(GlobalSeedAlias).filter(
        GlobalSeedAlias.item_id == item_id,
        func.lower(GlobalSeedAlias.spoken_name) == payload.spoken_name.lower()
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Alias/Panggilan tersebut sudah terdaftar pada item ini.")
        
    new_alias = GlobalSeedAlias(item_id=item_id, spoken_name=payload.spoken_name.lower())
    db.add(new_alias)
    db.commit()
    
    return {"message": "Alias berhasil ditambahkan."}

@router.delete("/seeds/aliases/{alias_id}")
def delete_seed_alias(alias_id: str, db: Session = Depends(get_db)):
    alias = db.query(GlobalSeedAlias).filter(GlobalSeedAlias.id == alias_id).first()
    if not alias:
        raise HTTPException(status_code=404, detail="Alias tidak ditemukan.")
        
    db.delete(alias)
    db.commit()
    return {"message": "Alias berhasil dihapus."}
