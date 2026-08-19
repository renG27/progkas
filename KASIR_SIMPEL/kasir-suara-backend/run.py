import uvicorn
import os

if __name__ == "__main__":
    # Mengambil port dari environment variable (berguna saat deployment di VPS/Cloud)
    # Jika tidak ada, gunakan port 8000 sebagai default.
    port = int(os.getenv("PORT", 8000))
    
    print(f"🚀 Menyalakan Mesin Soravenza di port {port}...")
    
    # Jalankan server Uvicorn
    # "app.main:app" merujuk pada objek 'app' di dalam file 'app/main.py'
    # reload=True akan me-restart server otomatis setiap kali kamu menyimpan perubahan kode (khusus mode development)
    uvicorn.run(
        "app.main:app", 
        host="0.0.0.0", 
        port=port, 
        reload=True 
    )
