import json
from sqlalchemy.orm import Session
from app.models.product import MerchantProduct, MerchantAlias
from app.core.redis_client import redis_client

async def get_merchant_context(merchant_id: str, db: Session) -> dict:
    """
    Menarik memori AI dari Redis (atau Database jika cache kosong).
    """
    cache_key = "merchant_dict_{}".format(merchant_id)
    cached_data = await redis_client.get(cache_key)
    
    if cached_data:
        return json.loads(cached_data)

    aliases = db.query(MerchantAlias).join(MerchantProduct).filter(
        MerchantProduct.merchant_id == merchant_id
    ).order_by(
        MerchantProduct.usage_count.desc(),
        MerchantAlias.confidence_score.desc()
    ).all()
    
    context_map = {}
    for alias in aliases:
        spoken = alias.spoken_name.lower()
        if spoken not in context_map:
            context_map[spoken] = alias.product.canonical_name
            
    await redis_client.setex(cache_key, 3600, json.dumps(context_map))
    return context_map

async def build_adaptive_prompt(merchant_id: str, db: Session, base_prompt: str) -> str:
    """
    Menyuntikkan kamus lokal warung ke dalam instruksi dasar LLM.
    """
    context_map = await get_merchant_context(merchant_id, db)
    
    if not context_map:
        return base_prompt
        
    context_json = json.dumps(context_map, indent=2, ensure_ascii=False)
    injected_prompt = base_prompt + "\n\nKAMUS LOKAL WARUNG (Wajib gunakan ini untuk normalisasi nama item, prioritaskan nilai dari kamus ini):\n{}".format(context_json)
    
    return injected_prompt
