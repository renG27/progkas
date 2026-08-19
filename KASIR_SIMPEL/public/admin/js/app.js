document.addEventListener('DOMContentLoaded', () => {
    
    // --- ROUTING SYSTEM ---
    function navigateTo(viewId) {
        document.querySelectorAll('.main-content .view').forEach(el => el.classList.remove('active'));
        const targetView = document.getElementById(viewId);
        if(targetView) targetView.classList.add('active');
        
        document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
        const activeNav = document.querySelector(`.nav-item[data-target="${viewId}"]`);
        if(activeNav) activeNav.classList.add('active');

        if(viewId === 'view-dashboard') loadDashboard();
        if(viewId === 'view-merchants') loadMerchants();
        if(viewId === 'view-support') loadSupportTickets();
        if(viewId === 'view-seed-master') loadSeedCategories(); // Load Master Kamus
        if(viewId === 'view-settings') loadSettings();
    }

    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            const target = e.target.getAttribute('data-target');
            if(target) navigateTo(target);
        });
    });

    window.navigateTo = navigateTo; 

    // --- INIT APP ---
    if (api.getToken()) {
        document.getElementById('view-login').style.display = 'none';
        document.getElementById('main-layout').style.display = 'flex';
        loadDashboard();
    }

    // --- LOGIN ADMIN ---
    document.getElementById('admin-login-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const user = document.getElementById('admin-user').value;
        const pin = document.getElementById('admin-pin').value;
        const btn = document.getElementById('btn-login');

        btn.innerText = 'Mengautentikasi...';
        try {
            const res = await api.request('/auth/login', { 
                method: 'POST', body: JSON.stringify({ phone: user, pin: pin }) 
            });
            
            api.setToken(res.access_token);
            document.getElementById('view-login').style.display = 'none';
            document.getElementById('main-layout').style.display = 'flex';
            loadDashboard();
        } catch (err) {
            alert(err.message);
        } finally {
            btn.innerText = 'Login Akses Penuh';
        }
    });

    // --- LOAD DASHBOARD ---
    async function loadDashboard() {
        try {
            const data = await api.request('/admin/dashboard');
            document.getElementById('met-total-merch').innerText = data.merchants_total;
            document.getElementById('met-active-today').innerText = data.merchants_active_today;
            document.getElementById('met-revenue').innerText = 'Rp ' + data.revenue_today_rp.toLocaleString('id-ID');
            document.getElementById('met-topup').innerText = 'Rp ' + data.topup_today_rp.toLocaleString('id-ID');
        } catch (err) {
            console.error("Gagal load dashboard", err);
        }
    }

    // --- LOAD MERCHANTS ---
    window.loadMerchants = async function() {
        const query = document.getElementById('search-merchant').value;
        const tbody = document.getElementById('merchant-table-body');
        tbody.innerHTML = '<tr><td colspan="6">Memuat data...</td></tr>';
        
        try {
            const url = query ? `/admin/merchants?query=${query}` : `/admin/merchants`;
            const data = await api.request(url);
            
            tbody.innerHTML = '';
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6">Tidak ada merchant ditemukan.</td></tr>';
                return;
            }

            data.forEach(m => {
                const badgeClass = m.status === 'ACTIVE' ? 'active' : 'suspended';
                tbody.innerHTML += `
                    <tr>
                        <td style="font-family: monospace; font-weight: bold;">${m.merchant_code || '-'}</td>
                        <td>${m.phone}</td>
                        <td>${m.tier}</td>
                        <td>Rp ${m.balance.toLocaleString('id-ID')}</td>
                        <td><span class="badge ${badgeClass}">${m.status}</span></td>
                        <td>
                            <button class="btn-sm btn-action" onclick="viewTimeline('${m.id}', '${m.merchant_code || m.phone}')">Timeline</button>
                        </td>
                    </tr>
                `;
            });
        } catch (err) {
            tbody.innerHTML = '<tr><td colspan="6">Gagal memuat data.</td></tr>';
        }
    }

    document.getElementById('search-merchant').addEventListener('keyup', (e) => {
        if (e.key === 'Enter') loadMerchants();
    });

    // --- LOAD TIMELINE ---
    window.viewTimeline = async function(merchantId, displayName) {
        navigateTo('view-timeline');
        document.getElementById('tl-merchant-name').innerText = `Riwayat: ${displayName}`;
        const tlList = document.getElementById('timeline-list');
        tlList.innerHTML = '<p>Memuat rekam jejak...</p>';

        document.getElementById('btn-adjust-balance').onclick = () => adjustBalance(merchantId);
        document.getElementById('btn-suspend-toggle').onclick = () => toggleSuspend(merchantId);

        try {
            const data = [
                { created_at: new Date().toISOString(), event_type: "VOICE_SUCCESS", description: 'Pesanan lunas - Tunai' },
                { created_at: new Date(Date.now() - 60000).toISOString(), event_type: "VOICE_SUCCESS", description: 'AI sukses mengenali: "Nasgor ayam dua"' },
                { created_at: new Date(Date.now() - 3600000).toISOString(), event_type: "LOGIN", description: 'Login dari Android' },
            ];

            tlList.innerHTML = '';
            data.forEach(log => {
                let typeClass = 'success';
                if(log.event_type.includes('ERROR')) typeClass = 'error';
                else if(log.event_type === 'LOGIN') typeClass = ''; 

                const timeStr = new Date(log.created_at).toLocaleTimeString('id-ID', {hour: '2-digit', minute:'2-digit'});
                tlList.innerHTML += `
                    <div class="timeline-item ${typeClass}">
                        <span class="tl-time">${timeStr} - ${log.event_type}</span>
                        <div class="tl-desc">${log.description}</div>
                    </div>
                `;
            });
        } catch (err) {
            tlList.innerHTML = '<p>Gagal memuat timeline.</p>';
        }
    }

    async function adjustBalance(merchantId) {
        const amount = prompt("Masukkan nominal koreksi saldo (Gunakan minus untuk memotong, contoh: -5000):");
        if (!amount || isNaN(amount)) return;
        const reason = prompt("Alasan koreksi (Wajib untuk Audit Log):");
        if (!reason) return;

        try {
            await api.request(`/admin/merchants/${merchantId}/adjust-balance`, {
                method: 'POST', body: JSON.stringify({ amount: parseInt(amount), description: reason })
            });
            alert("Saldo berhasil dikoreksi.");
        } catch (err) { alert(err.message); }
    }

    async function toggleSuspend(merchantId) {
        const action = confirm("Apakah Anda ingin memblokir/mengaktifkan akun warung ini?") ? "SUSPEND" : "ACTIVATE";
        const reason = prompt("Alasan tindakan ini:");
        if (!reason) return;

        try {
            await api.request(`/admin/merchants/${merchantId}/suspend`, {
                method: 'POST', body: JSON.stringify({ action: action, reason: reason })
            });
            alert("Status berhasil diubah.");
        } catch (err) { alert(err.message); }
    }

    // --- SYSTEM SUPPORT / KENDALA (IN-APP TICKETING) ---
    let currentAdminTicketId = null;

    window.loadSupportTickets = async function() {
        const tbody = document.getElementById('support-table-body');
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">Memuat tiket bantuan...</td></tr>';
        
        try {
            const data = await api.request('/admin/reports'); 
            
            tbody.innerHTML = '';
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">Tidak ada keluhan aktif. Sistem aman.</td></tr>';
                return;
            }

            data.forEach(t => {
                let badgeClass = 'active'; 
                if (t.status === 'WAITING_USER') badgeClass = 'suspended'; 
                if (t.status === 'RESOLVED') badgeClass = 'success'; 
                
                const timeStr = new Date(t.created_at).toLocaleString('id-ID', {day: 'numeric', month: 'short', hour: '2-digit', minute:'2-digit'});
                
                tbody.innerHTML += `
                    <tr>
                        <td>${timeStr}</td>
                        <td style="font-weight:bold;">${t.merchant_id}</td>
                        <td>${t.kategori}</td>
                        <td><span class="badge ${badgeClass}">${t.status}</span></td>
                        <td>
                            <button class="btn-sm btn-action" onclick='openAdminChat(${JSON.stringify(t)})'>Tanggapi</button>
                        </td>
                    </tr>
                `;
            });
        } catch (err) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;">Gagal memuat tiket bantuan.</td></tr>';
        }
    }

    window.openAdminChat = function(ticket) {
        currentAdminTicketId = ticket.id;
        document.getElementById('admin-chat-title').innerText = `Tiket: ${ticket.kategori} (${ticket.merchant_id})`;
        
        const chatContainer = document.getElementById('admin-chat-history');
        chatContainer.innerHTML = '';

        if (ticket.chat_history) {
            ticket.chat_history.forEach(msg => {
                if (msg.role === 'system') {
                    chatContainer.innerHTML += `<div style="text-align:center; font-size:11px; color:var(--text-muted); margin: 5px 0;">-- ${msg.message} --</div>`;
                    return;
                }
                
                const isAdmin = msg.role === 'admin';
                const alignStyle = isAdmin ? 'align-self: flex-end; background: var(--primary); color: white;' : 'align-self: flex-start; background: #E2E8F0; color: #1E293B;';
                
                chatContainer.innerHTML += `
                    <div style="padding: 10px 14px; border-radius: 12px; max-width: 85%; font-size: 13px; line-height: 1.4; ${alignStyle}">
                        <div style="font-size: 10px; opacity: 0.7; margin-bottom: 4px;">${msg.role.toUpperCase()}</div>
                        <div>${msg.message}</div>
                    </div>
                `;
            });
        }
        
        document.getElementById('admin-chat-modal').style.display = 'flex';
        setTimeout(() => chatContainer.scrollTop = chatContainer.scrollHeight, 50);
    }

    document.getElementById('btn-admin-reply').addEventListener('click', async () => {
        const input = document.getElementById('admin-chat-input');
        const msg = input.value.trim();
        if(!msg) return;
        
        const btn = document.getElementById('btn-admin-reply');
        btn.disabled = true; 
        btn.innerText = '...';
        
        try {
            const res = await api.request(`/reports/${currentAdminTicketId}/reply`, {
                method: 'POST', 
                body: JSON.stringify({ role: 'admin', message: msg })
            });
            input.value = '';
            openAdminChat(res); 
            loadSupportTickets(); 
        } catch(e) {
            alert("Gagal mengirim balasan: " + e.message);
        } finally {
            btn.disabled = false; 
            btn.innerText = 'Kirim';
        }
    });

    document.getElementById('btn-admin-resolve').addEventListener('click', async () => {
        if(!confirm('Yakin ingin menutup tiket ini secara permanen?')) return;
        try {
            await api.request(`/reports/${currentAdminTicketId}/resolve`, { method: 'PUT' });
            document.getElementById('admin-chat-modal').style.display = 'none';
            loadSupportTickets();
        } catch(e) {
            alert(e.message);
        }
    });

    // --- AI PLAYGROUND LOGIC ---
    document.getElementById('btn-test-ai').addEventListener('click', async () => {
        const fileInput = document.getElementById('pg-audio-file');
        if (!fileInput.files.length) return alert("Pilih file audio terlebih dahulu!");

        const file = fileInput.files[0];
        const formData = new FormData();
        formData.append('audio', file);

        const btn = document.getElementById('btn-test-ai');
        btn.innerText = '⏳ Membedah Suara...';
        btn.disabled = true;

        try {
            const token = api.getToken();
            const res = await fetch(`http://localhost:8000/api/v1/admin/ai/playground`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: formData
            });

            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || 'Gagal memproses audio');

            document.getElementById('pg-results').style.display = 'block';
            
            document.getElementById('pg-time-total').innerText = `${data.timing.total_ms || 0} ms`;
            document.getElementById('pg-time-whisper').innerText = `${data.timing.whisper_ms || 0} ms`;
            document.getElementById('pg-time-llm').innerText = `${data.timing.llm_ms || 0} ms`;

            document.getElementById('pg-step1-whisper').innerText = data.step_1_whisper || "Tidak ada hasil.";

            const cardRegexCache = document.getElementById('card-regex-cache');
            const cardLlm = document.getElementById('card-llm-process');
            
            if (data.step_2_regex || data.step_3_cache) {
                cardRegexCache.style.display = 'block';
                cardLlm.style.display = 'none'; 
                document.getElementById('pg-step2-title').innerText = data.step_2_regex ? "2. Dipotong oleh REGEX" : "2. Dipotong oleh CACHE";
                document.getElementById('pg-step2-bypass').innerText = data.step_2_regex || data.step_3_cache;
            } else {
                cardRegexCache.style.display = 'none';
                cardLlm.style.display = 'block'; 
                document.getElementById('pg-step3-prompt').innerText = data.step_4_prompt || "-";
                document.getElementById('pg-step4-llm').innerText = data.step_5_llm_raw || "-";
            }

            document.getElementById('pg-step5-json').innerText = JSON.stringify(data.final_json, null, 2);

        } catch (err) {
            alert("Error Playground: " + err.message);
        } finally {
            btn.innerText = 'Proses Audio 🚀';
            btn.disabled = false;
        }
    });

    // ==========================================
    // MASTER KAMUS AI (BANK MENU) LOGIC
    // ==========================================
    let currentSeedCategoryId = null;

    window.loadSeedCategories = async function() {
        const tbody = document.getElementById('seed-category-tbody');
        tbody.innerHTML = '<tr><td colspan="3" style="text-align:center;">Memuat kategori...</td></tr>';
        
        try {
            const data = await api.request('/admin/seeds/categories');
            tbody.innerHTML = '';
            if (data.length === 0) {
                tbody.innerHTML = '<tr><td colspan="3" style="text-align:center;">Belum ada kategori kamus.</td></tr>';
                return;
            }

            data.forEach(cat => {
                tbody.innerHTML += `
                    <tr>
                        <td style="font-weight:bold;">${cat.name}</td>
                        <td>${cat.total_items} items</td>
                        <td>
                            <button class="btn-sm btn-action" onclick="viewSeedCategory('${cat.id}', '${cat.name}')">Kelola Item</button>
                            <button class="btn-sm btn-danger" onclick="deleteSeedCategory('${cat.id}')">Hapus</button>
                        </td>
                    </tr>
                `;
            });
        } catch(err) {
            tbody.innerHTML = `<tr><td colspan="3" style="text-align:center; color:red;">${err.message}</td></tr>`;
        }
    };

    window.createSeedCategory = async function() {
        const nameInput = document.getElementById('new-seed-category');
        const name = nameInput.value.trim();
        if(!name) return alert("Nama kategori tidak boleh kosong!");
        
        try {
            await api.request('/admin/seeds/categories', {
                method: 'POST',
                body: JSON.stringify({ name: name })
            });
            nameInput.value = '';
            loadSeedCategories();
        } catch(err) { alert(err.message); }
    };

    window.deleteSeedCategory = async function(id) {
        if(!confirm("Yakin hapus kategori ini beserta seluruh isinya?")) return;
        try {
            await api.request(`/admin/seeds/categories/${id}`, { method: 'DELETE' });
            loadSeedCategories();
        } catch(err) { alert(err.message); }
    };

    window.viewSeedCategory = async function(id, name) {
        currentSeedCategoryId = id;
        document.getElementById('seed-modal-title').innerText = `Kategori: ${name}`;
        document.getElementById('seed-detail-modal').style.display = 'flex';
        await loadSeedItems();
    };

    window.loadSeedItems = async function() {
        const container = document.getElementById('seed-items-container');
        container.innerHTML = '<div style="text-align:center;">Memuat data...</div>';
        
        try {
            const data = await api.request(`/admin/seeds/categories/${currentSeedCategoryId}/items`);
            container.innerHTML = '';
            
            if(data.length === 0) {
                container.innerHTML = '<div style="text-align:center; color:var(--text-muted);">Kosong. Tambahkan nama induk barang.</div>';
                return;
            }

            data.forEach(item => {
                let aliasesHtml = item.aliases.map(al => 
                    `<span style="display:inline-block; background:#E2E8F0; padding:4px 8px; border-radius:4px; font-size:11px; margin-right:5px; margin-bottom:5px;">
                        ${al.spoken_name} <span style="color:var(--danger); cursor:pointer; margin-left:4px;" onclick="deleteSeedAlias('${al.id}')">x</span>
                    </span>`
                ).join('');

                container.innerHTML += `
                    <div style="background:white; padding:15px; border-radius:8px; margin-bottom:10px; border:1px solid #E2E8F0;">
                        <div style="display:flex; justify-content:space-between; margin-bottom:10px;">
                            <strong style="color:var(--primary);">${item.canonical_name}</strong>
                            <button style="background:none; border:none; color:var(--danger); cursor:pointer; font-size:12px;" onclick="deleteSeedItem('${item.id}')">Hapus Item</button>
                        </div>
                        <div style="margin-bottom:10px;">${aliasesHtml}</div>
                        <div style="display:flex; gap:5px;">
                            <input type="text" id="new-alias-${item.id}" style="flex:1; padding:6px; font-size:12px; border:1px solid #CBD5E1; border-radius:4px;" placeholder="Tambah nama panggilan/alias...">
                            <button class="btn-sm btn-action" onclick="createSeedAlias('${item.id}')">Tambah</button>
                        </div>
                    </div>
                `;
            });
        } catch(err) {
            container.innerHTML = `<div style="text-align:center; color:red;">${err.message}</div>`;
        }
    };

    window.createSeedItem = async function() {
        const nameInput = document.getElementById('new-seed-item-name');
        const name = nameInput.value.trim();
        if(!name) return alert("Nama induk tidak boleh kosong!");

        try {
            await api.request(`/admin/seeds/categories/${currentSeedCategoryId}/items`, {
                method: 'POST',
                body: JSON.stringify({ canonical_name: name })
            });
            nameInput.value = '';
            loadSeedItems();
        } catch(err) { alert(err.message); }
    };

    window.deleteSeedItem = async function(itemId) {
        if(!confirm("Yakin hapus item ini?")) return;
        try {
            await api.request(`/admin/seeds/items/${itemId}`, { method: 'DELETE' });
            loadSeedItems();
        } catch(err) { alert(err.message); }
    };

    window.createSeedAlias = async function(itemId) {
        const aliasInput = document.getElementById(`new-alias-${itemId}`);
        const spoken = aliasInput.value.trim();
        if(!spoken) return alert("Alias tidak boleh kosong!");

        try {
            await api.request(`/admin/seeds/items/${itemId}/aliases`, {
                method: 'POST',
                body: JSON.stringify({ spoken_name: spoken })
            });
            loadSeedItems();
        } catch(err) { alert(err.message); }
    };

    window.deleteSeedAlias = async function(aliasId) {
        try {
            await api.request(`/admin/seeds/aliases/${aliasId}`, { method: 'DELETE' });
            loadSeedItems();
        } catch(err) { alert(err.message); }
    };

    // ==========================================
    // GLOBAL SETTINGS (PRICING & TWO-STEP VERIFICATION)
    // ==========================================
    async function loadSettings() {
        document.getElementById('setting-fee-basic').value = '';
        document.getElementById('setting-fee-plus').value = '';
        document.getElementById('setting-broadcast-msg').value = '';
    }

    document.getElementById('btn-save-settings').addEventListener('click', async () => {
        const feeBasic = document.getElementById('setting-fee-basic').value;
        const feePlus = document.getElementById('setting-fee-plus').value;

        if(!feeBasic || !feePlus) return alert("Harap isi nominal tarif Paket Dasar dan Paket Tim.");

        const btn = document.getElementById('btn-save-settings');
        btn.innerText = 'Menyimpan...';
        btn.disabled = true;

        try {
            const res = await api.request('/admin/settings/pricing', {
                method: 'PUT',
                body: JSON.stringify({ 
                    fee_basic: parseInt(feeBasic), 
                    fee_plus: parseInt(feePlus) 
                })
            });
            alert(res.message);
        } catch(e) {
            alert(e.message);
        } finally {
            btn.innerText = '💾 Simpan Konfigurasi (Diam-diam)';
            btn.disabled = false;
        }
    });

    document.getElementById('btn-broadcast-settings').addEventListener('click', () => {
        const msg = document.getElementById('setting-broadcast-msg').value.trim();
        if(!msg) {
            return alert("Pesan WhatsApp tidak boleh kosong jika Anda ingin melakukan Broadcast!");
        }
        
        document.getElementById('confirm-yakin-input').value = '';
        document.getElementById('danger-confirm-modal').style.display = 'flex';
    });

    document.getElementById('btn-cancel-danger').addEventListener('click', () => {
        document.getElementById('danger-confirm-modal').style.display = 'none';
    });

    document.getElementById('btn-execute-danger').addEventListener('click', async () => {
        const confirmText = document.getElementById('confirm-yakin-input').value;
        if(confirmText !== 'YAKIN') {
            return alert("Silakan ketik kata YAKIN dengan huruf besar semua untuk mengonfirmasi.");
        }

        const msg = document.getElementById('setting-broadcast-msg').value.trim();
        const btn = document.getElementById('btn-execute-danger');
        
        btn.innerText = 'Mengeksekusi...';
        btn.disabled = true;

        try {
            const res = await api.request('/admin/settings/broadcast', {
                method: 'POST',
                body: JSON.stringify({ message: msg })
            });
            alert(res.message);
            document.getElementById('danger-confirm-modal').style.display = 'none';
        } catch(e) {
            alert(e.message);
        } finally {
            btn.innerText = 'Eksekusi Broadcast';
            btn.disabled = false;
        }
    });
});
