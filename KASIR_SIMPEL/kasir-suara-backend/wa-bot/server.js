const { Client, LocalAuth } = require('whatsapp-web.js');
const qrcode = require('qrcode-terminal');
const axios = require('axios');

// ==========================================
// FASE 3: WIRING KE BACKEND YANG DIPERBAIKI
// ==========================================
// SEBELUMNYA: FASTAPI_URL menunjuk ke path yang TIDAK ADA di backend
// ('/api/internal/request-reset-pin'), dan pesan VERIF- tidak pernah
// benar-benar memanggil backend (cuma simulasi hardcoded).
//
// SEKARANG: keduanya (VERIF- dan RESET PIN) memanggil SATU endpoint
// internal yang sudah ada di backend: POST /api/v1/auth/internal/wa-webhook
// -- endpoint ini sudah menangani kedua logika lewat wa_bot_service.py,
// bot tinggal jadi jembatan pesan, bukan mendupilkasi logika bisnis.
//
// Default 'http://backend:8000' cocok dengan nama service di
// docker-compose.yml (Docker DNS internal), bukan lagi 'localhost'.
const FASTAPI_URL = process.env.FASTAPI_URL || 'http://backend:8000/api/v1/auth';

// Nama env var disamakan dengan backend (INTERNAL_SECRET_KEY), supaya
// operator cukup set SATU secret di .env untuk kedua sisi -- sebelumnya
// nama variabelnya beda (INTERNAL_SECRET vs INTERNAL_SECRET_KEY) dan
// cuma kebetulan cocok karena nilai default yang sama-sama hardcoded.
const INTERNAL_SECRET_KEY = process.env.INTERNAL_SECRET_KEY || 'KunciRahasiaAntarService123';

const client = new Client({
    authStrategy: new LocalAuth(),
    puppeteer: {
        headless: true,
        executablePath: process.env.PUPPETEER_EXECUTABLE_PATH || undefined,
        args: ['--no-sandbox', '--disable-setuid-sandbox'] // Penting untuk Docker/VPS
    }
});

client.on('qr', (qr) => {
    console.log('SCAN QR CODE INI PAKAI WA ADMIN/SISTEM:');
    qrcode.generate(qr, { small: true });
});

client.on('ready', () => {
    console.log('WhatsApp Bot Client is READY!');
});

// Helper: satu fungsi untuk manggil endpoint internal backend,
// dipakai oleh kedua jenis pesan (VERIF- dan RESET PIN)
async function callInternalWebhook(senderNumber, rawMessage) {
    const response = await axios.post(
        `${FASTAPI_URL}/internal/wa-webhook`,
        { phone: senderNumber, message: rawMessage },
        {
            headers: { 'X-Internal-Secret': INTERNAL_SECRET_KEY },
            timeout: 10000
        }
    );
    return response.data.reply;
}

// Listener Pesan Masuk
client.on('message', async msg => {
    const text = msg.body.trim().toUpperCase();

    // Ekstraksi nomor HP pengirim MURNI dari metadata Meta (Bukan dari teks yang diketik hacker)
    // msg.from formatnya '62812345678@c.us', kita ambil angkanya saja
    let senderNumber = msg.from.split('@')[0];
    if (senderNumber.startsWith('62')) {
        senderNumber = '0' + senderNumber.substring(2);
    }

    // Bot hanya meneruskan 2 jenis perintah ini ke backend; selain itu diabaikan
    if (!text.startsWith('VERIF-') && text !== 'RESET PIN') {
        return;
    }

    if (text.startsWith('VERIF-')) {
        msg.reply('Sedang memverifikasi nomor Anda...');
    }

    try {
        const reply = await callInternalWebhook(senderNumber, text);
        msg.reply(reply);
    } catch (error) {
        // Backend tidak bisa dihubungi / error tak terduga -- jangan diam saja,
        // beri tahu pengguna supaya tidak menunggu tanpa kepastian.
        console.error('Gagal memanggil backend internal webhook:', error.message);
        msg.reply('⚠️ Sistem sedang gangguan, silakan coba lagi beberapa saat lagi.');
    }
});

client.initialize();
