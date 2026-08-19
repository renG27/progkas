from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Kasir Suara API"
    DATABASE_URL: str
    # FASE 4: opsional. Kalau tidak di-set, otomatis fallback ke DATABASE_URL
    # (primary) -- jadi tetap backward-compatible buat yang belum setup replica.
    REPLICA_DATABASE_URL: str | None = None
    ADMIN_SECRET_KEY: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 43200 # 30 Hari (Persistent Login)
    REDIS_URL: str = "redis://redis:6379/0"
    # FASE 3: wajib diisi lewat .env, TIDAK ADA default insecure lagi.
    # Dipakai untuk verifikasi request dari wa-bot ke endpoint internal.
    INTERNAL_SECRET_KEY: str
    # FASE 4: sama seperti INTERNAL_SECRET_KEY -- sebelumnya fallback ke
    # "dummy_private_key" yang tertulis di source code publik, artinya
    # siapa pun bisa forge webhook top-up saldo kalau operator lupa set ini.
    TRIPAY_PRIVATE_KEY: str

    class Config:
        env_file = ".env"

settings = Settings()
