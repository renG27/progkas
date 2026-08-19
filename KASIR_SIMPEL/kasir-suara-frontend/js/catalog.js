document.addEventListener('DOMContentLoaded', () => {
    const btnSubmitBulk = document.getElementById('btn-submit-bulk');
    const bulkInput = document.getElementById('bulk-catalog-input');
    const catalogList = document.getElementById('catalog-list');
    const searchInput = document.getElementById('search-catalog');
    const catalogCount = document.getElementById('catalog-count');

    let currentPage = 0;
    let isLoading = false;
    let hasMore = true;
    let currentQuery = '';
    const limit = 20;

    let observer = null;

    // Mendengarkan perubahan layar untuk me-load data saat menu Katalog dibuka
    const observerView = new MutationObserver((mutations) => {
        mutations.forEach((mutation) => {
            if (mutation.target.id === 'view-catalog' && mutation.target.classList.contains('active')) {
                loadCatalog(true);
            }
        });
    });
    
    const viewCatalog = document.getElementById('view-catalog');
    if (viewCatalog) {
        observerView.observe(viewCatalog, { attributes: true, attributeFilter: ['class'] });
    }

    // --- 1. EKSEKUSI INPUT BORONGAN ---
    if (btnSubmitBulk) {
        btnSubmitBulk.addEventListener('click', async () => {
            const rawText = bulkInput.value.trim();
            if (!rawText) return alert('Input borongan tidak boleh kosong!');

            btnSubmitBulk.innerText = 'Menyimpan...';
            btnSubmitBulk.disabled = true;

            try {
                const res = await api.request('/catalog/bulk-add', {
                    method: 'POST',
                    body: JSON.stringify({ text: rawText })
                });
                
                alert("Sukses! " + res.added + " produk berhasil ditanamkan ke dalam Kamus AI.");
                bulkInput.value = '';
                
                // Segarkan daftar list secara otomatis
                await loadCatalog(true);
            } catch (err) {
                alert('Gagal menyimpan: ' + err.message);
            } finally {
                btnSubmitBulk.innerText = 'Simpan Katalog';
                btnSubmitBulk.disabled = false;
            }
        });
    }

    // --- 2. TARIK DATA KATALOG DENGAN PAGINASI ---
    async function loadCatalog(reset = false) {
        if (isLoading) return;
        if (reset) {
            currentPage = 0;
            hasMore = true;
            catalogList.innerHTML = '';
        }
        if (!hasMore) return;

        isLoading = true;
        const loadingId = 'loading-catalog';
        
        if (reset) {
            catalogList.innerHTML = '<div id="' + loadingId + '" style="padding:20px; text-align:center; color:var(--text-muted); font-size:14px;">Memuat...</div>';
        } else {
            catalogList.insertAdjacentHTML('beforeend', '<div id="' + loadingId + '" style="padding:15px; text-align:center; color:var(--text-muted); font-size:12px;">Memuat data berikutnya...</div>');
        }

        try {
            const queryParams = "?limit=" + limit + "&offset=" + (currentPage * limit) + "&search=" + encodeURIComponent(currentQuery);
            const res = await api.request('/catalog/' + queryParams);
            
            const loadingEl = document.getElementById(loadingId);
            if (loadingEl) loadingEl.remove();

            if (res.data.length < limit) {
                hasMore = false;
            }

            if (reset && res.data.length === 0) {
                catalogList.innerHTML = '<div style="padding:30px; text-align:center; color:var(--text-muted); font-size:14px;">Katalog kosong. Silakan input borongan di atas.</div>';
            }

            res.data.forEach(item => {
                const priceStr = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR' }).format(item.price);
                const html = `
                    <div class="catalog-item-row" id="catalog-item-${item.id}">
                        <div class="catalog-item-info">
                            <div class="catalog-item-name">${item.name}</div>
                            <div class="catalog-item-price">${priceStr}</div>
                        </div>
                        <div class="catalog-item-actions">
                            <button class="btn-merge" onclick="window.promptMerge('${item.id}', '${item.name}')">Merge</button>
                            <button class="btn-edit-catalog" onclick="window.promptEdit('${item.id}', '${item.name}', ${item.price})">Edit</button>
                        </div>
                    </div>
                `;
                catalogList.insertAdjacentHTML('beforeend', html);
            });

            if (catalogCount) catalogCount.innerText = res.total + " item";

            currentPage++;
            setupInfiniteScroll();

        } catch (err) {
            const loadingEl = document.getElementById(loadingId);
            if (loadingEl) loadingEl.innerText = 'Gagal memuat data katalog.';
        } finally {
            isLoading = false;
        }
    }

    // --- 3. INFINITE SCROLL OBSERVER (ANTI DOM OVERLOAD) ---
    function setupInfiniteScroll() {
        if (observer) observer.disconnect();
        
        const items = catalogList.querySelectorAll('.catalog-item-row');
        if (items.length === 0) return;
        
        const lastItem = items[items.length - 1];
        
        observer = new IntersectionObserver((entries) => {
            if (entries[0].isIntersecting && hasMore && !isLoading) {
                loadCatalog();
            }
        }, { root: catalogList, threshold: 0.5 });
        
        observer.observe(lastItem);
    }

    // --- 4. LIVE SEARCH (DEBOUNCED) ---
    let searchTimeout;
    if (searchInput) {
        searchInput.addEventListener('input', (e) => {
            clearTimeout(searchTimeout);
            currentQuery = e.target.value;
            searchTimeout = setTimeout(() => {
                loadCatalog(true);
            }, 400); 
        });
    }

    // --- 5. FITUR EDIT & MERGE KATALOG ---
    window.promptEdit = async function(id, currentName, currentPrice) {
        const newName = prompt("Ubah Nama Barang:", currentName);
        if (newName === null) return;
        const newPriceStr = prompt("Ubah Harga Satuan (Rp):", currentPrice);
        if (newPriceStr === null) return;
        
        const newPrice = parseInt(newPriceStr, 10);
        if (isNaN(newPrice)) return alert("Harga harus berupa angka!");

        try {
            await api.request('/catalog/' + id, {
                method: 'PUT',
                body: JSON.stringify({ name: newName.trim(), price: newPrice })
            });
            alert("Katalog berhasil diperbarui.");
            loadCatalog(true);
        } catch (err) {
            alert("Gagal mengedit katalog: " + err.message);
        }
    };

    window.promptMerge = async function(id, name) {
        const targetName = prompt(`Masukkan nama produk utama (Induk) yang ingin digabungkan dengan "${name}":`);
        if (!targetName) return;

        try {
            const res = await api.request('/catalog/merge', {
                method: 'POST',
                body: JSON.stringify({ source_name: name, target_name: targetName.trim() })
            });
            alert(res.message || "Berhasil menggabungkan item.");
            loadCatalog(true);
        } catch (err) {
            alert("Gagal melakukan merge: " + err.message);
        }
    };

    // --- 6. BANK MENU (MASTER KAMUS AI) ---
    const btnOpenBankMenu = document.getElementById('btn-open-bank-menu');
    const bankMenuModal = document.getElementById('bank-menu-modal');
    const btnCloseBankMenu = document.getElementById('btn-close-bank-menu');
    const step1 = document.getElementById('bank-menu-step-1');
    const step2 = document.getElementById('bank-menu-step-2');
    const categoryList = document.getElementById('bank-category-list');
    const itemsList = document.getElementById('bank-items-list');
    const btnBackCategory = document.getElementById('btn-back-bank-category');
    const btnImportBank = document.getElementById('btn-import-bank-menu');
    const categoryTitle = document.getElementById('bank-selected-category-title');

    let selectedBankItems = [];

    if (btnOpenBankMenu) {
        btnOpenBankMenu.addEventListener('click', async () => {
            bankMenuModal.classList.remove('hidden');
            step1.classList.remove('hidden');
            step2.classList.add('hidden');
            categoryList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--text-muted);">Memuat kategori...</div>';
            
            try {
                const res = await api.request('/catalog/seeds/categories');
                categoryList.innerHTML = '';
                
                if (res.length === 0) {
                    categoryList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--text-muted);">Belum ada Bank Menu dari Soravenza.</div>';
                    return;
                }

                res.forEach(cat => {
                    const btn = document.createElement('button');
                    btn.className = 'btn-outline w-100';
                    btn.style.textAlign = 'left';
                    btn.style.padding = '15px';
                    btn.style.borderColor = '#E2E8F0';
                    btn.innerText = '📦 ' + cat.name;
                    btn.onclick = () => openBankCategory(cat.id, cat.name);
                    categoryList.appendChild(btn);
                });
            } catch (err) {
                categoryList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--danger);">Gagal memuat kategori.</div>';
            }
        });
    }

    if (btnCloseBankMenu) {
        btnCloseBankMenu.addEventListener('click', () => {
            bankMenuModal.classList.add('hidden');
        });
    }

    if (btnBackCategory) {
        btnBackCategory.addEventListener('click', () => {
            step2.classList.add('hidden');
            step1.classList.remove('hidden');
        });
    }

    async function openBankCategory(categoryId, categoryName) {
        step1.classList.add('hidden');
        step2.classList.remove('hidden');
        categoryTitle.innerText = categoryName;
        itemsList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--text-muted);">Memuat item...</div>';
        selectedBankItems = []; 
        updateImportButton();

        try {
            const res = await api.request('/catalog/seeds/categories/' + categoryId + '/items');
            itemsList.innerHTML = '';

            if (res.length === 0) {
                itemsList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--text-muted);">Kategori kosong.</div>';
                return;
            }

            res.forEach(item => {
                const label = document.createElement('label');
                label.style.display = 'flex';
                label.style.alignItems = 'center';
                label.style.padding = '12px 10px';
                label.style.borderBottom = '1px solid #E2E8F0';
                label.style.cursor = 'pointer';

                const checkbox = document.createElement('input');
                checkbox.type = 'checkbox';
                checkbox.value = item.canonical_name;
                checkbox.style.marginRight = '12px';
                checkbox.style.width = '18px';
                checkbox.style.height = '18px';
                
                checkbox.addEventListener('change', (e) => {
                    if (e.target.checked) {
                        selectedBankItems.push(e.target.value);
                    } else {
                        selectedBankItems = selectedBankItems.filter(i => i !== e.target.value);
                    }
                    updateImportButton();
                });

                const span = document.createElement('span');
                span.innerText = item.canonical_name;
                span.style.fontSize = '14px';
                span.style.fontWeight = '500';

                label.appendChild(checkbox);
                label.appendChild(span);
                itemsList.appendChild(label);
            });
        } catch (err) {
            itemsList.innerHTML = '<div style="text-align:center; padding:20px; color:var(--danger);">Gagal memuat item.</div>';
        }
    }

    function updateImportButton() {
        if (selectedBankItems.length > 0) {
            btnImportBank.innerText = 'Import ' + selectedBankItems.length + ' Item (Rp 0)';
            btnImportBank.disabled = false;
        } else {
            btnImportBank.innerText = 'Pilih minimal 1 item';
            btnImportBank.disabled = true;
        }
    }

    if (btnImportBank) {
        btnImportBank.addEventListener('click', async () => {
            if (selectedBankItems.length === 0) return;
            
            btnImportBank.innerText = 'Mengimpor...';
            btnImportBank.disabled = true;

            try {
                const res = await api.request('/catalog/seeds/import', {
                    method: 'POST',
                    body: JSON.stringify({ selected_items: selectedBankItems })
                });
                
                alert('Sukses! ' + res.added + ' barang berhasil di-import ke Katalog Anda.');
                bankMenuModal.classList.add('hidden');
                
                loadCatalog(true);
            } catch (err) {
                alert('Gagal impor: ' + err.message);
                btnImportBank.disabled = false;
                updateImportButton();
            }
        });
    }
});
