from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.merchant import Merchant, SystemSetting
from app.models.ledger import BalanceLedger
from app.models.session import ActiveSession
from app.core.redis_client import redis_client

PASS_DURATION_SECONDS = 86400  # 24 Jam

def get_dynamic_fees(db: Session):
    """
    Menarik konfigurasi harga dari Redis agar secepat kilat.
    Jika Redis kosong, ambil dari database dan simpan kembali ke Redis.
    """
    fee_basic_str = redis_client.get("global_config:fee_basic")
    fee_plus_str = redis_client.get("global_config:fee_plus")

    if fee_basic_str is None or fee_plus_str is None:
        # Fallback ke Database jika Redis kosong (amnesia)
        db_basic = db.query(SystemSetting).filter(SystemSetting.setting_key == "fee_basic").first()
        db_plus = db.query(SystemSetting).filter(SystemSetting.setting_key == "fee_plus").first()
        
        fee_basic = int(db_basic.setting_value) if db_basic else 2000
        fee_plus = int(db_plus.setting_value) if db_plus else 4000

        # Segera obati amnesia Redis
        redis_client.set("global_config:fee_basic", fee_basic)
        redis_client.set("global_config:fee_plus", fee_plus)
    else:
        fee_basic = int(fee_basic_str)
        fee_plus = int(fee_plus_str)

    return fee_basic, fee_plus

# ==========================================
# 1. PINTU GERBANG API (THE GATEKEEPER)
# ==========================================
def check_billing_access(db: Session, merchant: Merchant):
    """
    Dipanggil oleh endpoint /voice di FastAPI.
    Tugasnya HANYA mengecek otorisasi, TIDAK memotong saldo (Anti-Expensive Cough).
    Sangat ringan karena mengandalkan Redis.
    """
    if not merchant.is_tutorial_completed:
        return

    # 1. NEGATIVE CACHING (Anti Zero-Balance DDoS)
    # Jika Redis bilang warung ini miskin, tolak instan tanpa menyentuh DB
    negative_key = f"blocked_no_balance:{merchant.id}"
    if redis_client.get(negative_key):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Saldo habis. Silakan Top-Up kuota untuk kembali menggunakan AI."
        )

    # 2. FAST-LANE CACHING (Tiket 24 Jam Aktif)
    active_key = f"tier_active:{merchant.id}"
    if redis_client.get(active_key):
        return  # Lolos instan!

    # 3. REHYDRATION (Anti Redis Amnesia)
    # Jika Redis kosong (karena restart/amnesia), kita cek kebenaran di DB (objek merchant)
    now = datetime.now(timezone.utc)
    if merchant.last_deduction_time:
        expiry_time = merchant.last_deduction_time + timedelta(seconds=PASS_DURATION_SECONDS)
        if now < expiry_time:
            # Ternyata argo 24 jam masih jalan! Redis saja yang lupa.
            # Kita sembuhkan Redis (Rehydrate) dengan sisa waktunya.
            remaining_seconds = int((expiry_time - now).total_seconds())
            if remaining_seconds > 0:
                redis_client.set(active_key, "TRUE", ex=remaining_seconds)
                return  # Lolos!

    # 4. PRE-FLIGHT CHECK (Cek kecukupan saldo sebelum masuk antrean AI)
    # Argo sudah mati atau belum pernah aktif. Pastikan saldo cukup untuk bayar NANTI.
    fee_basic, _ = get_dynamic_fees(db)
    
    if merchant.balance < fee_basic:
        # Kunci di daftar hitam Redis selama 5 menit agar DB tidak di-DDoS
        redis_client.set(negative_key, "TRUE", ex=300)
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Saldo tidak cukup (Sisa: Rp {merchant.balance}). Top-Up segera."
        )
    
    # Lolos! API mengizinkan audio masuk ke antrean Worker. Saldo BELUM dipotong.


# ==========================================
# 2. EKSEKUSI PEMOTONGAN (THE ESCROW CAPTURE)
# ==========================================
def execute_postpaid_deduction(db: Session, merchant_id: str):
    """
    Dipanggil oleh Worker (voice_tasks.py) HANYA jika AI berhasil memproses JSON pesanan.
    Di sinilah Pessimistic Lock dan pemotongan mutlak terjadi berdasarkan Opsi B (Harga saat argo habis).
    """
    now = datetime.now(timezone.utc)

    # TARGETED PESSIMISTIC LOCK
    # Mencegah TOCTOU Attack jika 5 worker mencoba memotong di milidetik yang sama
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).with_for_update().first()
    if not merchant or not merchant.is_tutorial_completed:
        return

    # RACE CONDITION DEFENSE (Cek ulang waktu kedaluwarsa setelah digembok)
    if merchant.last_deduction_time:
        expiry_time = merchant.last_deduction_time + timedelta(seconds=PASS_DURATION_SECONDS)
        if now < expiry_time:
            # Worker lain sudah memotong saldo beberapa milidetik yang lalu.
            # Jangan potong ganda. Cukup rehidrasi Redis dan batalkan pemotongan.
            remaining_seconds = int((expiry_time - now).total_seconds())
            redis_client.set(f"tier_active:{merchant.id}", "TRUE", ex=remaining_seconds)
            return

    # Tarik tarif yang berlaku tepat pada detik ini (Opsi B: Siklus 24 Jam)
    fee_basic, fee_plus = get_dynamic_fees(db)

    # Tentukan Biaya Saat Ini
    current_fee = fee_plus if merchant.subscription_tier == "PLUS" else fee_basic

    # AUTO-DOWNGRADE (Penyelamatan Saldo jika tidak cukup untuk PLUS)
    if merchant.balance < current_fee:
        if merchant.subscription_tier == "PLUS" and merchant.balance >= fee_basic:
            # Turun kasta ke BASIC
            merchant.subscription_tier = "BASIC"
            current_fee = fee_basic
            
            # Tendang semua sesi staf karena kembali ke paket Solo
            db.query(ActiveSession).filter(
                ActiveSession.merchant_id == merchant.id,
                ActiveSession.staff_id.isnot(None)
            ).delete(synchronize_session=False)
        else:
            # Edge-case ekstrem: Saldo mendadak dikosongkan Admin saat audio sedang diproses AI
            redis_client.set(f"blocked_no_balance:{merchant.id}", "TRUE", ex=300)
            raise ValueError("Saldo habis sebelum sempat terpotong.")

    # EKSEKUSI PEMOTONGAN MUTLAK
    merchant.balance -= current_fee
    merchant.last_deduction_time = now

    tier_label = "Paket PLUS (Tim)" if current_fee == fee_plus else "Paket BASIC (Solo)"
    ledger_entry = BalanceLedger(
        merchant_id=merchant.id,
        amount=-current_fee,
        description=f"Tiket AI 24 Jam - {tier_label}"
    )
    db.add(ledger_entry)

    # 5. PASANG GEMBOK REDIS (Mulai Argo 24 Jam)
    redis_client.set(f"tier_active:{merchant.id}", "TRUE", ex=PASS_DURATION_SECONDS)
    # Hapus dari daftar hitam jika sebelumnya ada
    redis_client.delete(f"blocked_no_balance:{merchant.id}")

    # Lepas Gembok DB
    db.commit()
    db.refresh(merchant)
