// Ganti dengan IP VPS atau Domain kamu nanti jika sudah online
const BASE_URL = 'http://localhost:8000/api/v1';

const api = {
    // Manajemen JWT Token
    getToken: () => localStorage.getItem('kasir_token'),
    setToken: (token) => localStorage.setItem('kasir_token', token),
    logout: () => {
        localStorage.removeItem('kasir_token');
        window.location.reload(); // Refresh agar kembali ke layar login utama
    },
    
    // Fungsi Pusat Fetch API (Ditambah parameter isRetry untuk mencegah infinite loop)
    async request(endpoint, options = {}, isRetry = false) {
        const headers = { 'Content-Type': 'application/json' };
        
        // Selipkan JWT Token secara otomatis jika ada
        const token = this.getToken();
        if (token) headers['Authorization'] = `Bearer ${token}`;
        
        try {
            const response = await fetch(`${BASE_URL}${endpoint}`, {
                ...options,
                headers: { ...headers, ...options.headers }
            });
            
            // CEGATAN KHUSUS LIVE SYNC: Jika 304 Not Modified, kembalikan statusnya tanpa parse JSON
            if (response.status === 304) {
                return { status: 304 };
            }
            
            // Coba parse JSON, jika respons kosong (misal 204), biarkan null
            let data;
            try {
                data = await response.json();
            } catch (e) {
                data = null;
            }
            
            if (!response.ok) {
                // --- CEGATAN 401: SILENT RE-LOGIN (EFEK JWT 16 JAM) ---
                if (response.status === 401 && !isRetry) {
                    console.warn("Token JWT habis masa berlakunya. Menahan request untuk meminta PIN...");
                    
                    // Panggil fungsi global di app.js yang akan memunculkan modal PIN (tanpa merefresh halaman)
                    if (typeof window.promptSilentRelogin === 'function') {
                        const newToken = await window.promptSilentRelogin();
                        
                        if (newToken) {
                            // Jika kasir memasukkan PIN yang benar, ulang request aslinya secara diam-diam
                            return this.request(endpoint, options, true); 
                        }
                    }
                    
                    // Jika modal dibatalkan atau PIN salah terus menerus, baru tendang ke luar
                    this.logout();
                    throw new Error('Sesi benar-benar berakhir. Silakan login kembali.');
                }
                
                throw new Error(data?.detail || 'Terjadi kesalahan pada server');
            }
            
            return data;
        } catch (error) {
            // Tangkap error jika server mati atau internet putus
            throw new Error(error.message === 'Failed to fetch' ? 'Gagal menyambung ke server. Cek internet Anda.' : error.message);
        }
    }
};
