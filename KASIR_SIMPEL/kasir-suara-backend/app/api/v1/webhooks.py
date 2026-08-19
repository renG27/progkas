import os
import hmac
import hashlib
import json
from fastapi import APIRouter, Depends, Request, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.invoice import TopUpInvoice
from app.models.ledger import BalanceLedger
from app.core.config import settings

router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks"])

TRIPAY_PRIVATE_KEY = os.getenv("TRIPAY_PRIVATE_KEY", "YOUR_TRIPAY_PRIVATE_KEY")

def verify_tripay_signature(raw_body: bytes, signature: str) -> bool:
    """Memverifikasi keaslian webhook dari server Tripay menggunakan HMAC-SHA256."""
    generated_signature = hmac.new(
        TRIPAY_PRIVATE_KEY.encode(),
        raw_body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(generated_signature, signature)

@router.post("/tripay/callback")
async def tripay_callback(request: Request, db: Session = Depends(get_db)):
    # 1. Ambil Signature dari Header
    tripay_signature = request.headers.get("Tripay-Signature")
    if not tripay_signature:
        raise HTTPException(status_code=400, detail="Missing Signature")

    # 2. Ambil Body Mentah (Raw Body) untuk validasi HMAC
    raw_body = await request.body()
    if not verify_tripay_signature(raw_body, tripay_signature):
        raise HTTPException(status_code=403, detail="Invalid Signature")

    # 3. Parse JSON Body
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON Payload")

    # Ambil data kunci dari payload Tripay
    reference = payload.get("merchant_ref") # Ini merujuk ke reference_id di tabel kita
    tripay_status = payload.get("status")
    total_amount = payload.get("total_amount")

    if not reference or not tripay_status:
        return {"success": False, "message": "Incomplete payload"}

    # ==========================================
    # DOUBLE GUARDIAN: PESSIMISTIC LOCK (Lapis 1)
    # ==========================================
    # .with_for_update() secara fisik menggembok baris ini di PostgreSQL.
    # Jika 3 webhook masuk di milidetik yang sama, request ke-2 dan ke-3 
    # akan tertahan di baris ini sampai request ke-1 selesai melakukan db.commit().
    invoice = db.query(TopUpInvoice).filter(
        TopUpInvoice.reference_id == reference
    ).with_for_update().first()

    if not invoice:
        # Kembalikan 200 agar Tripay tidak mengulang webhook untuk invoice yang tidak valid
        return {"success": False, "message": "Invoice not found"}

    # ==========================================
    # DOUBLE GUARDIAN: IDEMPOTENCY CHECK (Lapis 2)
    # ==========================================
    if invoice.status == "PAID":
        # Request ke-2 dan ke-3 yang lolos dari antrean akan jatuh di sini.
        # Kembalikan HTTP 200 (OK) agar dasbor Tripay tidak mencatat error.
        return {"success": True, "message": "Already processed"}

    # Proses Pembayaran jika status dari Tripay adalah PAID (Berhasil)
    if tripay_status.upper() == "PAID":
        try:
            # A. Ubah Status Invoice
            invoice.status = "PAID"
            
            # B. Tarik data Merchant
            merchant = db.query(Merchant).filter(Merchant.id == invoice.merchant_id).first()
            if not merchant:
                raise ValueError("Merchant not found")

            # C. Tambahkan Saldo
            merchant.balance += int(total_amount)

            # D. Catat di Buku Besar (Balance Ledger)
            # Karena ada UniqueConstraint di model Ledger, ini otomatis kebal dari mutasi ganda (Lapis 3)
            new_ledger = BalanceLedger(
                merchant_id=merchant.id,
                amount=int(total_amount),
                type="IN",
                description="Top Up Kuota via Tripay",
                reference_id=reference # Digunakan untuk constraint fisik
            )
            db.add(new_ledger)

            # E. Eksekusi ATOMIC TRANSACTION (Lapis 4)
            # Jika salah satu dari A, B, C, atau D gagal, semuanya digagalkan (rollback).
            # Setelah baris ini dieksekusi, gembok Pessimistic Lock dilepas.
            db.commit()

        except Exception as e:
            db.rollback()
            # Lempar error 500 agar Tripay mencoba mengirim ulang webhook (karena ini error internal server kita)
            raise HTTPException(status_code=500, detail=str(e))
    
    # Jika statusnya FAILED atau EXPIRED dari Tripay
    elif tripay_status.upper() in ["FAILED", "EXPIRED"]:
        invoice.status = tripay_status.upper()
        db.commit()

    return {"success": True, "message": "Webhook processed successfully"}
