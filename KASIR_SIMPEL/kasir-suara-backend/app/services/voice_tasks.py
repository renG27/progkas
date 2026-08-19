import os
import logging
from sqlalchemy.orm import Session
from app.db.database import SessionLocal
from app.models.transaction import Transaction, TransactionItem
from app.services import ai_engine, sync_service, billing_service

logger = logging.getLogger(__name__)

def _cleanup_audio(audio_path: str):
    """Fungsi helper untuk menghapus file audio setelah diproses agar storage tidak penuh."""
    try:
        if os.path.exists(audio_path):
            os.remove(audio_path)
    except Exception as e:
        logger.error(f"Gagal menghapus file audio {audio_path}: {e}")

def process_new_voice_order_job(transaction_id: str, audio_path: str, merchant_id: str):
    """
    Worker Job: Memproses pesanan suara baru.
    """
    db: Session = SessionLocal()
    try:
        # 1. Eksekusi AI (Proses ini memakan waktu beberapa detik)
        result = ai_engine.process_voice_order(
            audio_file_path=audio_path,
            db=db,
            merchant_id=merchant_id
        )

        # ==========================================
        # 2. THE POST-PAID TRIGGER (EKSEKUSI FINANSIAL)
        # ==========================================
        # Baris ini HANYA tercapai jika AI sukses memahami pesanan.
        # Menolak "The Expensive Cough" (Batuk Rp 2.000).
        billing_service.execute_postpaid_deduction(db, merchant_id)

        # 3. THE STATE FREEZE: Gembok baris transaksi
        transaction = db.query(Transaction).filter(
            Transaction.id == transaction_id
        ).with_for_update().first()
        
        if not transaction:
            logger.error(f"Transaksi {transaction_id} hilang dari database.")
            return

        # Jika entah bagaimana sudah lunas (sangat jarang terjadi pada pesanan baru), batalkan.
        if transaction.status == "COMPLETED":
            logger.warning(f"Pesanan {transaction_id} sudah lunas, mengabaikan hasil AI.")
            return

        # 4. Tulis hasil AI ke database
        transaction.total_amount = result.total_amount
        transaction.status = "ACTIVE"
        
        # Simpan metadadata konfirmasi jika ragu
        if result.needs_confirmation:
            transaction.error_message = "Cek kembali harga atau nama item."
            
        for item in result.items:
            db.add(TransactionItem(
                transaction_id=transaction.id,
                item_name=item.item_name,
                qty=item.qty,
                price=item.price,
                note=item.note
            ))
            
        db.commit()

        # 5. Beri sinyal ke PWA bahwa ada data baru
        sync_service.mark_data_updated(merchant_id)

    except Exception as e:
        db.rollback()
        logger.error(f"Worker Error di pesanan baru: {e}")
        # Tandai sebagai FAILED agar kasir tahu
        transaction = db.query(Transaction).filter(Transaction.id == transaction_id).first()
        if transaction:
            transaction.status = "FAILED"
            transaction.error_message = str(e)
            db.commit()
            sync_service.mark_data_updated(merchant_id)
            
    finally:
        db.close()
        _cleanup_audio(audio_path)


def process_voice_update_job(transaction_id: str, audio_path: str, merchant_id: str):
    """
    Worker Job: Memodifikasi pesanan yang sudah ada (Smart Edit).
    Titik paling rawan terjadinya Phantom Order.
    """
    db: Session = SessionLocal()
    try:
        # 1. Tarik state awal keranjang sebelum dilempar ke AI
        items = db.query(TransactionItem).filter(TransactionItem.transaction_id == transaction_id).all()
        current_items = [{"item_name": i.item_name, "qty": i.qty, "price": i.price, "note": i.note} for i in items]

        # 2. Eksekusi AI untuk memodifikasi keranjang (Memakan waktu 2-5 detik)
        result = ai_engine.process_voice_update(
            audio_file_path=audio_path,
            db=db,
            merchant_id=merchant_id,
            current_items_data=current_items
        )

        # ==========================================
        # 3. THE POST-PAID TRIGGER UNTUK UPDATE
        # ==========================================
        # Jika argo 24 jam kebetulan habis saat kasir melakukan edit, argo baru diperpanjang di sini.
        billing_service.execute_postpaid_deduction(db, merchant_id)

        # ==========================================
        # 4. THE STATE FREEZE (PESSIMISTIC LOCK)
        # ==========================================
        transaction = db.query(Transaction).filter(
            Transaction.id == transaction_id
        ).with_for_update().first()
        
        if not transaction:
            return

        # HUKUM KEKEKALAN LUNAS
        if transaction.status == "COMPLETED":
            logger.info(f"PHANTOM ORDER BLOCKED: Transaksi {transaction_id} sudah lunas. Perubahan dibatalkan.")
            return

        # 5. Jika masih ACTIVE/PROCESSING, timpa keranjang lama dengan keranjang baru
        db.query(TransactionItem).filter(TransactionItem.transaction_id == transaction_id).delete()
        db.flush() # Hapus sementara di memory sesi sebelum diisi ulang
        
        transaction.total_amount = result.total_amount
        transaction.status = "ACTIVE"
        transaction.error_message = None # Bersihkan error sebelumnya jika ada
        
        for item in result.items:
            db.add(TransactionItem(
                transaction_id=transaction.id,
                item_name=item.item_name,
                qty=item.qty,
                price=item.price,
                note=item.note
            ))

        # Lepaskan gembok dan kunci perubahan
        db.commit()

        # 6. Beri sinyal ke frontend
        sync_service.mark_data_updated(merchant_id)

    except Exception as e:
        db.rollback()
        logger.error(f"Worker Error di update pesanan: {e}")
        # Kembalikan ke ACTIVE jika gagal diproses
        transaction = db.query(Transaction).filter(Transaction.id == transaction_id).first()
        if transaction and transaction.status != "COMPLETED":
            transaction.status = "ACTIVE"
            transaction.error_message = "Gagal memodifikasi pesanan."
            db.commit()
            sync_service.mark_data_updated(merchant_id)
            
    finally:
        db.close()
        _cleanup_audio(audio_path)
