const CACHE_NAME = 'kasir-suara-v1';
const ASSETS_TO_CACHE = [
  '/',
  '/index.html',
  '/css/style.css',
  '/js/app.js',
  '/js/api.js',
  '/js/audio.js'
];

// 1. Saat PWA diinstal: Simpan semua file statis ke memori HP
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('Menyimpan aset PWA ke cache lokal...');
      return cache.addAll(ASSETS_TO_CACHE);
    })
  );
});

// 2. Saat PWA diperbarui: Hapus cache versi lama agar tidak nyangkut
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cache) => {
          if (cache !== CACHE_NAME) {
            console.log('Menghapus cache versi lama:', cache);
            return caches.delete(cache);
          }
        })
      );
    })
  );
});

// 3. Saat PWA meminta file: Coba dari internet dulu, kalau gagal (sinyal hilang) ambil dari Cache
self.addEventListener('fetch', (event) => {
  // Hanya proses request GET
  if (event.request.method !== 'GET') return;

  event.respondWith(
    fetch(event.request).catch(() => {
      return caches.match(event.request);
    })
  );
});
