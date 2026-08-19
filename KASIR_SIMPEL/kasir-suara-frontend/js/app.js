// --- 1. SPA ROUTER & NAVIGATION (Pindah Halaman Tanpa Loading) ---
window.appNavigate = function(viewId, navElement = null) {
    // Sembunyikan semua halaman
    document.querySelectorAll('.view').forEach(el => {
        el.classList.remove('active');
        el.classList.add('hidden');
    });
    
    // Tampilkan halaman yang dituju
    const target = document.getElementById(viewId);
    if(target) {
        target.classList.remove('hidden');
        target.classList.add('active');
    }

    // Perbarui indikator visual di Bottom Navigation jika elemen dipassing
    if (navElement) {
        document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
        navElement.classList.add('active');
    }
};

// Alias internal untuk menjaga kompatibilitas kode yang sudah ada
const navigateTo = window.appNavigate;

// --- 2. NAVIGATION GUARD & ROLE MANAGEMENT (Penjaga Pintu) ---
async function checkAuthState() {
    // Jika tidak ada token di memori HP, paksa ke halaman Login
    if (!api.getToken()) {
        navigateTo('view-auth');
        return;
    }

    try {
        // Tanya FastAPI: "Siapa saya, apa role saya, dan bagaimana status saya?"
        const me = await api.request('/auth/me');
        
        // --- MANAJEMEN STATE BERDASARKAN PERAN & STATUS TOKO ---
        const btnToDashboard = document.getElementById('btn-to-dashboard');
        const phoneDisplay = document.getElementById('merchant-phone-display');
        const merchantNameDisplay = document.getElementById('merchant-name-display');
        const homeHeader = document.querySelector('.home-header');
        
        // A. Sapaan di Beranda
        if (merchantNameDisplay) {
            merchantNameDisplay.innerText = me.role === 'staff' ? me.staff_name : (me.merchant_code || 'Owner Warung');
        }

        // B. Indikator Status Toko (Buka/Tutup)
        if (homeHeader) {
            const statusText = me.is_store_open 
                ? `<span style="color:var(--success); font-weight:bold; font-size:14px;">🟢 Sedang Buka</span>` 
                : `<span style="color:var(--danger); font-weight:bold; font-size:14px;">🔴 Sedang Tutup</span>`;
            
            let statusEl = document.getElementById('home-store-status');
            if(!statusEl) {
                statusEl = document.createElement('p');
                statusEl.id = 'home-store-status';
                statusEl.style.marginTop = '8px';
                homeHeader.appendChild(statusEl);
            }
            statusEl.innerHTML = statusText;
        }

        // C. Logika Tombol Dasbor Laporan
        if (me.role === 'staff') {
            if(btnToDashboard) btnToDashboard.style.display = 'none';
        } else {
            if(btnToDashboard) btnToDashboard.style.display = 'inline-block';
        }
        
        // D. Fitur Buka/Tutup Toko di Menu Profil (Khusus Manager/Owner)
        const settingsMenu = document.querySelector('.settings-menu');
        if (settingsMenu) {
            let toggleLi = document.getElementById('menu-store-toggle');
            if (toggleLi) toggleLi.remove(); // Hapus yang lama agar tidak duplikat

            if (me.is_manager) {
                toggleLi = document.createElement('li');
                toggleLi.id = 'menu-store-toggle';
                
                const icon = me.is_store_open ? '🛑' : '🏪';
                const text = me.is_store_open ? 'Tutup Warung' : 'Buka Warung Sekarang';
                const textColor = me.is_store_open ? 'text-danger' : 'text-success';
                
                toggleLi.innerHTML = `<span class="menu-icon">${icon}</span> <span class="${textColor}" style="font-weight:bold;">${text}</span>`;
                toggleLi.onclick = async () => {
                    if(!confirm(`Apakah Anda yakin ingin ${me.is_store_open ? 'menutup' : 'membuka'} warung?`)) return;
                    try {
                        await api.request('/merchant/toggle-store', {
                            method: 'PUT',
                            body: JSON.stringify({ is_open: !me.is_store_open })
                        });
                        checkAuthState(); // Segarkan UI setelah diubah
                    } catch(e) {
                        alert("Gagal merubah status: " + e.message);
                    }
                };
                // Letakkan di posisi teratas menu
                settingsMenu.insertBefore(toggleLi, settingsMenu.firstChild);
            }
        }
        
        // Update Info Saldo Kuota
        const balanceDisplay = document.getElementById('merchant-balance');
        if(balanceDisplay) balanceDisplay.innerText = me.balance.toLocaleString('id-ID');

        // --- FITUR BARU: POP-UP PENGUMUMAN HARGA KHUSUS OWNER ---
        // Layar akan dikunci dan PWA tidak bisa digunakan sebelum Bos menekan "Saya Mengerti"
        if (me.role === 'owner' && me.has_acknowledged_new_price === false) {
            const priceModal = document.getElementById('price-announcement-modal');
            if (priceModal) {
                priceModal.classList.remove('hidden');
                
                // Mencegah memory leak event listener berulang
                const btnAck = document.getElementById('btn-acknowledge-price');
                btnAck.replaceWith(btnAck.cloneNode(true));
                const newBtnAck = document.getElementById('btn-acknowledge-price');
                
                newBtnAck.addEventListener('click', async () => {
                    newBtnAck.innerText = 'Menyimpan...';
                    newBtnAck.disabled = true;
                    try {
                        // Tembak endpoint persetujuan ke backend
                        await api.request('/auth/merchant/acknowledge-price', { method: 'POST' });
                        priceModal.classList.add('hidden');
                        me.has_acknowledged_new_price = true; // Update state lokal
                    } catch (e) {
                        alert("Gagal menyetujui pengumuman: " + e.message);
                        newBtnAck.innerText = 'Saya Mengerti & Setuju';
                        newBtnAck.disabled = false;
                    }
                });
            }
        }

        // Logika Pengurungan: Lulus tutorial atau belum?
        if (!me.is_tutorial_completed && me.role === 'owner') {
            navigateTo('view-tutorial');
        } else {
            // Tampilkan Bottom Nav hanya saat sudah masuk home (bukan di tutorial/login)
            const bottomNav = document.getElementById('bottom-nav');
            if (bottomNav) bottomNav.classList.remove('hidden');
            navigateTo('view-home');
        }

    } catch (err) {
        console.error("Gagal verifikasi sesi:", err);
    }
}

// --- 3. EVENT LISTENERS UTAMA ---
document.addEventListener('DOMContentLoaded', () => {
    
    // --- CEK URL PARAMETER UNTUK LUPA PIN ---
    const urlParams = new URLSearchParams(window.location.search);
    const resetToken = urlParams.get('token');

    if (resetToken) {
        navigateTo('view-reset');
        const formReset = document.getElementById('form-reset-pin');
        const btnSubmitReset = document.getElementById('btn-submit-reset');

        formReset.addEventListener('submit', async (e) => {
            e.preventDefault();
            const newPin = document.getElementById('new-reset-pin').value;
            
            btnSubmitReset.innerText = 'Menyimpan...';
            btnSubmitReset.disabled = true;

            try {
                const res = await api.request('/auth/reset-pin', {
                    method: 'POST',
                    body: JSON.stringify({ token: resetToken, new_pin: newPin })
                });
                alert(res.message);
                window.history.replaceState({}, document.title, "/");
                navigateTo('view-auth');
            } catch (err) {
                alert("Gagal mereset PIN: " + err.message);
            } finally {
                btnSubmitReset.innerText = 'Simpan PIN Baru';
                btnSubmitReset.disabled = false;
            }
        });
        return; 
    }

    // Mulai penjagaan pintu saat aplikasi pertama kali dibuka (Alur Normal)
    checkAuthState();

    // --- DEKLARASI ELEMEN FORM AUTENTIKASI ---
    const formLogin = document.getElementById('form-login');
    const formRegister = document.getElementById('form-register');
    const formStaffLogin = document.getElementById('form-staff-login');
    
    const btnLogin = document.getElementById('btn-login');
    const btnRegister = document.getElementById('btn-register');
    const btnStaffLogin = document.getElementById('btn-staff-login');

    // A. Switch Form UI 
    document.getElementById('link-to-register').addEventListener('click', (e) => {
        e.preventDefault();
        formLogin.classList.remove('active'); formLogin.classList.add('hidden');
        formStaffLogin.classList.remove('active'); formStaffLogin.classList.add('hidden');
        formRegister.classList.remove('hidden'); formRegister.classList.add('active');
    });

    document.getElementById('link-to-login').addEventListener('click', (e) => {
        e.preventDefault();
        formRegister.classList.remove('active'); formRegister.classList.add('hidden');
        formStaffLogin.classList.remove('active'); formStaffLogin.classList.add('hidden');
        formLogin.classList.remove('hidden'); formLogin.classList.add('active');
    });

    document.getElementById('link-to-staff-login').addEventListener('click', (e) => {
        e.preventDefault();
        formLogin.classList.remove('active'); formLogin.classList.add('hidden');
        formRegister.classList.remove('active'); formRegister.classList.add('hidden');
        formStaffLogin.classList.remove('hidden'); formStaffLogin.classList.add('active');
    });

    document.getElementById('link-back-owner').addEventListener('click', (e) => {
        e.preventDefault();
        formStaffLogin.classList.remove('active'); formStaffLogin.classList.add('hidden');
        formLogin.classList.remove('hidden'); formLogin.classList.add('active');
    });

    // B. Pemicu Lupa PIN
    document.getElementById('link-forgot-pin').addEventListener('click', (e) => {
        e.preventDefault();
        const nomorBot = "6281234567890"; 
        const pesan = encodeURIComponent("RESET PIN");
        window.location.href = `https://wa.me/${nomorBot}?text=${pesan}`;
    });

    // C. AUTO-FORMAT MERCHANT CODE (Trim & Uppercase)
    const staffCodeInput = document.getElementById('staff-merchant-code');
    if (staffCodeInput) {
        staffCodeInput.addEventListener('input', (e) => {
            e.target.value = e.target.value.replace(/\s+/g, '').toUpperCase();
        });
    }

    // D. Eksekusi Login Owner
    formLogin.addEventListener('submit', async (e) => {
        e.preventDefault();
        const phone = document.getElementById('login-phone').value;
        const pin = document.getElementById('login-pin').value;
        
        btnLogin.innerText = 'Memeriksa...';
        btnLogin.disabled = true;

        try {
            const res = await api.request('/auth/login', {
                method: 'POST',
                body: JSON.stringify({ phone, pin })
            });
            api.setToken(res.access_token);
            
            // Simpan profil kasir di LocalStorage untuk mekanisme Silent Re-Login
            localStorage.setItem('auth_payload', JSON.stringify({ type: 'owner', phone: phone }));
            
            await checkAuthState(); 
        } catch (err) {
            alert(err.message);
        } finally {
            btnLogin.innerText = 'Masuk ke Warung';
            btnLogin.disabled = false;
        }
    });

    // E. Eksekusi Login Staff (Magical Join)
    formStaffLogin.addEventListener('submit', async (e) => {
        e.preventDefault();
        const merchant_code = document.getElementById('staff-merchant-code').value;
        const name = document.getElementById('staff-name').value;
        const pin = document.getElementById('staff-pin').value;
        
        btnStaffLogin.innerText = 'Menyambungkan...';
        btnStaffLogin.disabled = true;

        try {
            const res = await api.request('/auth/staff/login', {
                method: 'POST',
                body: JSON.stringify({ merchant_code, name, pin })
            });
            api.setToken(res.access_token);
            
            // Simpan profil kasir di LocalStorage untuk mekanisme Silent Re-Login
            localStorage.setItem('auth_payload', JSON.stringify({ type: 'staff', merchant_code, name }));

            await checkAuthState(); 
        } catch (err) {
            alert(err.message);
        } finally {
            btnStaffLogin.innerText = 'Masuk Bekerja';
            btnStaffLogin.disabled = false;
        }
    });

    // F. Eksekusi Register Owner
    formRegister.addEventListener('submit', async (e) => {
        e.preventDefault();
        const phone = document.getElementById('reg-phone').value;
        const pin = document.getElementById('reg-pin').value;
        const referred_by = document.getElementById('reg-ref').value;
        
        btnRegister.innerText = 'Mendaftarkan...';
        btnRegister.disabled = true;

        try {
            const res = await api.request('/auth/register', {
                method: 'POST',
                body: JSON.stringify({ phone, pin, referred_by_phone: referred_by || null })
            });
            alert('Sukses! Sistem telah mengirimkan kode instruksi. Silakan ikuti instruksi via WhatsApp Bot kami.');
            const nomorBot = "6281234567890"; 
            window.location.href = `https://wa.me/${nomorBot}?text=${res.verif_code}`;
        } catch (err) {
            alert(err.message);
            btnRegister.innerText = 'Daftar Sekarang';
            btnRegister.disabled = false;
        }
    });

    // G. EKSEKUSI PENYELESAIAN TUTORIAL
    const btnFinishTutorial = document.getElementById('btn-finish-tutorial');
    const btnTutorialMic = document.getElementById('btn-tutorial-mic');
    const statusMic = document.getElementById('tutorial-mic-status');

    if (btnFinishTutorial) {
        btnFinishTutorial.addEventListener('click', async () => {
            btnFinishTutorial.innerText = 'Menyiapkan Warung...';
            btnFinishTutorial.disabled = true;
            try {
                await api.request('/merchant/complete-tutorial', { method: 'POST' });
                alert("🎉 Luar Biasa! Anda sudah siap berjualan.\n\nSemua data pesanan latihan tadi telah dihapus bersih.\n\nSebagai modal awal, kami telah menyuntikkan Kuota Gratis Rp 14.000 ke dompet Anda. Selamat melayani pelanggan!");
                await checkAuthState();
            } catch (err) {
                alert(err.message);
                btnFinishTutorial.innerText = 'Tutup Warung Latihan & Mulai Jualan 🚀';
                btnFinishTutorial.disabled = false;
            }
        });
    }

    if (btnTutorialMic) {
        btnTutorialMic.addEventListener('touchstart', (e) => {
            e.preventDefault();
            btnTutorialMic.classList.remove('pulse-animation');
            btnTutorialMic.style.backgroundColor = '#EF4444'; 
            statusMic.classList.remove('hidden');
        });
        btnTutorialMic.addEventListener('touchend', (e) => {
            e.preventDefault();
            btnTutorialMic.classList.add('pulse-animation');
            btnTutorialMic.style.backgroundColor = ''; 
            statusMic.classList.add('hidden');
            alert('Latihan merekam berhasil! Suara Anda sangat jelas. Lanjutkan menekan tombol Mulai Jualan di bawah.');
        });
    }

    // H. LOGIKA DASBOR, DOMPET, DAN TIM (KHUSUS OWNER)
    const btnToDashboard = document.getElementById('btn-to-dashboard');
    const btnBackKanban = document.getElementById('btn-back-kanban');
    
    // Logika Logout
    const btnLogout = document.getElementById('btn-logout');
    if (btnLogout) {
        btnLogout.addEventListener('click', () => {
            if(confirm("Apakah Anda yakin ingin keluar?")) {
                api.logout();
            }
        });
    }

    if (btnToDashboard) {
        btnToDashboard.addEventListener('click', async () => {
            navigateTo('view-dashboard');
            try {
                const me = await api.request('/auth/me');
                document.getElementById('dash-merchant-code').innerText = me.merchant_code || "BELUM ADA";
                document.getElementById('dash-tier-info').innerText = `Paket: ${me.tier}`;
                
                const staffSection = document.getElementById('dashboard-staff-section');
                if (me.tier === 'PLUS') {
                    staffSection.style.display = 'block';
                    loadStaffAndSessions(); 
                } else {
                    staffSection.style.display = 'none';
                }

                const dashData = await api.request('/dashboard/');
                document.getElementById('dash-revenue').innerText = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR' }).format(dashData.revenue_today);
                document.getElementById('dash-orders').innerText = dashData.total_orders_today;

                const walletData = await api.request('/wallet/history');
                document.getElementById('dash-balance').innerText = walletData.current_balance.toLocaleString('id-ID');
                
                const listEl = document.getElementById('wallet-history-list');
                listEl.innerHTML = '';
                
                if (walletData.history.length === 0) {
                    listEl.innerHTML = '<li class="empty-state" style="justify-content: center;">Belum ada transaksi di dompet.</li>';
                } else {
                    walletData.history.forEach(item => {
                        const isPlus = item.type === 'IN';
                        const amountStr = (isPlus ? '+' : '-') + ' Rp ' + Math.abs(item.amount).toLocaleString('id-ID');
                        const colorClass = isPlus ? 'text-green' : 'text-red';
                        listEl.innerHTML += `
                            <li>
                                <div class="hist-left">
                                    <span class="hist-desc">${item.description}</span>
                                    <span class="hist-date">${item.created_at}</span>
                                </div>
                                <span class="hist-amount ${colorClass}">${amountStr}</span>
                            </li>
                        `;
                    });
                }
            } catch (err) {
                console.error("Gagal memuat dasbor:", err);
            }
        });
    }

    if (btnBackKanban) {
        btnBackKanban.addEventListener('click', () => {
            navigateTo('view-kanban');
        });
    }

    async function loadStaffAndSessions() {
        try {
            const sessionRes = await api.request('/auth/sessions');
            const sessionList = document.getElementById('session-list');
            sessionList.innerHTML = '';
            
            if (!sessionRes.sessions || sessionRes.sessions.length === 0) {
                sessionList.innerHTML = '<li class="empty-state" style="justify-content: center;">Tidak ada perangkat aktif.</li>';
            } else {
                sessionRes.sessions.forEach(sess => {
                    const userLabel = sess.staff_id ? "Staff" : "Owner";
                    sessionList.innerHTML += `
                        <li>
                            <div class="hist-left">
                                <span class="hist-desc">${userLabel} - ${sess.device_info || 'Unknown Device'}</span>
                                <span class="hist-date">Terakhir aktif: ${new Date(sess.last_active).toLocaleString()}</span>
                            </div>
                            <button class="btn-sm btn-danger" onclick="kickSession('${sess.id}')">Keluarkan</button>
                        </li>
                    `;
                });
            }
        } catch (err) {
            console.error("Gagal memuat data staf/sesi:", err);
        }
    }
});

window.kickSession = async function(sessionId) {
    if(!confirm("Yakin ingin mengeluarkan perangkat ini secara paksa?")) return;
    try {
        await api.request(`/auth/sessions/${sessionId}`, { method: 'DELETE' });
        alert("Perangkat berhasil dikeluarkan.");
        document.getElementById('btn-to-dashboard').click();
    } catch(err) {
        alert("Gagal mengeluarkan perangkat: " + err.message);
    }
}

// ==========================================
// FITUR GLOBAL: MODAL SILENT RE-LOGIN 
// ==========================================
window.promptSilentRelogin = function() {
    return new Promise((resolve) => {
        // Ambil data identitas yang disimpan saat awal login
        const payloadStr = localStorage.getItem('auth_payload');
        if (!payloadStr) {
            api.logout();
            resolve(null);
            return;
        }
        const authPayload = JSON.parse(payloadStr);

        // Bangun elemen overlay transparan hitam
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(15, 23, 42, 0.8);z-index:9999;display:flex;justify-content:center;align-items:center;padding:20px;';
        
        const box = document.createElement('div');
        box.style.cssText = 'background:white;padding:30px 25px;border-radius:24px;width:100%;max-width:350px;text-align:center;box-shadow: 0 10px 25px rgba(0, 0, 0, 0.2);';
        
        box.innerHTML = `
            <div style="font-size:40px; margin-bottom:10px;">🔒</div>
            <h3 style="color:var(--text-main);margin-bottom:10px;font-size:18px;">Verifikasi Keamanan</h3>
            <p style="font-size:13px;color:var(--text-muted);margin-bottom:20px;">Sesi telah berakhir. Masukkan PIN Anda untuk melanjutkan tanpa kehilangan pesanan.</p>
            <input type="password" id="silent-pin-input" placeholder="PIN" maxlength="6" inputmode="numeric" style="width:100%;padding:15px;border:1px solid #E2E8F0;border-radius:12px;margin-bottom:15px;text-align:center;font-size:20px;letter-spacing:10px;">
            <button id="btn-silent-relogin" class="btn-primary" style="width:100%;padding:15px;border-radius:12px;border:none;background:var(--primary);color:white;font-weight:bold;margin-bottom:10px;">Lanjutkan Transaksi</button>
            <button id="btn-silent-cancel" style="width:100%;padding:10px;background:none;border:none;color:var(--danger);font-weight:600;">Keluar Paksa</button>
        `;
        
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        
        const pinInput = box.querySelector('#silent-pin-input');
        const btnSubmit = box.querySelector('#btn-silent-relogin');
        const btnCancel = box.querySelector('#btn-silent-cancel');
        
        // Auto-focus ke input PIN
        setTimeout(() => pinInput.focus(), 100);
        
        btnCancel.onclick = () => {
            document.body.removeChild(overlay);
            api.logout();
            resolve(null);
        };

        btnSubmit.onclick = async () => {
            const pin = pinInput.value;
            if(!pin) return;
            
            btnSubmit.innerText = 'Memeriksa...';
            btnSubmit.disabled = true;
            
            try {
                const BASE_URL = 'http://localhost:8000/api/v1'; // Pastikan sesuai dengan env
                let res;

                if (authPayload.type === 'owner') {
                    const req = await fetch(`${BASE_URL}/auth/login`, {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({ phone: authPayload.phone, pin: pin })
                    });
                    res = await req.json();
                } else {
                    const req = await fetch(`${BASE_URL}/auth/staff/login`, {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({ merchant_code: authPayload.merchant_code, name: authPayload.name, pin: pin })
                    });
                    res = await req.json();
                }
                
                if (res.access_token) {
                    api.setToken(res.access_token);
                    document.body.removeChild(overlay);
                    resolve(res.access_token);
                } else {
                    alert(res.detail || 'PIN Salah.');
                    pinInput.value = '';
                    btnSubmit.innerText = 'Lanjutkan Transaksi';
                    btnSubmit.disabled = false;
                }
            } catch(err) {
                alert('Gagal menyambung ke server.');
                btnSubmit.innerText = 'Lanjutkan Transaksi';
                btnSubmit.disabled = false;
            }
        };
    });
};

// ==========================================
// GAP 6: PENJAGA GERBANG ANTI "ZOMBIE KEYBOARD"
// ==========================================
// Memastikan semua input PIN dan Nomor HP menolak keras copy-paste huruf,
// meskipun keyboard bawaan HP mengabaikan aturan inputmode="numeric".
document.addEventListener('input', (e) => {
    if (e.target.tagName === 'INPUT') {
        const targetId = e.target.id.toLowerCase();
        // Cegat hanya pada kolom yang berhubungan dengan PIN atau Nomor HP
        if (targetId.includes('pin') || targetId.includes('phone') || targetId.includes('tel')) {
            // Paksa ganti karakter apapun yang BUKAN angka (\D) menjadi string kosong
            e.target.value = e.target.value.replace(/\D/g, '');
        }
    }
});


// ==========================================
// LOGIKA IN-APP SUPPORT TICKET (MQA & CHAT)
// ==========================================
let currentActiveTicketId = null;
let currentTicketCategory = null;

document.addEventListener('DOMContentLoaded', () => {
    const btnMenuBantuan = document.getElementById('menu-bantuan');
    const modalSupport = document.getElementById('support-modal');
    const btnCloseSupport = document.getElementById('btn-close-support');
    
    // Tampilan
    const viewMQA = document.getElementById('support-view-mqa');
    const viewFAQ = document.getElementById('support-view-faq');
    const viewChat = document.getElementById('support-view-chat');
    
    // Buka Modal Bantuan
    if (btnMenuBantuan) {
        btnMenuBantuan.addEventListener('click', async () => {
            // Reset Tampilan
            viewFAQ.classList.add('hidden');
            viewChat.classList.add('hidden');
            viewMQA.classList.remove('hidden');
            
            // Tampilkan Modal
            modalSupport.classList.remove('hidden');
            
            // Hapus titik merah jika ada
            const badgeMenu = document.getElementById('badge-menu-support');
            const badgeNav = document.getElementById('badge-nav-profile');
            if(badgeMenu) badgeMenu.classList.add('hidden');
            if(badgeNav) badgeNav.classList.add('hidden');
            
            // Cek apakah ada tiket aktif dari server
            try {
                const activeTicket = await api.request('/reports/active');
                if (activeTicket && activeTicket.id) {
                    currentActiveTicketId = activeTicket.id;
                    renderChatUI(activeTicket);
                }
            } catch (err) {
                // 404 (Tidak ada tiket aktif), biarkan di halaman MQA
                console.log("Tidak ada laporan aktif.");
            }
        });
    }
    
    // Tutup Modal
    if (btnCloseSupport) {
        btnCloseSupport.addEventListener('click', () => {
            modalSupport.classList.add('hidden');
        });
    }
    
    // Tombol Kirim Pesan / Bikin Tiket Baru
    const btnSendSupport = document.getElementById('btn-send-support');
    const inputSupportMsg = document.getElementById('support-msg-input');
    
    if (btnSendSupport) {
        btnSendSupport.addEventListener('click', async () => {
            const msg = inputSupportMsg.value.trim();
            if (msg.length < 5) {
                alert("Pesan terlalu pendek. Jelaskan sedikit lebih detail ya.");
                return;
            }
            
            btnSendSupport.innerText = '...';
            btnSendSupport.disabled = true;
            
            try {
                let response;
                
                // Info HP disedot diam-diam
                const deviceInfo = navigator.userAgent.substring(0, 50); 
                
                if (currentActiveTicketId) {
                    // Balas tiket yang sudah ada
                    response = await api.request(`/reports/${currentActiveTicketId}/reply`, {
                        method: 'POST',
                        body: JSON.stringify({ role: "kasir", message: msg })
                    });
                } else {
                    // Bikin tiket baru
                    response = await api.request('/reports/', {
                        method: 'POST',
                        body: JSON.stringify({ 
                            kategori: currentTicketCategory || "Lainnya", 
                            message: msg,
                            info_hp_kasir: deviceInfo
                        })
                    });
                    currentActiveTicketId = response.id;
                }
                
                inputSupportMsg.value = '';
                renderChatUI(response);
            } catch (err) {
                alert("Gagal mengirim laporan: " + err.message);
            } finally {
                btnSendSupport.innerText = 'Kirim';
                btnSendSupport.disabled = false;
            }
        });
    }
});

// Transisi UI Support via global function agar bisa dipanggil inline onClick
window.showSupportFAQ = function(kategori) {
    const viewMQA = document.getElementById('support-view-mqa');
    const viewFAQ = document.getElementById('support-view-faq');
    const title = document.getElementById('faq-title');
    const content = document.getElementById('faq-content');
    const btnLanjut = document.getElementById('btn-lanjut-lapor');
    
    currentTicketCategory = kategori === 'printer' ? 'Printer Error' : 'Kendala Suara';
    
    if (kategori === 'printer') {
        title.innerText = "🖨️ Printer Bluetooth Error";
        content.innerHTML = `
            1. Pastikan Bluetooth di HP Anda menyala.<br>
            2. Pastikan lampu indikator di printer menyala (tidak merah/kedip).<br>
            3. Pastikan kertas termal tidak terbalik (bagian halus di atas).<br>
            4. Masuk ke menu 'Lainnya' > 'Printer' untuk menyambungkan ulang.
        `;
    } else {
        title.innerText = "🎙️ Suara Tidak Dikenali AI";
        content.innerHTML = `
            1. Pastikan Anda <b>menahan</b> tombol ungu sampai selesai bicara.<br>
            2. Hindari angin kencang (seperti kipas angin) langsung ke mic HP.<br>
            3. Jika nama menu sering salah tangkap, Anda bisa mengeditnya manual, sistem akan otomatis mempelajari ucapan Anda untuk transaksi berikutnya.
        `;
    }
    
    // Ganti aksi tombol "Tetap Lapor" sesuai kategori
    btnLanjut.onclick = () => window.openSupportChat(currentTicketCategory);
    
    viewMQA.classList.add('hidden');
    viewFAQ.classList.remove('hidden');
};

window.backToSupportMQA = function() {
    document.getElementById('support-view-faq').classList.add('hidden');
    document.getElementById('support-view-mqa').classList.remove('hidden');
    currentTicketCategory = null;
};

window.openSupportChat = function(kategori) {
    currentTicketCategory = kategori === 'lainnya' ? 'Lainnya' : kategori;
    
    document.getElementById('support-view-mqa').classList.add('hidden');
    document.getElementById('support-view-faq').classList.add('hidden');
    document.getElementById('support-view-chat').classList.remove('hidden');
    
    // Kosongkan area chat, biarkan user ngetik laporan pertamanya
    document.getElementById('support-chat-history').innerHTML = `
        <div style="text-align:center; color:var(--text-muted); font-size:12px; margin-top:20px;">
            Ceritakan detail kendala (${currentTicketCategory}) Anda di bawah.
        </div>
    `;
    document.getElementById('support-ticket-status').innerText = 'Siap mengirim laporan baru...';
    document.getElementById('support-ticket-status').style.background = '#E0E7FF';
    document.getElementById('support-ticket-status').style.color = '#1E3A8A';
};

// Fungsi Render Obrolan
function renderChatUI(ticketData) {
    document.getElementById('support-view-mqa').classList.add('hidden');
    document.getElementById('support-view-faq').classList.add('hidden');
    document.getElementById('support-view-chat').classList.remove('hidden');
    
    const statusBox = document.getElementById('support-ticket-status');
    if (ticketData.status === 'OPEN') {
        statusBox.innerText = 'Laporan sedang antre. Mohon tunggu balasan tim kami.';
        statusBox.style.background = '#FEF3C7';
        statusBox.style.color = '#B45309';
    } else if (ticketData.status === 'WAITING_USER') {
        statusBox.innerText = 'Tim kami telah membalas. Silakan balas kembali jika belum jelas.';
        statusBox.style.background = '#D1FAE5';
        statusBox.style.color = '#065F46';
    } else if (ticketData.status === 'RESOLVED') {
        statusBox.innerText = 'Tiket telah ditutup. Laporan dianggap selesai.';
        statusBox.style.background = '#E2E8F0';
        statusBox.style.color = '#475569';
    }
    
    const chatContainer = document.getElementById('support-chat-history');
    chatContainer.innerHTML = '';
    
    if (ticketData.chat_history && ticketData.chat_history.length > 0) {
        ticketData.chat_history.forEach(msg => {
            if (msg.role === 'system') {
                chatContainer.innerHTML += `
                    <div style="text-align:center; font-size:11px; color:#94A3B8; margin: 10px 0;">
                        --- ${msg.message} ---
                    </div>
                `;
                return;
            }
            
            const isKasir = msg.role === 'kasir';
            const bubbleClass = isKasir ? 'bubble-kasir' : 'bubble-admin';
            const senderName = isKasir ? 'Anda' : 'Admin Teknis';
            
            chatContainer.innerHTML += `
                <div class="support-chat-bubble ${bubbleClass}">
                    <div style="font-size:10px; opacity:0.8; margin-bottom:4px;">${senderName}</div>
                    <div>${msg.message}</div>
                </div>
            `;
        });
        
        // Auto scroll ke bawah
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }
}
