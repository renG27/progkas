import logging
import webrtcvad
from pydub import AudioSegment

logger = logging.getLogger(__name__)

def is_human_voice_present(audio_path: str, mode: int = 3, threshold_ms: int = 300) -> bool:
    """
    Satpam Pintar VAD (Voice Activity Detection).
    Menganalisis file audio untuk mendeteksi keberadaan pita suara manusia murni.
    
    :param mode: 0 (Normal) hingga 3 (Sangat agresif memfilter noise/musik/angin).
    :param threshold_ms: Minimal total durasi suara manusia agar dianggap pesanan valid.
    :return: True jika lolos, False jika file hening atau hanya berisi noise.
    """
    try:
        # 1. BACA & KONVERSI AUDIO (Di Memori)
        # WebRTC VAD sangat ketat. Ia hanya menerima format PCM murni:
        # Mono (1 channel), 16-bit sample width, dan Sample Rate 16kHz.
        audio = AudioSegment.from_file(audio_path)
        audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
        raw_data = audio.raw_data

        # 2. INISIALISASI MESIN VAD
        vad = webrtcvad.Vad()
        vad.set_mode(mode) # Mode 3 = Paling benci suara bising/non-manusia

        # WebRTC VAD butuh frame berdurasi tepat 10ms, 20ms, atau 30ms.
        # Rumus Byte per Frame (30ms): 16000 Hz * 2 bytes * 0.03 detik = 960 bytes
        frame_duration_ms = 30
        frame_size = int(16000 * 2 * (frame_duration_ms / 1000.0))
        
        speech_frames_count = 0
        
        # 3. PEMBEDAHAN FREKUENSI
        # Kita potong audio menjadi kepingan 960 bytes dan tes satu per satu
        for i in range(0, len(raw_data) - frame_size, frame_size):
            frame = raw_data[i:i + frame_size]
            # Uji apakah kepingan ini mengandung suara manusia
            if vad.is_speech(frame, 16000):
                speech_frames_count += 1

        # 4. PENGAMBILAN KEPUTUSAN
        # Hitung total durasi kepingan yang positif suara manusia
        total_speech_ms = speech_frames_count * frame_duration_ms
        
        # Jika total suara manusia >= 300ms (0.3 detik), berarti ada kata yang terucap.
        if total_speech_ms >= threshold_ms:
            return True
        else:
            logger.warning(f"VAD Gate Triggered: Hanya {total_speech_ms}ms suara terdeteksi. Otomatis dibuang.")
            return False

    except Exception as e:
        logger.error(f"VAD Service Error saat memproses {audio_path}: {e}")
        # Fail-Safe: Jika format file dikorupsi oleh hacker sehingga tidak bisa dibaca, 
        # kita langsung tolak masuk (False) demi melindungi sistem.
        return False
