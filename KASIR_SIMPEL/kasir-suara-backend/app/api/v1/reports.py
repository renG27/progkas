import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.db.database import get_db
from app.models.report import MerchantReport
from app.schemas.report_schema import ReportCreate, ReportReply, ReportResponse

# TODO: Import dependensi otentikasi yang kamu pakai di kodemu (misal dari app.api.deps)
# from app.api.deps import get_current_merchant_id

# Dummy dependency sementara agar kode tidak error saat di-copy
def get_current_merchant_id():
    return "MERC-123"

router = APIRouter(prefix="/reports", tags=["Reports"])

@router.get("/active", response_model=ReportResponse)
def get_active_report(
    db: Session = Depends(get_db), 
    merchant_id: str = Depends(get_current_merchant_id)
):
    """
    Mengecek apakah warung memiliki tiket aktif. 
    Jika ada, kembalikan datanya untuk dimunculkan di layar mini-chat kasir.
    Jika tidak ada, kembalikan 404 (kasir boleh lapor baru).
    """
    report = db.query(MerchantReport).filter(
        MerchantReport.merchant_id == merchant_id,
        MerchantReport.status != "RESOLVED"
    ).first()

    if not report:
        raise HTTPException(status_code=404, detail="Tidak ada laporan aktif")
    
    # Jika kasir membuka laporan, reset flag unread (titik merah hilang)
    if report.unread_by_merchant:
        report.unread_by_merchant = False
        db.commit()
        db.refresh(report)

    return report


@router.post("/", response_model=ReportResponse)
def create_report(
    payload: ReportCreate, 
    db: Session = Depends(get_db), 
    merchant_id: str = Depends(get_current_merchant_id)
):
    """
    Kasir bikin tiket baru via MQA.
    GAP 15 TERATASI: Ditolak jika masih ada tiket OPEN/WAITING_USER.
    """
    existing_report = db.query(MerchantReport).filter(
        MerchantReport.merchant_id == merchant_id,
        MerchantReport.status != "RESOLVED"
    ).first()

    if existing_report:
        raise HTTPException(
            status_code=400, 
            detail="Anda masih memiliki laporan aktif yang sedang kami proses."
        )

    # Susun pesan pertama ke dalam format JSON
    first_chat = [{
        "role": "kasir",
        "message": payload.message,
        "timestamp": time.time()
    }]

    new_report = MerchantReport(
        merchant_id=merchant_id,
        kategori=payload.kategori,
        status="OPEN", # Langsung Open untuk Admin
        unread_by_merchant=False,
        info_hp_kasir=payload.info_hp_kasir,
        chat_history=first_chat
    )

    db.add(new_report)
    db.commit()
    db.refresh(new_report)
    return new_report


@router.post("/{report_id}/reply", response_model=ReportResponse)
def reply_report(
    report_id: str,
    payload: ReportReply,
    db: Session = Depends(get_db)
):
    """
    Balas-balasan antara Kasir dan Admin.
    """
    report = db.query(MerchantReport).filter(MerchantReport.id == report_id).first()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
    if report.status == "RESOLVED":
        raise HTTPException(status_code=400, detail="Laporan sudah ditutup, tidak bisa dibalas.")

    # Tambah chat baru ke array JSON
    new_message = {
        "role": payload.role,
        "message": payload.message,
        "timestamp": time.time()
    }
    
    # Gunakan metode ini untuk memastikan SQLAlchemy mendeteksi mutasi JSON
    history = report.chat_history or []
    history.append(new_message)
    report.chat_history = history
    flag_modified(report, "chat_history") # Wajib agar array JSON ter-update di DB

    # Logika status & Notifikasi
    if payload.role == "admin":
        report.status = "WAITING_USER" # Admin nunggu balasan kasir
        report.unread_by_merchant = True # Nyalakan titik merah di HP kasir
    else:
        report.status = "OPEN" # Kasir membalas, kembali antre di meja Admin
        report.unread_by_merchant = False

    db.commit()
    db.refresh(report)
    return report


@router.put("/{report_id}/resolve", response_model=ReportResponse)
def resolve_report(
    report_id: str,
    db: Session = Depends(get_db)
):
    """
    Admin menutup tiket karena masalah sudah selesai.
    """
    report = db.query(MerchantReport).filter(MerchantReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")

    report.status = "RESOLVED"
    
    # Kasih tau kasir bahwa masalah sudah ditutup (optional unread)
    report.unread_by_merchant = True 
    
    history = report.chat_history or []
    history.append({
        "role": "system",
        "message": "Tiket telah diselesaikan oleh Admin.",
        "timestamp": time.time()
    })
    report.chat_history = history
    flag_modified(report, "chat_history")

    db.commit()
    db.refresh(report)
    return report
