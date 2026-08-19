import os
import json
import asyncio
import re
import hashlib
from typing import Dict, Any, Optional, Union

from faster_whisper import WhisperModel
from groq import Groq
from sqlalchemy.orm import Session
import time

from app.schemas.order_schema import OrderResult, ParsedItem
from app.services import sig_engine
from app.core.redis_client import redis_client
from app.models.product import MerchantProduct

# ==========================================
# INISIALISASI MESIN 
# ==========================================
whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY", "DUMMY_KEY"))
audio_queue_lock = asyncio.Semaphore(1)

# ==========================================
# CACHE REDIS UNTUK HASIL LLM (FASE 1)
# ==========================================
LLM_CACHE_PREFIX = "kasir:llm_cache:"
LLM_CACHE_TTL_SECONDS = 60 * 60 * 6  # 6 jam

# ==========================================
# PROMPT CERDAS & KONTEKS
# ==========================================
BASE_SYSTEM_PROMPT = """Kamu adalah mesin ekstraksi kasir UMKM. Aturan wajib:
1. HARGA SATUAN: Jika angka disebut setelah barang, itu HARGA SATUAN (Contoh: 'es teh 2 lima ribu' -> qty: 2, price: 5000).
2. TOTAL: Jika ada kata 'total'/'jadi', bagi angka tersebut dengan qty untuk mengisi 'price'.
3. HARGA KOSONG (ANTI-HALUSINASI): Jika kasir TIDAK menyebutkan harga secara eksplisit, kamu WAJIB mengisi 'price' dengan angka 0. Jangan mengarang harga.
4. CONFIDENCE SCORE: Berikan nilai 0.0 hingga 1.0. Jika pesanan aneh, berikan di bawah 0.8.
5. NEEDS CONFIRMATION: Set 'true' jika confidence < 0.8 atau ada anomali.
6. PAYMENT INTENT: Jika kasir menyebut kata 'cash' atau 'tunai' di akhir pesanan, set 'payment_intent' dengan "CASH". Jika 'qris', set "QRIS". Jika tidak ada, biarkan "NONE".

Keluarkan HANYA JSON murni tanpa markdown:
{"customer_name": "opsional", "items": [{"item_name": "nama", "qty": 1, "price": 0, "note": ""}], "total_amount": 0, "confidence_score": 0.95, "needs_confirmation": false, "payment_intent": "NONE"}"""

UPDATE_SYSTEM_PROMPT = """Kamu adalah asisten editor pesanan kasir UMKM. Daftar pesanan di meja saat ini (JSON):
{current_items_json}

Instruksi kasir: "{transcribed_text}"
TUGASMU:
1. Jika kasir berkata "tambah", tambahkan item baru ke daftar.
2. Jika kasir berkata "kurangi", "batal", "hapus", kurangi qty atau hapus item dari daftar.
3. HARGA KOSONG: Jika item ditambahkan tanpa menyebut harga, wajib isi 'price' dengan 0.

Keluarkan HANYA JSON utuh yang berisi seluruh daftar pesanan setelah diperbarui.
Format:
{"customer_name": "opsional", "items": [{"item_name": "nama", "qty": 1, "price": 10000, "note": ""}], "total_amount": 10000, "confidence_score": 0.95, "needs_confirmation": false, "payment_intent": "NONE"}"""

# ==========================================
# HELPER FUNCTIONS
# ==========================================
def get_text_hash(merchant_id: str, text: str) -> str:
    """
    GAP 12: Normalisasi Agresif sebelum hashing.
    Membuang karakter aneh dan spasi ganda agar cache LLM Redis tidak bengkak
    oleh variasi minor yang maksudnya sama.
    """
    normalized_text = text.lower()
    normalized_text = re.sub(r'[^\w\s]', '', normalized_text)
    normalized_text = re.sub(r'\s+', ' ', normalized_text).strip()
    
    return hashlib.md5("{}_{}".format(merchant_id, normalized_text).encode()).hexdigest()

def _apply_latest_prices(db: Session, merchant_id: str, parsed_dict: dict) -> dict:
    """
    Fungsi Validasi Silang (Cross-Validation) antara hasil LLM dan Database.
    Berisi logika Paku Bumi Mutlak dan Auto-Learn Harga.
    """
    has_zero = False
    total = 0
    
    for item in parsed_dict.get("items", []):
        llm_price = item.get("price", 0)
        
        product = db.query(MerchantProduct).filter(
            MerchantProduct.merchant_id == merchant_id,
            MerchantProduct.canonical_name == item.get("item_name")
        ).first()
        
        if product:
            if product.latest_price > 0:
                # 1. PAKU BUMI MENANG: Harga di katalog > 0. 
                # Abaikan tebakan LLM, kunci dengan harga resmi dari bos.
                item["price"] = product.latest_price
                
            elif product.latest_price == 0 and llm_price > 0:
                # 2. AUTO-LEARN: Harga di katalog Rp 0 (Hasil Seed/Import Bank Menu), 
                # tapi kasir menyebut harga (> 0) di suaranya. 
                # Update objek produk di memori. (Akan disimpan oleh db.commit() di voice_tasks.py)
                product.latest_price = llm_price
                item["price"] = llm_price
                
            else:
                # 3. MURNI KOSONG: Katalog Rp 0, dan kasir juga tidak menyebut harga (llm_price = 0)
                has_zero = True
        else:
            # 4. BARANG GHOIB: Barang tidak ada di DB, dan LLM menolak menebak harganya
            if llm_price == 0:
                has_zero = True
        
        total += (item.get("price", 0) * item.get("qty", 1))
        
    parsed_dict["total_amount"] = total
    
    # Jika ada satupun barang yang gagal mendapat harga, nyalakan alarm Karantina
    if has_zero:
        parsed_dict["needs_confirmation"] = True
        
    return parsed_dict

# SIG BYPASS 1: Mencegat pesanan baru + mendeteksi Cash/Qris tanpa LLM
def parse_with_regex(text: str, db: Session, merchant_id: str) -> Optional[OrderResult]:
    text_clean = text.lower().strip()
    if text_clean in ["batal", "hapus", "selesai"]:
        raise ValueError("COMMAND_INTENT:{}".format(text_clean.upper()))
        
    match = re.match(r"^([a-z\s]+)\s+(\d+)(?:\s+(cash|tunai|qris))?$", text_clean)
    if match:
        spoken_name = match.group(1).strip()
        qty = int(match.group(2))
        intent_raw = match.group(3)
        
        payment_intent = "NONE"
        if intent_raw:
            if intent_raw in ["cash", "tunai"]:
                payment_intent = "CASH"
            elif intent_raw == "qris":
                payment_intent = "QRIS"
                
        context_map = sig_engine.get_merchant_context(merchant_id, db)
        canonical_name = context_map.get(spoken_name)
        
        if canonical_name:
            product = db.query(MerchantProduct).filter(
                MerchantProduct.merchant_id == merchant_id,
                MerchantProduct.canonical_name == canonical_name
            ).first()
            
            if product and product.latest_price > 0:
                result_dict = {
                    "items": [{"item_name": canonical_name, "qty": qty, "price": product.latest_price}],
                    "total_amount": qty * product.latest_price,
                    "confidence_score": 1.0,
                    "needs_confirmation": False,
                    "payment_intent": payment_intent
                }
                return OrderResult(**result_dict)
    return None

# SIG BYPASS 2: Mencegat instruksi "Tambah" di layar Sticky Checkout tanpa LLM
def parse_update_with_regex(text: str, db: Session, merchant_id: str, current_items: list) -> Optional[OrderResult]:
    text_clean = text.lower().strip()
    
    match_add = re.match(r"^(?:tambah|sekalian|lagi|tambahin)\s+([a-z\s]+)\s+(\d+)$", text_clean)
    if match_add:
        spoken_name = match_add.group(1).strip()
        add_qty = int(match_add.group(2))
        
        context_map = sig_engine.get_merchant_context(merchant_id, db)
        canonical_name = context_map.get(spoken_name)
        
        if canonical_name:
            product = db.query(MerchantProduct).filter(
                MerchantProduct.merchant_id == merchant_id,
                MerchantProduct.canonical_name == canonical_name
            ).first()
            
            if product and product.latest_price > 0:
                items_dict = {item['item_name']: item for item in current_items}
                
                if canonical_name in items_dict:
                    items_dict[canonical_name]['qty'] += add_qty
                else:
                    items_dict[canonical_name] = {
                        "item_name": canonical_name,
                        "qty": add_qty,
                        "price": product.latest_price,
                        "note": ""
                    }
                
                updated_items = list(items_dict.values())
                total = sum(i['price'] * i['qty'] for i in updated_items)
                
                return OrderResult(
                    items=updated_items,
                    total_amount=total,
                    confidence_score=1.0,
                    needs_confirmation=False,
                    payment_intent="NONE" 
                )
    return None

# ==========================================
# 1. FUNGSI UTAMA (NEW ORDER)
# ==========================================
async def process_voice_order(
    audio_file_path: str, 
    db: Session, 
    merchant_id: str, 
    verbose: bool = False
) -> Union[OrderResult, Dict[str, Any]]:
    
    diagnostic_data = {
        "step_1_whisper": None, "step_2_regex": None, "step_3_cache": None,
        "step_4_prompt": None, "step_5_llm_raw": None, "final_json": None, "timing": {}
    }
    t_start = time.time()

    # --- TAHAP 1: WHISPER ---
    async with audio_queue_lock:
        segments, info = await asyncio.to_thread(
            whisper_model.transcribe, audio_file_path, vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500)
        )
        transcribed_text = " ".join([segment.text for segment in segments]).strip()
        diagnostic_data["timing"]["whisper_ms"] = int((time.time() - t_start) * 1000)
        
    diagnostic_data["step_1_whisper"] = transcribed_text
    if not transcribed_text: raise ValueError("Suara tidak terdengar jelas.")

    text_clean = transcribed_text.lower()

    # --- TAHAP 2: REGEX & SIG BYPASS ---
    t_regex = time.time()
    regex_result = await asyncio.to_thread(parse_with_regex, text_clean, db, merchant_id)
    diagnostic_data["timing"]["regex_ms"] = int((time.time() - t_regex) * 1000)
    
    if regex_result:
        diagnostic_data["step_2_regex"] = "Berhasil dipotong oleh Regex (Bypass LLM)"
        diagnostic_data["final_json"] = regex_result.model_dump()
        return diagnostic_data if verbose else regex_result

    # --- TAHAP 3: CACHE ---
    t_cache = time.time()
    text_hash = get_text_hash(str(merchant_id), text_clean)
    cache_key = "{}{}".format(LLM_CACHE_PREFIX, text_hash)
    cached_raw = redis_client.get(cache_key)
    
    if cached_raw:
        parsed_dict = json.loads(cached_raw)
        diagnostic_data["timing"]["cache_ms"] = int((time.time() - t_cache) * 1000)
        diagnostic_data["step_3_cache"] = "Hit Redis Cache (Bypass Groq)"
        diagnostic_data["final_json"] = parsed_dict
        return diagnostic_data if verbose else OrderResult(**parsed_dict)

    # --- TAHAP 4: GROQ LLM & SIG PROMPT BUILDER ---
    t_llm = time.time()
    adaptive_prompt = await asyncio.to_thread(sig_engine.build_adaptive_prompt, merchant_id, db, BASE_SYSTEM_PROMPT)
    diagnostic_data["step_4_prompt"] = adaptive_prompt
    
    chat_completion = await asyncio.to_thread(
        groq_client.chat.completions.create,
        messages=[{"role": "system", "content": adaptive_prompt}, {"role": "user", "content": "Pesanan: {}".format(transcribed_text)}],
        model="llama3-8b-8192", temperature=0.1, max_tokens=256, response_format={"type": "json_object"}
    )
    
    raw_json_string = chat_completion.choices[0].message.content
    diagnostic_data["step_5_llm_raw"] = raw_json_string
    diagnostic_data["timing"]["llm_ms"] = int((time.time() - t_llm) * 1000)
    
    try:
        parsed_dict = json.loads(raw_json_string)
        parsed_dict = _apply_latest_prices(db, merchant_id, parsed_dict)
        final_result = OrderResult(**parsed_dict)
        
        if final_result.confidence_score >= 0.9 and not final_result.needs_confirmation:
            redis_client.set(cache_key, raw_json_string, ex=LLM_CACHE_TTL_SECONDS)
            
        diagnostic_data["final_json"] = parsed_dict
        diagnostic_data["timing"]["total_ms"] = int((time.time() - t_start) * 1000)
        return diagnostic_data if verbose else final_result
        
    except Exception as e:
        raise ValueError("Gagal memproses logika harga dari AI: {}".format(str(e)))


# ==========================================
# 2. FUNGSI UPDATE (CONTEXTUAL VOICE)
# ==========================================
async def process_voice_update(
    audio_file_path: str, 
    db: Session, 
    merchant_id: str, 
    current_items_data: list
) -> OrderResult:
    
    async with audio_queue_lock:
        segments, info = await asyncio.to_thread(
            whisper_model.transcribe, audio_file_path, vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500)
        )
        transcribed_text = " ".join([segment.text for segment in segments]).strip()
        
    if not transcribed_text: raise ValueError("Suara tidak terdengar jelas.")

    # --- TAHAP 1: REGEX & SIG BYPASS UNTUK UPDATE ---
    regex_result = await asyncio.to_thread(parse_update_with_regex, transcribed_text, db, merchant_id, current_items_data)
    if regex_result:
        return regex_result

    # --- TAHAP 2: FALLBACK KE GROQ LLM JIKA KOMPLEKS ---
    current_items_json = json.dumps(current_items_data, ensure_ascii=False)
    base_update = UPDATE_SYSTEM_PROMPT.replace("{current_items_json}", current_items_json).replace("{transcribed_text}", transcribed_text)
    
    final_prompt = await asyncio.to_thread(sig_engine.build_adaptive_prompt, merchant_id, db, base_update)
    
    chat_completion = await asyncio.to_thread(
        groq_client.chat.completions.create,
        messages=[{"role": "system", "content": final_prompt}],
        model="llama3-8b-8192", temperature=0.1, max_tokens=256, response_format={"type": "json_object"}
    )
    
    try:
        parsed_dict = json.loads(chat_completion.choices[0].message.content)
        parsed_dict = _apply_latest_prices(db, merchant_id, parsed_dict)
        
        return OrderResult(**parsed_dict)
    except Exception as e:
        raise ValueError("Gagal memodifikasi pesanan: {}".format(str(e)))
