from sqlalchemy.orm import Session
from app.models.product import MerchantProduct, MerchantAlias
from app.core.redis_client import redis_client

def log_feedback_and_train_graph(
    db: Session, 
    merchant_id: str, 
    spoken_text: str, 
    resolved_text: str, 
    action: str = "CORRECTED",
    is_manager: bool = False
):
    """
    Mencatat koreksi kasir dan melatih AI (Soravenza Intelligence Graph).
    """
    clean_spoken = spoken_text.lower().strip()
    clean_resolved = resolved_text.lower().strip()
    
    if not clean_spoken or not clean_resolved:
        return

    if not is_manager:
        existing_aliases = db.query(MerchantAlias).join(MerchantProduct).filter(
            MerchantProduct.merchant_id == merchant_id,
            MerchantAlias.spoken_name == clean_spoken
        ).all()
        
        for alias in existing_aliases:
            if alias.product.canonical_name != clean_resolved and alias.product.usage_count > 10:
                return

    if is_manager:
        weight_confidence = 1.0
        weight_usage = 50   
    else:
        weight_confidence = 0.6
        weight_usage = 1    

    product = db.query(MerchantProduct).filter(
        MerchantProduct.merchant_id == merchant_id,
        MerchantProduct.canonical_name == clean_resolved
    ).first()
    
    if not product:
        product = MerchantProduct(
            merchant_id=merchant_id,
            canonical_name=clean_resolved,
            usage_count=weight_usage,
            latest_price=0 
        )
        db.add(product)
        db.flush() 
    else:
        product.usage_count += weight_usage

    alias = db.query(MerchantAlias).filter(
        MerchantAlias.product_id == product.id,
        MerchantAlias.spoken_name == clean_spoken
    ).first()
    
    if not alias:
        new_alias = MerchantAlias(
            product_id=product.id,
            spoken_name=clean_spoken,
            confidence_score=weight_confidence
        )
        db.add(new_alias)
    else:
        if is_manager:
            alias.confidence_score = 1.0
        else:
            alias.confidence_score = min(1.0, alias.confidence_score + 0.1)

    db.commit()

    dict_cache_key = "merchant_dict_{}".format(merchant_id)
    redis_client.delete(dict_cache_key)

    redis_pattern = "kasir:llm_cache:*_{}_*".format(merchant_id)
    for key in redis_client.scan_iter(redis_pattern):
        redis_client.delete(key)
