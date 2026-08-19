# Menggunakan base image Python yang ringan
FROM python:3.11-slim

# Mengatur direktori kerja di dalam container
WORKDIR /app

# INI SANGAT KRUSIAL: Install ffmpeg agar Whisper bisa memproses audio
RUN apt-get update && \
    apt-get install -y ffmpeg libavcodec-extra && \
    rm -rf /var/lib/apt/lists/*

# Menyalin file requirements terlebih dahulu (untuk caching layer Docker)
COPY requirements.txt .

# Menginstal semua library Python
RUN pip install --no-cache-dir -r requirements.txt

# Menyalin seluruh kode proyek ke dalam container
COPY . .

# Menjalankan server FastAPI menggunakan Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
