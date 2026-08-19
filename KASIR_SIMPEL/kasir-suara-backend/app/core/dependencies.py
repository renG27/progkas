import hashlib
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.database import get_db

# Import semua model yang dibutuhkan
from app.models.merchant import Merchant
from app.models.staff import MerchantStaff
from app.models.session import ActiveSession

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

def get_current_merchant(
    token: str = Depends(oauth2_scheme), 
    db: Session = Depends(get_db)
) -> Merchant:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sesi masuk telah berakhir, login dari perangkat lain, atau tidak valid.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception
        
    try:
        # Dekode Token
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        role: str = payload.get("role") # "owner" atau "staff"
        
        if user_id is None or role not in ["owner", "staff"]:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    # CEK ANTI-DOUBLE LOGIN (Penjaga Gerbang Sesi)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    active_session = db.query(ActiveSession).filter(ActiveSession.token_hash == token_hash).first()
    
    if not active_session:
        # Jika token valid tapi hash tidak ada di DB, berarti sesi sudah di-kick/logout
        raise credentials_exception

    # RESOLUSI IDENTITAS (Owner vs Staff)
    if role == "owner":
        merchant = db.query(Merchant).filter(Merchant.id == user_id).first()
        if not merchant:
            raise credentials_exception
        # Injeksi peran agar endpoint tahu siapa yang sedang mengakses
        merchant.current_role = "owner"
        return merchant
        
    elif role == "staff":
        staff = db.query(MerchantStaff).filter(MerchantStaff.id == user_id, MerchantStaff.is_active == True).first()
        if not staff:
            raise credentials_exception
            
        merchant = db.query(Merchant).filter(Merchant.id == staff.merchant_id).first()
        if not merchant:
            raise credentials_exception
            
        # Injeksi peran dan data staf agar API bisa membedakannya
        merchant.current_role = "staff"
        merchant.current_staff = staff
        return merchant

def verify_admin_token(token: str = Depends(oauth2_scheme)) -> str:
    """
    Penjaga Gerbang Khusus Admin Soravenza.
    Memastikan token valid dan memiliki klaim role: "admin".
    Mengembalikan identitas admin (sub) untuk kebutuhan Audit Log.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Akses ditolak. Sesi admin tidak valid atau kedaluwarsa.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception
        
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        role: str = payload.get("role")
        admin_identifier: str = payload.get("sub") # Email atau ID Admin
        
        if role != "admin" or not admin_identifier:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Kredensial valid, tetapi Anda tidak memiliki hak akses tingkat Admin."
            )
            
        return admin_identifier
    except jwt.PyJWTError:
        raise credentials_exception
