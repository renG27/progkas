import os
import uuid
from datetime import datetime, timedelta
import pytz
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.transaction import Transaction, TransactionItem
from app.core.dependencies import get_current_merchant
from app.core.queue import voice_queue
from app.services import billing_service, sync_service, sig_extractor, vad_service
from app.core.redis_client import redis_client

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])

VOICE_UPLOAD_DIR = os.getenv("VOICE_UPLOAD_DIR", "/app/voice_uploads")

# ==========================================
# SKEMA REQUEST BANTUAN
# ==========================================
class PaymentRequest(BaseModel):
    payment_method: str # "TUNAI" atau "QRIS"

class LearnRequest(BaseModel):
    spoken_name: str
    corrected_name: str
    price: int


# ==========================================
# UTILITAS PERTAHANAN (ANTI-OOM & ANTI-SPAM)
# ==========================================
async def _save_audio_to_shared_volume(audio: UploadFile) -> str:
    os.makedirs(VOICE_UPLOAD_DIR, exist_ok=True)
    audio_path = os.path.join(VOICE_UPLOAD_DIR, f"{uuid.uuid4()}.webm")
    
    file_size = 0
    with open(audio_path, "wb") as f:
        while chunk := await audio.read(1024 * 50):
            file_size += len(chunk)
            if file_size > 1024 * 1024: 
                os.remove(audio_path)
                raise HTTPException(status_code=413, detail="File terlalu besar. Maksimal 1MB.")
            f.write(chunk)
            
    return audio_path

def _check_and_heal_voice_queue(db: Session, merchant: Merchant):
    jkt_tz = pytz.timezone('Asia/Jakarta')
    timeout_threshold = datetime.now(jkt_tz) - timedelta(minutes=2)
    
    db.query(Transaction).filter(
        Transaction.merchant_id == merchant.id,
        Transaction.status == "PROCESSING",
        Transaction.created_at < timeout_threshold
    ).update({
        "status": "FAILED", 
        "error_message": "Timeout sistem. Silakan coba lagi."
    }, synchronize_session=False)
    db.commit()

    active_jobs = db.query(Transaction).filter(
        Transaction.merchant_id == merchant.id,
        Transaction.status == "PROCESSING"
    ).count()

    max_allowed = 4 if merchant.subscription_tier == "PLUS" else 2
    if active_jobs >= max_allowed:
        raise HTTPException(
            status_code=429, 
            detail="Semua kasir sedang memproses suara. Tunggu beberapa detik."
        )


# ==========================================
# 0. ENDPOINT PESANAN AKTIF
# ==========================================
@router.get("/active")
def get_active_orders(db: Session = Depends(get_db), current_merchant: Merchant = Depends(get_current_merchant)):
    transactions = db.query(Transaction).filter(
        Transaction.merchant_id == current_merchant.id,
        Transaction.status == "ACTIVE"
    ).order_by(Transaction.created_at.desc()).all()
    
    result = []
    for trx in transactions:
        items = db.query(TransactionItem).filter(TransactionItem.transaction_id == trx.id).all()
        item_list = [{"item_name": i.item_name, "qty": i.qty, "price": i.price, "note": i.note} for i in items]
        
        result.append({
            "id": str(trx.id),
            "total_amount": trx.total_amount,
            "items": item_list
        })
        
    return result


# ==========================================
# 1. ENDPOINT KASIR UTAMA
# ==========================================
@router.post("/voice", status_code=status.HTTP_202_ACCEPTED)
async def create_order_from_voice(
    audio: UploadFile = File(...),
    x_client_request_id: str = Header(...), # 🛡️ HEADER IDEMPOTENCY DARI PWA
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    # ==========================================
    # 🛡️ THE IDEMPOTENCY VAULT (ANTI PHANTOM REPLAY)
    # ==========================================
    idempotency_key = f"idempotency:{current_merchant.id}:{x_client_request_id}"
    
    # Redis set nx=True hanya akan mengembalikan True jika key belum pernah ada
    is_new_request = redis_client.set(idempotency_key, "PENDING", nx=True, ex=600) # TTL 10 Menit
    
    if not is_new_request:
        saved_tx_id = redis_client.get(idempotency_key)
        return {
            "message": "Duplicate request intercepted. Idempotency Vault active.",
            "transaction_id": saved_tx_id if saved_tx_id != "PENDING" else None,
            "status": "PROCESSING"
        }

    _check_and_heal_voice_queue(db, current_merchant)
    billing_service.check_and_deduct_quota(db, current_merchant)

    try:
        audio_path = await _save_audio_to_shared_volume(audio)
    except HTTPException as e:
        redis_client.delete(idempotency_key) 
        raise e
    except Exception:
        redis_client.delete(idempotency_key)
        raise HTTPException(status_code=500, detail="Gagal membaca file audio dari perangkat.")

    # ==========================================
    # 🛡️ THE SPECTRAL VAD GATE (ANTI-SPAM AUDIO)
    # ==========================================
    if not vad_service.is_human_voice_present(audio_path):
        os.remove(audio_path) # Buang file sampah dari hardisk
        redis_client.delete(idempotency_key) # Bebaskan kunci agar kasir bisa segera mengulang
        # Kembalikan HTTP 400 dengan pesan ramah untuk dirender di PWA
        raise HTTPException(
            status_code=400, 
            detail="Suara kurang jelas atau terlalu bising. Yuk, coba dekatkan HP Anda!"
        )

    # Transaksi lolos VAD, buat di Database
    new_trx = Transaction(
        merchant_id=current_merchant.id,
        total_amount=0,
        status="PROCESSING"
    )
    db.add(new_trx)
    db.commit()
    db.refresh(new_trx)

    # Update Vault dengan ID Transaksi riil
    redis_client.set(idempotency_key, str(new_trx.id), ex=600)

    voice_queue.enqueue(
        "app.services.voice_tasks.process_new_voice_order_job",
        str(new_trx.id),
        audio_path,
        str(current_merchant.id),
        job_timeout=15
    )

    return {
        "message": "Audio diterima, sedang diproses AI.",
        "transaction_id": str(new_trx.id),
        "status": "PROCESSING"
    }


# ==========================================
# 2. ENDPOINT PELUNASAN (THE STATE FREEZE)
# ==========================================
@router.put("/{transaction_id}/complete", status_code=status.HTTP_200_OK)
def complete_order(
    transaction_id: str,
    payload: PaymentRequest,
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    # Lapis 1: Gembok baris transaksi ini agar eksekusi worker AI menunggu
    transaction = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.merchant_id == current_merchant.id
    ).with_for_update().first()

    if not transaction:
        raise HTTPException(status_code=404, detail="Pesanan tidak ditemukan.")
        
    if transaction.status == "COMPLETED":
        raise HTTPException(status_code=400, detail="Pesanan ini baru saja dilunasi oleh kasir lain.")

    transaction.status = "COMPLETED"
    transaction.payment_method = payload.payment_method
    
    db.commit()

    sync_service.mark_data_updated(current_merchant.id)
    return {"message": "Pesanan berhasil dilunasi."}


# ==========================================
# 3. ENDPOINT PEMBELAJARAN AI
# ==========================================
@router.post("/learn", status_code=status.HTTP_200_OK)
def learn_from_correction(
    payload: LearnRequest,
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    is_manager_action = True
    if hasattr(current_merchant, "current_role") and current_merchant.current_role == "staff":
        if hasattr(current_merchant, "current_staff"):
            is_manager_action = current_merchant.current_staff.is_manager
        else:
            is_manager_action = False

    sig_extractor.log_feedback_and_train_graph(
        db=db,
        merchant_id=str(current_merchant.id),
        spoken_text=payload.spoken_name,
        resolved_text=payload.corrected_name,
        action="CORRECTED",
        is_manager=is_manager_action
    )
    
    return {"message": "Kamus berhasil diperbarui. AI semakin pintar!"}


# ==========================================
# 4. ENDPOINT UPDATE PESANAN (PRE-FREEZE CHECK)
# ==========================================
@router.put("/{transaction_id}/voice-update", status_code=status.HTTP_202_ACCEPTED)
async def update_order_from_voice(
    transaction_id: str,
    audio: UploadFile = File(...),
    x_client_request_id: str = Header(...), # 🛡️ HEADER IDEMPOTENCY DARI PWA
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    idempotency_key = f"idempotency:{current_merchant.id}:{transaction_id}:{x_client_request_id}"
    
    is_new_request = redis_client.set(idempotency_key, "PENDING", nx=True, ex=600)
    
    if not is_new_request:
        return {
            "message": "Duplicate update request intercepted. Idempotency Vault active.",
            "transaction_id": transaction_id,
            "status": "PROCESSING"
        }

    _check_and_heal_voice_queue(db, current_merchant)

    # Gembok saat mengecek status agar tidak lolos saat milidetik pelunasan
    transaction = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.merchant_id == current_merchant.id
    ).with_for_update().first()

    if not transaction:
        redis_client.delete(idempotency_key)
        raise HTTPException(status_code=404, detail="Pesanan tidak ditemukan.")
        
    if transaction.status == "COMPLETED":
        redis_client.delete(idempotency_key)
        raise HTTPException(status_code=400, detail="Pesanan sudah lunas, tidak bisa diedit.")

    try:
        audio_path = await _save_audio_to_shared_volume(audio)
    except HTTPException as e:
        redis_client.delete(idempotency_key)
        raise e
    except Exception:
        redis_client.delete(idempotency_key)
        raise HTTPException(status_code=500, detail="Gagal membaca file audio dari perangkat.")

    # ==========================================
    # 🛡️ THE SPECTRAL VAD GATE (UNTUK SMART EDIT)
    # ==========================================
    if not vad_service.is_human_voice_present(audio_path):
        os.remove(audio_path)
        redis_client.delete(idempotency_key)
        # Buka kunci transaksi yang tadinya digembok
        db.rollback() 
        raise HTTPException(
            status_code=400, 
            detail="Suara kurang jelas atau terlalu bising. Yuk, coba dekatkan HP Anda!"
        )

    transaction.status = "PROCESSING"
    db.commit()

    # Update Vault state
    redis_client.set(idempotency_key, "PROCESSED", ex=600)

    voice_queue.enqueue(
        "app.services.voice_tasks.process_voice_update_job",
        str(transaction.id),
        audio_path,
        str(current_merchant.id),
        job_timeout=15
    )

    return {
        "message": "Audio update diterima, sedang diproses AI.",
        "transaction_id": str(transaction.id),
        "status": "PROCESSING"
    }
# ==========================================
# 5. ENDPOINT PEMBATALAN (CANCEL ORDER)
# ==========================================
@router.delete("/{transaction_id}/cancel", status_code=status.HTTP_200_OK)
def cancel_order(
    transaction_id: str,
    db: Session = Depends(get_db),
    current_merchant: Merchant = Depends(get_current_merchant)
):
    # Lapis 1: Gembok baris transaksi (Pessimistic Lock)
    transaction = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.merchant_id == current_merchant.id
    ).with_for_update().first()
        
    if not transaction:
        raise HTTPException(status_code=404, detail="Pesanan tidak ditemukan.")
            
    # Mencegah pembatalan pesanan yang sudah lunas (uang sudah masuk laci)
    if transaction.status == "COMPLETED":
        raise HTTPException(
            status_code=400, 
            detail="Pesanan sudah lunas. Gunakan fitur Retur jika terjadi kesalahan."
        )
            
    # Ubah status menjadi batal alih-alih menghapus (DROP) dari database
    transaction.status = "CANCELLED"
        
    db.commit()
        
    # Beri sinyal ke PWA agar pesanan ini langsung hilang dari layar kasir
    sync_service.mark_data_updated(current_merchant.id)
        
    return {"message": "Pesanan berhasil dibatalkan."}
