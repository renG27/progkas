document.addEventListener('DOMContentLoaded', () => {
    // --- REFERENSI ELEMEN UI (HOME & KANBAN) ---
    const btnRecord = document.getElementById('btn-record-real');
    const statusMic = document.getElementById('real-mic-status');
    const orderList = document.getElementById('order-list');
    const emptyState = document.getElementById('empty-kanban');
    const homeActiveCount = document.getElementById('home-active-count');
    
    // --- REFERENSI ELEMEN STICKY CHECKOUT ---
    const checkoutTotal = document.getElementById('checkout-total-amount');
    const checkoutItemList = document.getElementById('checkout-item-list');
    const btnCheckoutMic = document.getElementById('btn-checkout-mic');
    const statusCheckoutMic = document.getElementById('checkout-mic-status');
    const btnPayCash = document.getElementById('btn-pay-cash');
    const btnPayQris = document.getElementById('btn-pay-qris');
    const btnQueueOrder = document.getElementById('btn-queue-order');
    const btnCancelCheckout = document.getElementById('btn-cancel-checkout');
    
    // --- REFERENSI MODAL KONFIRMASI AI (BOTTOM SHEET) ---
    const modalConfirm = document.getElementById('ai-confirm-modal');
    const modalBody = document.getElementById('modal-body-content');
    const modalTotalAmount = document.getElementById('modal-total-amount');
    const btnCloseModal = document.getElementById('btn-close-modal');
    const btnYes = document.getElementById('btn-confirm-yes');
    const btnEdit = document.getElementById('btn-confirm-edit');
    const editForm = document.getElementById('modal-edit-form');
    const btnSaveCorrection = document.getElementById('btn-save-correction');
    const modalActions = document.getElementById('modal-actions');
    
    let mediaRecorder;
    let audioChunks = [];
    
    // --- STATE KONTROL & KEAMANAN ---
    let isRecording = false;
    let isProcessing = false; 
    let isMicStarting = false; // GAP 9: Pencegah Phantom Double-Tap
    let recordTimeout;
    let pendingOrder = null;

    // --- VARIABEL IDEMPOTENCY VAULT ---
    let currentRequestId = null; 

    // --- VARIABEL RETRY (OFFLINE MODE) ---
    let failedAudioBlob = null; 
    let isRetryMode = false;
    
    // --- VARIABEL SMART EDIT, LIVE SYNC & CHECKOUT MODE ---
    let currentSyncVersion = 0;
    let syncTimeout = null; // Diubah untuk Adaptive Polling
    let lastActivityTime = Date.now(); // Pelacak idle time
    let activeTransactionId = null; 
    let currentCheckoutData = null; 
    let isCheckoutMode = false;

    // ==========================================
    // STATE & STORAGE: SISTEM SUARA (MUTE/UNMUTE)
    // ==========================================
    // Membaca pilihan kasir sebelumnya dari memori HP (Default: Tidak Bisu / false)
    window.isMuted = localStorage.getItem('soravenza_voice_muted') === 'true';
    const btnMuteVoice = document.getElementById('btn-mute-voice');

    if (btnMuteVoice) {
        // Set tampilan awal tombol sesuai isi memori
        btnMuteVoice.innerText = window.isMuted ? '🔇' : '🔊';

        // Event Listener Toggle Mute
        btnMuteVoice.addEventListener('click', () => {
            window.isMuted = !window.isMuted;
            localStorage.setItem('soravenza_voice_muted', window.isMuted.toString());
            btnMuteVoice.innerText = window.isMuted ? '🔇' : '🔊';
            
            // Bungkam paksa jika sedang ada suara yang sedang bicara saat tombol ditekan
            if (window.isMuted && 'speechSynthesis' in window) {
                window.speechSynthesis.cancel();
            }
        });
    }

    // --- PENDETEKSI AKTIVITAS KASIR (UNTUK ADAPTIVE POLLING) ---
    function resetActivityTimer() {
        lastActivityTime = Date.now();
    }
    // Dengarkan aktivitas di layar secara pasif agar tidak memberatkan UI
    document.addEventListener('touchstart', resetActivityTimer, { passive: true });
    document.addEventListener('click', resetActivityTimer, { passive: true });
    document.addEventListener('scroll', resetActivityTimer, { passive: true });
    
    // GAP 8: "Bangun Tidur Instan" - Paksa sinkronisasi saat aplikasi kembali dibuka dari background
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            resetActivityTimer();
            if (syncTimeout) clearTimeout(syncTimeout);
            runLiveSync(); // Eksekusi instan tanpa menunggu sisa timer lambat
        }
    });

    // --- FUNGSI UTILITAS NAVIGASI SPA ---
    function go(viewId) {
        if(typeof navigateTo === 'function') {
            navigateTo(viewId);
        } else {
            document.querySelectorAll('.view').forEach(el => {
                el.classList.remove('active');
                el.classList.add('hidden');
            });
            const target = document.getElementById(viewId);
            if(target) {
                target.classList.remove('hidden');
                target.classList.add('active');
            }
        }
    }

    // --- FUNGSI UPDATE BADGE (Home Screen) ---
    function updateActiveCountBadge() {
        if(homeActiveCount) {
            const count = document.querySelectorAll('.order-card').length;
            homeActiveCount.innerText = count;
        }
    }

    // --- LOGIKA TAPPING KARTU (SMART EDIT CONTEXT) ---
    orderList.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        const card = e.target.closest('.order-card');
        
        // GAP 4: Cegah interaksi jika kartu sedang dikunci oleh AI
        if (card && card.classList.contains('card-processing')) return;

        if (card) {
            const cardId = card.id.replace('card-', '');
            // Reset visual semua kartu ke default
            document.querySelectorAll('.order-card').forEach(c => {
                c.style.border = '1px solid #F1F5F9';
                c.style.backgroundColor = 'white';
            });
            if (activeTransactionId === cardId) {
                // Toggle Off: Batalkan mode edit
                activeTransactionId = null;
                if (!isProcessing && !isRetryMode) {
                    btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
                    statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
                }
            } else {
                // Toggle On: Aktifkan mode edit
                activeTransactionId = cardId;
                card.style.border = '2px solid var(--warning)'; 
                card.style.backgroundColor = '#FEF3C7';
                
                if (!isProcessing && !isRetryMode) {
                    btnRecord.innerHTML = `<span class="mic-icon">✏️</span>`;
                    statusMic.innerHTML = `Edit Pesanan #${cardId.slice(-4).toUpperCase()}<br><span style="font-size:12px; color:var(--warning);">Tahan mic dan ucapkan tambahan/hapus menu</span>`;
                }
                
                if(typeof appNavigate === 'function') {
                    appNavigate('view-home', document.querySelector('.nav-item:nth-child(1)'));
                }
            }
        }
    });

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.order-card') && !e.target.closest('.mic-container') && !e.target.closest('.modal-bottom-sheet') && !isCheckoutMode) {
            activeTransactionId = null;
            document.querySelectorAll('.order-card').forEach(c => {
                c.style.border = '1px solid #F1F5F9';
                c.style.backgroundColor = 'white';
            });
            if (!isRecording && !isProcessing && !isRetryMode) {
                btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
                statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
            }
        }
    });

    // --- FUNGSI MERENDER KARTU KANBAN ---
    function renderOrderCard(transactionId, orderData, appendMethod = 'afterbegin') {
        if(emptyState) emptyState.style.display = 'none';
        const existingCard = document.getElementById(`card-${transactionId}`);
        if (existingCard) existingCard.remove();
        
        const totalRp = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR' }).format(orderData.total_amount);
        const itemCount = orderData.items.reduce((sum, item) => sum + item.qty, 0);
        
        const cardHtml = `
            <div class="order-card" id="card-${transactionId}" style="transition: all 0.3s ease;">
                <div class="order-header">
                    <span class="order-id">${orderData.customer_name || 'Pelanggan'} #${transactionId.slice(-4).toUpperCase()}</span>
                    <button class="btn-more" onclick="promptCancelOrder('${transactionId}')">❌</button>
                </div>
                <p class="order-items-summary">${itemCount} item (Tap untuk edit)</p>
                <div class="order-total">${totalRp}</div>
                <p class="order-time">Baru saja</p>
                <div class="order-actions">
                    <button class="btn-check" onclick="completeOrder('${transactionId}', 'TUNAI')">✓</button>
                </div>
            </div>
        `;
        
        if (appendMethod === 'afterbegin') {
            orderList.insertAdjacentHTML('afterbegin', cardHtml);
        } else {
            orderList.insertAdjacentHTML('beforeend', cardHtml);
        }
        
        updateActiveCountBadge();
    }

    // --- FUNGSI STICKY CHECKOUT & SWIPE-TO-DELETE ---
    function openCheckout(transactionId, orderData, paymentIntent) {
        activeTransactionId = transactionId;
        currentCheckoutData = orderData;
        isCheckoutMode = true;
        
        renderCheckoutList(orderData);
        go('view-sticky-checkout');
        
        // ========================================================
        // EKSEKUSI SUARA PRE-PAYMENT (RULE OF TWO)
        // ========================================================
        if (typeof window.playCartAnnounce === 'function') {
            window.playCartAnnounce(orderData.items, orderData.total_amount);
        }
    }

    // --- GAP 5: FUNGSI BANTUAN CEGAH CHECKOUT KOSONG ---
    function updateCheckoutButtonState(totalAmount) {
        if (totalAmount <= 0) {
            if (btnPayCash) {
                btnPayCash.disabled = true;
                btnPayCash.innerText = 'PESANAN KOSONG';
                btnPayCash.style.opacity = '0.5';
            }
            if (btnPayQris) {
                btnPayQris.disabled = true;
                btnPayQris.innerText = 'KOSONG';
                btnPayQris.style.opacity = '0.5';
            }
        } else {
            if (btnPayCash) {
                btnPayCash.disabled = false;
                btnPayCash.innerText = 'LUNAS (CASH)';
                btnPayCash.style.opacity = '1';
            }
            if (btnPayQris) {
                btnPayQris.disabled = false;
                btnPayQris.innerText = 'QRIS';
                btnPayQris.style.opacity = '1';
            }
        }
    }

    function renderCheckoutList(orderData) {
        checkoutTotal.classList.remove('price-update-anim');
        void checkoutTotal.offsetWidth; 
        checkoutTotal.classList.add('price-update-anim');
        
        checkoutTotal.innerText = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR' }).format(orderData.total_amount);
        checkoutItemList.innerHTML = '';

        // GAP 5: Perbarui status tombol saat list pertama kali dirender
        updateCheckoutButtonState(orderData.total_amount);

        orderData.items.forEach((item, index) => {
            const priceStr = new Intl.NumberFormat('id-ID').format(item.price * item.qty);
            const itemId = `checkout-item-${index}`;
            const highlightClass = (isCheckoutMode && index === orderData.items.length - 1) ? 'highlight-new-item' : '';
            
            const itemHtml = `
                <div class="swipe-container" id="${itemId}">
                    <div class="swipe-action" onclick="removeCheckoutItem('${item.item_name}', ${item.price}, ${item.qty}, '${itemId}')">
                        HAPUS
                    </div>
                    <div class="swipe-content ${highlightClass}">
                        <span class="checkout-item-name">${item.item_name}</span>
                        <span class="checkout-item-qty">${item.qty}x</span>
                        <span class="checkout-item-price">${priceStr}</span>
                    </div>
                </div>
            `;
            checkoutItemList.insertAdjacentHTML('beforeend', itemHtml);
            
            // Logika Swipe-to-Delete interaktif
            const swipeContainer = document.getElementById(itemId);
            const swipeContent = swipeContainer.querySelector('.swipe-content');
            let touchStartX = 0;
            
            swipeContent.addEventListener('touchstart', (e) => {
                touchStartX = e.touches[0].clientX;
                swipeContent.style.transition = 'none';
            });
            
            swipeContent.addEventListener('touchmove', (e) => {
                const touchCurrentX = e.touches[0].clientX;
                const diff = touchStartX - touchCurrentX;
                if (diff > 0) {
                    swipeContent.style.transform = `translateX(-${Math.min(diff, 80)}px)`;
                }
            });
            
            swipeContent.addEventListener('touchend', (e) => {
                const touchCurrentX = e.changedTouches[0].clientX;
                const diff = touchStartX - touchCurrentX;
                swipeContent.style.transition = 'transform 0.3s cubic-bezier(0.16, 1, 0.3, 1)';
                
                if (diff > 45) {
                    swipeContent.style.transform = `translateX(-80px)`;
                } else {
                    swipeContent.style.transform = `translateX(0)`;
                }
            });
        });
    }

    window.removeCheckoutItem = function(itemName, price, qty, elementId) {
        const el = document.getElementById(elementId);
        if(el) {
            el.classList.add('swipe-deleted');
            setTimeout(() => el.remove(), 300);
        }
        const deduction = price * qty;
        currentCheckoutData.total_amount -= deduction;
        checkoutTotal.innerText = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR' }).format(currentCheckoutData.total_amount);
        
        // GAP 5: Perbarui status tombol secara instan saat item dihapus
        updateCheckoutButtonState(currentCheckoutData.total_amount);
        
        // Hentikan suara jika kasir buru-buru menghapus barang saat bot masih mengabsen belanjaan
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }
    };

    // --- FUNGSI MENARIK SEMUA PESANAN AKTIF ---
    async function loadActiveOrders() {
        try {
            const activeOrders = await api.request('/orders/active');
            
            orderList.innerHTML = `
                <div class="empty-state" id="empty-kanban" style="display: ${activeOrders.length === 0 ? 'block' : 'none'};">
                    <p>Belum ada pesanan aktif.</p>
                </div>
            `;
            
            activeOrders.forEach(order => {
                const mappedData = { items: order.items, total_amount: order.total_amount, customer_name: order.customer_name };
                renderOrderCard(order.id, mappedData, 'beforeend');
            });
            
            if (!isCheckoutMode) {
                activeTransactionId = null;
                if (!isProcessing && !isRecording && !isRetryMode) {
                    btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
                    statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
                }
            }
            
            updateActiveCountBadge();
        } catch (err) {
            console.error("Gagal menarik pesanan aktif:", err);
        }
    }

    // --- ENGINE LIVE SYNC (ADAPTIVE POLLING) ---
    async function runLiveSync() {
        // Tarik data hanya jika tab sedang dilihat dan ada token
        if (document.visibilityState === 'visible' && api.getToken()) {
            try {
                const res = await api.request(`/sync/check?v=${currentSyncVersion}`);
                if (res) {
                    // Update versi order dan re-fetch order jika ada perubahan (v beda)
                    if (res.latest_version !== undefined && res.latest_version !== currentSyncVersion) {
                        currentSyncVersion = res.latest_version;
                        await loadActiveOrders(); 
                    }
                    
                    // Update Notifikasi Laporan Bantuan (Titik Merah)
                    const badgeNav = document.getElementById('badge-nav-profile');
                    const badgeMenu = document.getElementById('badge-menu-support');
                    if (res.has_unread_ticket) {
                        if(badgeNav) badgeNav.classList.remove('hidden');
                        if(badgeMenu) badgeMenu.classList.remove('hidden');
                    } else {
                        if(badgeNav) badgeNav.classList.add('hidden');
                        if(badgeMenu) badgeMenu.classList.add('hidden');
                    }
                }
            } catch (err) {}
        }

        // --- Logika Shifting Gear (Pindah Gigi Kecepatan Polling) ---
        const idleTime = Date.now() - lastActivityTime;
        let nextInterval = 3000; // Gigi 1: Agresif (3 detik) - Kasir Aktif

        if (idleTime > 5 * 60 * 1000) { 
            // Gigi 3: Hemat Baterai (30 detik) - HP diam > 5 Menit
            nextInterval = 30000; 
        } else if (idleTime > 2 * 60 * 1000) { 
            // Gigi 2: Santai (10 detik) - HP diam > 2 Menit
            nextInterval = 10000; 
        }

        // Rekursi untuk polling selanjutnya
        syncTimeout = setTimeout(runLiveSync, nextInterval);
    }

    function startLiveSync() {
        if (syncTimeout) clearTimeout(syncTimeout);
        lastActivityTime = Date.now();
        runLiveSync(); 
    }
    startLiveSync();

    // --- LOGIKA MODAL KONFIRMASI (BOTTOM SHEET) & KOREKSI AI ---
    function showConfirmationModal(result) {
        pendingOrder = result;
        let hasZeroPrice = false;
        
        const itemsHtml = result.data.items.map(i => {
            if (i.price === 0) hasZeroPrice = true;
            
            const priceStyle = i.price === 0 ? 'color: var(--danger); font-weight: bold;' : '';
            const priceText = i.price === 0 ? 'HARGA KOSONG' : new Intl.NumberFormat('id-ID').format(i.price * i.qty);
            
            return `
                <div class="parsed-item-row">
                    <span class="parsed-item-name">${i.qty}x ${i.item_name}</span>
                    <span class="parsed-item-price" style="${priceStyle}">${priceText}</span>
                </div>
            `;
        }).join('');
        
        modalBody.innerHTML = itemsHtml;
        modalTotalAmount.innerText = new Intl.NumberFormat('id-ID').format(result.data.total_amount);

        const instructionText = document.querySelector('.parsed-result-box p:last-child');
        
        if (hasZeroPrice) {
            btnYes.disabled = true;
            btnYes.style.opacity = '0.5';
            btnYes.innerText = '⚠️ Wajib Edit Harga';
            
            if (instructionText) {
                instructionText.innerHTML = '<span style="color:var(--danger);font-weight:bold;">Terdapat harga kosong (Rp 0). Tekan "Edit" untuk memasukkan harga.</span>';
            }
        } else {
            btnYes.disabled = false;
            btnYes.style.opacity = '1';
            btnYes.innerText = 'Simpan & Lanjutkan';
            
            if (instructionText) {
                instructionText.innerHTML = '✨ Periksa dan edit jika perlu';
            }
        }

        editForm.classList.add('hidden');
        modalActions.classList.remove('hidden');
        modalConfirm.classList.remove('hidden');
    }

    if(btnCloseModal) btnCloseModal.onclick = () => {
        modalConfirm.classList.add('hidden');
        pendingOrder = null;
    };

    if(btnYes) btnYes.onclick = () => {
        modalConfirm.classList.add('hidden');
        renderOrderCard(pendingOrder.transaction_id, pendingOrder.data);
        
        activeTransactionId = null;
        if (!isRecording && !isProcessing && !isRetryMode) {
            btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
            statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
        }
        pendingOrder = null;
    };

    if(btnEdit) btnEdit.onclick = () => {
        modalActions.classList.add('hidden');
        editForm.classList.remove('hidden');
        
        const firstItem = pendingOrder.data.items[0];
        document.getElementById('edit-spoken').value = firstItem.item_name; 
        document.getElementById('edit-canonical').value = ''; 
        document.getElementById('edit-price').value = firstItem.price === 0 ? '' : firstItem.price;
    };

    if(btnSaveCorrection) btnSaveCorrection.onclick = async () => {
        const spoken = document.getElementById('edit-spoken').value;
        const canonical = document.getElementById('edit-canonical').value;
        const price = parseInt(document.getElementById('edit-price').value);

        if(!spoken || !canonical || !price) {
            alert("Mohon lengkapi semua kolom koreksi."); return;
        }

        btnSaveCorrection.innerText = 'Menyimpan...';
        try {
            await api.request('/orders/learn', {
                method: 'POST',
                body: JSON.stringify({ spoken_name: spoken, corrected_name: canonical, price: price })
            });

            pendingOrder.data.items[0].item_name = canonical;
            pendingOrder.data.items[0].price = price;
            pendingOrder.data.total_amount = pendingOrder.data.items.reduce((sum, item) => sum + (item.price * item.qty), 0);

            modalConfirm.classList.add('hidden');
            renderOrderCard(pendingOrder.transaction_id, pendingOrder.data);
            
            activeTransactionId = null;
            if (!isRecording && !isProcessing && !isRetryMode) {
                btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
                statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
            }
            alert("Sistem telah mempelajari nama menu Anda.");
        } catch (err) {
            alert("Gagal menyimpan koreksi: " + err.message);
        } finally {
            btnSaveCorrection.innerText = 'Simpan & Pelajari 🚀';
            pendingOrder = null;
        }
    };

    // --- INISIALISASI MEDIA RECORDER ---
    async function setupMediaRecorder() {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            alert('Browser Anda tidak mendukung perekaman suara.'); return false;
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                
            let options = {};
            if (MediaRecorder.isTypeSupported('audio/webm;codecs=opus')) {
                options = { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 24000 };
            } else if (MediaRecorder.isTypeSupported('audio/webm')) {
                options = { mimeType: 'audio/webm', audioBitsPerSecond: 24000 };
            } else if (MediaRecorder.isTypeSupported('audio/mp4')) {
                options = { mimeType: 'audio/mp4', audioBitsPerSecond: 24000 };
            }
    
            try {
                mediaRecorder = new MediaRecorder(stream, options);
            } catch (optionsError) {
                console.warn("Browser menolak parameter kustom, menggunakan default bawaan.", optionsError);
                mediaRecorder = new MediaRecorder(stream);
            }
    
            mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) audioChunks.push(event.data);
            };
                
            mediaRecorder.onstop = async () => {
                const audioBlob = new Blob(audioChunks, { type: mediaRecorder.mimeType });
                audioChunks = []; 
                await sendVoiceToAPI(audioBlob);
            };
            return true;
        } catch (err) {
            // GAP 10: Edukasi User agar tidak bingung jika mic terblokir
            alert('Akses mikrofon terblokir. Klik ikon gembok 🔒 di pojok atas dekat alamat web, ubah Mikrofon menjadi "Izinkan", lalu muat ulang (refresh) halaman ini.');
            return false;
        }
    }

    // --- MENGIRIM AUDIO KE FASTAPI ---
    async function sendVoiceToAPI(audioBlob) {
        if (!navigator.onLine) {
            throw new Error("Failed to fetch"); 
        }

        const formData = new FormData();
        formData.append('audio', audioBlob, `order_${Date.now()}.webm`);

        try {
            const token = api.getToken();
            
            let targetUrl = '/orders/voice';
            let targetMethod = 'POST';
            
            if (activeTransactionId) {
                targetUrl = `/orders/${activeTransactionId}/voice-update`;
                targetMethod = 'PUT';
            }

            let response = await fetch(`${BASE_URL}${targetUrl}`, {
                method: targetMethod,
                headers: { 
                    'Authorization': `Bearer ${token}`,
                    'X-Client-Request-ID': currentRequestId 
                }, 
                body: formData
            });

            if (response.status === 401) {
                console.warn("Sesi berakhir saat mengirim suara. Mencoba re-login diam-diam...");
                if (typeof window.promptSilentRelogin === 'function') {
                    const newToken = await window.promptSilentRelogin();
                    if (newToken) {
                        response = await fetch(`${BASE_URL}${targetUrl}`, {
                            method: targetMethod,
                            headers: { 
                                'Authorization': `Bearer ${newToken}`,
                                'X-Client-Request-ID': currentRequestId 
                            }, 
                            body: formData
                        });
                    } else {
                        throw new Error("Sesi berakhir. Silakan login kembali.");
                    }
                } else {
                    throw new Error("Sesi berakhir (401).");
                }
            }
            
            if (response.status === 202) {
                console.log("Replay Attack dicegah! Request UUID ini sudah diproses sebelumnya.");
            }
            
            let result;
            try { result = await response.json(); } catch(e) {}
            
            if (!response.ok) {
                if (response.status === 400 && result?.detail && result.detail.includes("Suara kurang jelas")) {
                    throw new Error("VAD_REJECTION:" + result.detail);
                }
                throw new Error(result?.detail || 'Gagal memproses pesanan');
            }

            failedAudioBlob = null;
            isRetryMode = false;
            
            if (result && result.data) {
                const intent = result.data.payment_intent;
                
                if (intent === 'CASH' || intent === 'QRIS') {
                    openCheckout(result.transaction_id, result.data, intent);
                } else if (isCheckoutMode) {
                    currentCheckoutData = result.data;
                    renderCheckoutList(result.data);
                    
                    // Eksekusi ulang Rule of Two khusus update barang tambahan di keranjang
                    if (typeof window.playCartAnnounce === 'function') {
                        window.playCartAnnounce(result.data.items, result.data.total_amount);
                    }
                    
                } else if (result.data.needs_confirmation || result.data.confidence_score < 0.8) {
                    showConfirmationModal(result);
                } else {
                    renderOrderCard(result.transaction_id, result.data);
                    activeTransactionId = null;
                    document.querySelectorAll('.order-card').forEach(c => {
                        c.style.border = '1px solid #F1F5F9';
                        c.style.backgroundColor = 'white';
                    });
                }
            }

            resetMicUI(); 

        } catch (err) {
            if (err.message.includes("Failed to fetch") || !navigator.onLine) {
                failedAudioBlob = audioBlob;
                isRetryMode = true;
                
                const isCheckout = activeTransactionId != null;
                const activeBtn = isCheckout ? btnCheckoutMic : btnRecord;
                const activeStatus = isCheckout ? statusCheckoutMic : statusMic;
                
                activeBtn.innerHTML = `<span class="mic-icon" style="font-size: ${isCheckout ? '35px' : '60px'};">🔄</span>`;
                activeBtn.style.background = 'var(--warning)';
                activeStatus.innerHTML = `Koneksi Terputus!<br><span style="font-size:12px; color:var(--danger);">Tap untuk kirim ulang pesanan</span>`;
                
                isProcessing = false;
                activeBtn.disabled = false;
                
                unlockUIState();
            } else {
                if (err.message.startsWith("VAD_REJECTION:")) {
                    const ramahMsg = err.message.replace("VAD_REJECTION:", "");
                    alert("⚠️ " + ramahMsg);
                } else {
                    alert(err.message);
                }
                resetMicUI();
            }
        }
    }

    function unlockUIState() {
        document.querySelectorAll('.order-card.card-processing').forEach(card => {
            card.classList.remove('card-processing');
            card.querySelectorAll('button').forEach(b => b.disabled = false);
        });
        
        if (isCheckoutMode) {
            if (currentCheckoutData) {
                updateCheckoutButtonState(currentCheckoutData.total_amount);
            }
            
            const cancelBtn = document.getElementById('btn-cancel-checkout');
            const queueBtn = document.getElementById('btn-queue-order');
            if (cancelBtn) cancelBtn.disabled = false;
            if (queueBtn) queueBtn.disabled = false;
        }
    }

    function resetMicUI() {
        isProcessing = false;
        btnRecord.disabled = false;
        if(btnCheckoutMic) btnCheckoutMic.disabled = false;
        currentRequestId = null;
        
        btnRecord.classList.remove('pulse-animation');
        btnRecord.style.background = ''; 
        if(btnCheckoutMic) {
            btnCheckoutMic.classList.remove('pulse-animation');
            btnCheckoutMic.style.background = '';
        }
        
        btnRecord.innerHTML = `<span class="mic-icon">🎙️</span>`;
        statusMic.innerHTML = `Tahan untuk bicara<br><span style="font-size:12px; color:var(--text-muted);">Ucapkan pesanan</span>`;
        
        if(btnCheckoutMic) {
            btnCheckoutMic.innerHTML = `<span class="mic-icon" style="font-size: 35px;">🎙️</span>`;
            statusCheckoutMic.innerHTML = `Tahan untuk tambah barang`;
        }

        unlockUIState();
    }

    // --- LOGIKA EVENT TOMBOL MIKROFON ---
    async function startRecording(e) {
        e.preventDefault();

        // Anti Balapan Suara: Matikan paksa jika bot masih ngoceh pesanan lalu kasir mencet mic lagi
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }

        resetActivityTimer(); // Kasir aktif, reset timer!

        // GAP 9: Cegah eksekusi berulang jika proses inisialisasi masih berlangsung
        if (isMicStarting) return;

        if (isRetryMode && failedAudioBlob) {
            const isCheckout = e.currentTarget.id === 'btn-checkout-mic';
            const activeBtn = isCheckout ? btnCheckoutMic : btnRecord;
            const activeStatus = isCheckout ? statusCheckoutMic : statusMic;
            
            isProcessing = true;
            activeBtn.disabled = true;
            activeBtn.style.background = ''; 
            activeBtn.innerHTML = `<span class="mic-icon" style="font-size: ${isCheckout ? '35px' : '60px'};">⏳</span>`;
            activeStatus.innerHTML = `Mengirim ulang...<br><span style="font-size:12px; color:var(--text-muted);">Tunggu sebentar</span>`;
            
            if (activeTransactionId) {
                const card = document.getElementById(`card-${activeTransactionId}`);
                if (card) {
                    card.classList.add('card-processing');
                    card.querySelectorAll('button').forEach(b => b.disabled = true);
                }
            }

            await sendVoiceToAPI(failedAudioBlob);
            return; 
        }

        if (isRecording || isProcessing) return;
        
        if (!mediaRecorder) {
            isMicStarting = true; // Kunci sementara (GAP 9)
            const ready = await setupMediaRecorder();
            isMicStarting = false; // Buka kuncian setelah setup selesai
            if (!ready) return;
        }

        audioChunks = [];
        mediaRecorder.start();
        isRecording = true;
        
        const isCheckout = e.currentTarget.id === 'btn-checkout-mic';
        const activeBtn = isCheckout ? btnCheckoutMic : btnRecord;
        const activeStatus = isCheckout ? statusCheckoutMic : statusMic;
        
        activeBtn.classList.add('pulse-animation');
        activeStatus.innerHTML = `Merekam...<br><span style="font-size:12px; color:var(--danger);">Lepas untuk mengirim</span>`;

        recordTimeout = setTimeout(() => {
            if (isRecording) stopRecording(e);
        }, 10000);
    }

    function stopRecording(e) {
        e.preventDefault();
        
        resetActivityTimer(); // Kasir aktif, reset timer!
        
        if (!isRecording) return;
        
        clearTimeout(recordTimeout);
        mediaRecorder.stop(); 
        
        isRecording = false;
        isProcessing = true; 

        const isCheckout = e.currentTarget.id === 'btn-checkout-mic';
        const activeBtn = isCheckout ? btnCheckoutMic : btnRecord;
        const activeStatus = isCheckout ? statusCheckoutMic : statusMic;

        const uuidFallback = Date.now().toString() + Math.random().toString().slice(2);
        currentRequestId = "REQ-" + (crypto.randomUUID ? crypto.randomUUID() : uuidFallback);
        
        activeBtn.disabled = true; 
        activeBtn.classList.remove('pulse-animation');
        
        activeBtn.innerHTML = `<span class="mic-icon" style="${isCheckout ? 'font-size:35px;' : ''}">⏳</span>`;
        activeStatus.innerHTML = `Mengirim...<br><span style="font-size:12px; color:var(--text-muted);">Tunggu sebentar</span>`;

        if (activeTransactionId) {
            const card = document.getElementById(`card-${activeTransactionId}`);
            if (card) {
                card.classList.add('card-processing');
                card.querySelectorAll('button').forEach(b => b.disabled = true);
            }
        }
        if (isCheckoutMode) {
            const checkoutBtns = [
                document.getElementById('btn-pay-cash'), 
                document.getElementById('btn-pay-qris'), 
                document.getElementById('btn-cancel-checkout'), 
                document.getElementById('btn-queue-order')
            ];
            checkoutBtns.forEach(b => { if(b) b.disabled = true; });
        }
    }

    [btnRecord, btnCheckoutMic].forEach(btn => {
        if (btn) {
            btn.addEventListener('touchstart', startRecording);
            btn.addEventListener('touchend', stopRecording);
            btn.addEventListener('mousedown', startRecording);
            btn.addEventListener('mouseup', stopRecording);
        }
    });

    // --- TOMBOL AKSI CHECKOUT ---
    if(btnPayCash) btnPayCash.onclick = () => window.completeOrder(activeTransactionId, 'TUNAI');
    if(btnPayQris) btnPayQris.onclick = () => window.completeOrder(activeTransactionId, 'QRIS');
    
    if(btnQueueOrder) btnQueueOrder.onclick = () => {
        // Anti Balapan Suara: Bungkam suara belanjaan yang mungkin masih berjalan jika kasir simpan antrean
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }
        isCheckoutMode = false;
        activeTransactionId = null;
        go('view-home');
    };
    
    if(btnCancelCheckout) btnCancelCheckout.onclick = () => window.promptCancelOrder(activeTransactionId);

});

// ==========================================
// FITUR SUARA KONFIRMASI (SMART ANNOUNCER)
// ==========================================

// Fungsi Utilitas Text-to-Speech Engine
function playVoiceAnnounce(textToSpeak) {
    if (!('speechSynthesis' in window)) return;
    if (window.isMuted) return; // Menghargai preferensi diam
    
    // Hentikan paksa jika bot masih ngomongin pesanan sebelumnya (Anti-Balapan)
    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(textToSpeak);
    utterance.lang = 'id-ID'; 
    utterance.rate = 1.0; 
    utterance.pitch = 1.0;

    window.speechSynthesis.speak(utterance);
}

// 1. FASE PRE-PAYMENT (Rule of Two untuk mengabsen belanjaan)
window.playCartAnnounce = function(items, totalAmount) {
    if (!items || items.length === 0) return;
    
    let announceText = "";
    
    if (items.length <= 2) {
        // Sebut semua (Contoh: "Dua Aqua, satu Surya")
        const details = items.map(item => `${item.qty} ${item.item_name}`).join(', ');
        announceText = `${details}. Total ${totalAmount} rupiah.`;
    } else {
        // Sebut 2 item pertama, sisanya di-summary
        const details = `${items[0].qty} ${items[0].item_name}, ${items[1].qty} ${items[1].item_name}`;
        const remainingCount = items.length - 2;
        announceText = `${details}, dan ${remainingCount} item lainnya. Total ${totalAmount} rupiah.`;
    }
    
    playVoiceAnnounce(announceText);
};

// --- FUNGSI GLOBAL UNTUK PELUNASAN ---
window.completeOrder = async function(transactionId, paymentMethod) {
    const card = document.getElementById(`card-${transactionId}`);
    
    if (card && card.classList.contains('card-processing')) {
        console.warn("Mencegah pelunasan: AI sedang memproses pesanan ini.");
        return;
    }

    const checkoutView = document.getElementById('view-sticky-checkout');
    if (checkoutView && checkoutView.classList.contains('active')) {
        const payCashBtn = document.getElementById('btn-pay-cash');
        if (payCashBtn && payCashBtn.disabled) {
            console.warn("Mencegah pelunasan: AI sedang memproses update checkout atau pesanan kosong.");
            return;
        }
    }

    const btnCheck = card ? card.querySelector('.btn-check') : null;

    if(btnCheck) {
        btnCheck.disabled = true;
        btnCheck.innerHTML = '⏳';
    }

    try {
        await api.request(`/orders/${transactionId}/complete`, {
            method: 'PUT',
            body: JSON.stringify({ payment_method: paymentMethod })
        });

        // ----------------------------------------------------
        // 2. FASE POST-PAYMENT (Mendapatkan nominal untuk dibacakan)
        // ----------------------------------------------------
        let amountToSpeak = 0;
        if (typeof isCheckoutMode !== 'undefined' && isCheckoutMode && typeof currentCheckoutData !== 'undefined') {
            amountToSpeak = currentCheckoutData.total_amount;
        } else if (card) {
            // Ambil dari teks HTML (misal: "Rp 54.000" -> 54000)
            const totalText = card.querySelector('.order-total').innerText;
            amountToSpeak = parseInt(totalText.replace(/\D/g, ''));
        }

        if (amountToSpeak > 0) {
            // Pelafalan 'Kris' di-hardcode di sini agar TTS membaca KRIS, bukan Q-R-I-S
            const methodText = paymentMethod === 'TUNAI' ? 'Tunai' : 'Kris';
            playVoiceAnnounce(`${methodText}, ${amountToSpeak} rupiah.`);
        }
        // ----------------------------------------------------

        if(card) {
            card.style.transform = "scale(0.9) translateY(10px)";
            card.style.opacity = "0";
            
            setTimeout(() => {
                card.remove();
                const count = document.querySelectorAll('.order-card').length;
                const homeActiveCount = document.getElementById('home-active-count');
                if(homeActiveCount) homeActiveCount.innerText = count;
                
                if(count === 0) {
                    const emptyState = document.getElementById('empty-kanban');
                    if(emptyState) emptyState.style.display = 'block';
                }
            }, 300);
        }

        if (checkoutView && checkoutView.classList.contains('active')) {
            alert("✅ Transaksi Lunas!");
            
            // Hentikan suara jika kasir keburu menutup alert dialog dengan sangat cepat
            if ('speechSynthesis' in window) {
                window.speechSynthesis.cancel();
            }
            
            // Reset scope variabel
            if (typeof isCheckoutMode !== 'undefined') isCheckoutMode = false;
            if (typeof activeTransactionId !== 'undefined') activeTransactionId = null;
            
            if(typeof navigateTo === 'function') navigateTo('view-home');
            else window.location.reload();
        }

    } catch (err) {
        alert("Gagal melunasi pesanan: " + err.message);
        if(btnCheck) {
            btnCheck.disabled = false;
            btnCheck.innerHTML = '✓';
        }
    }
};

// --- FUNGSI GLOBAL PEMBATALAN PESANAN (CANCEL) ---
window.promptCancelOrder = async function(transactionId) {
    const card = document.getElementById(`card-${transactionId}`);

    if (card && card.classList.contains('card-processing')) {
        console.warn("Mencegah pembatalan: AI sedang memproses pesanan ini.");
        return;
    }
    const checkoutView = document.getElementById('view-sticky-checkout');
    if (checkoutView && checkoutView.classList.contains('active')) {
        const cancelBtn = document.getElementById('btn-cancel-checkout');
        if (cancelBtn && cancelBtn.disabled) {
            console.warn("Mencegah pembatalan: AI sedang memproses update checkout.");
            return;
        }
    }

    if(!confirm("Yakin ingin membatalkan dan menghapus pesanan ini?")) return;
    
    // Anti Balapan Suara: Bungkam suara jika pesanan dibatalkan
    if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
    }
    
    try {
        await api.request(`/orders/${transactionId}/cancel`, { method: 'DELETE' });
        
        if(card) card.remove();
        
        if (checkoutView && checkoutView.classList.contains('active')) {
            if (typeof isCheckoutMode !== 'undefined') isCheckoutMode = false;
            if (typeof activeTransactionId !== 'undefined') activeTransactionId = null;
            if(typeof navigateTo === 'function') navigateTo('view-home');
        }
        
        const homeActiveCount = document.getElementById('home-active-count');
        if(homeActiveCount) {
            const count = document.querySelectorAll('.order-card').length;
            homeActiveCount.innerText = count;
        }
    } catch(err) {
        alert("Gagal membatalkan pesanan: " + err.message);
    }
};
