// Ganti dengan domain production nanti
const BASE_URL = 'http://localhost:8000/api/v1';

const api = {
    // Keamanan Ekstra: Menggunakan sessionStorage untuk Admin
    getToken: () => sessionStorage.getItem('soravenza_admin_token'),
    setToken: (token) => sessionStorage.setItem('soravenza_admin_token', token),
    logout: () => {
        sessionStorage.removeItem('soravenza_admin_token');
        window.location.reload(); 
    },
    
    async request(endpoint, options = {}) {
        const headers = { 'Content-Type': 'application/json' };
        
        const token = this.getToken();
        if (token) headers['Authorization'] = `Bearer ${token}`;
        
        try {
            const response = await fetch(`${BASE_URL}${endpoint}`, {
                ...options,
                headers: { ...headers, ...options.headers }
            });
            
            let data;
            try { data = await response.json(); } catch (e) { data = null; }
            
            if (!response.ok) {
                // Jika token kedaluwarsa atau bukan admin (401/403)
                if (response.status === 401 || response.status === 403) {
                    alert("Sesi berakhir atau akses ditolak.");
                    this.logout();
                }
                throw new Error(data?.detail || 'Terjadi kesalahan pada server');
            }
            
            return data;
        } catch (error) {
            throw new Error(error.message === 'Failed to fetch' ? 'Gagal menyambung ke server.' : error.message);
        }
    }
};
