document.addEventListener('DOMContentLoaded', () => {
    const btnConnectPrinter = document.getElementById('btn-connect-printer');
    const printerStatus = document.getElementById('printer-status');
    
    // Objek Bluetooth Device & Characteristic
    let printCharacteristic = null;

    if (btnConnectPrinter) {
        btnConnectPrinter.addEventListener('click', async () => {
            if (!navigator.bluetooth) {
                alert('Browser/HP Anda tidak mendukung Web Bluetooth. Gunakan Chrome di Android.');
                return;
            }

            try {
                printerStatus.innerText = "Mencari printer...";
                
                // Meminta izin menghubungkan ke perangkat Bluetooth
                const device = await navigator.bluetooth.requestDevice({
                    filters: [
                        { services: ['000018f0-0000-1000-8000-00805f9b34fb'] }, // UUID standar Printer Thermal
                        { namePrefix: 'MPT' }, // Prefix umum untuk printer murah
                        { namePrefix: 'RPP' }
                    ],
                    optionalServices: ['e7810a71-73ae-499d-8c15-faa9aef0c3f2'] // UUID alternatif
                });

                printerStatus.innerText = `Menghubungkan ke ${device.name}...`;

                const server = await device.gatt.connect();
                
                // Mendapatkan service utama
                const service = await server.getPrimaryService('000018f0-0000-1000-8000-00805f9b34fb');
                
                // Mendapatkan karakteristik untuk mengirim data (write)
                printCharacteristic = await service.getCharacteristic('00002af1-0000-1000-8000-00805f9b34fb');
                
                printerStatus.innerText = `✅ Terhubung ke: ${device.name}`;
                printerStatus.style.color = "var(--primary)";

                // Lakukan tes cetak
                await printReceipt("KASIR SUARA UMKM\nTest Print Berhasil!\n\n------------------------\nTerima Kasih.\n\n\n\n");

            } catch (error) {
                console.error("Printer Error:", error);
                printerStatus.innerText = "Koneksi gagal atau dibatalkan.";
                printerStatus.style.color = "var(--danger)";
            }
        });
    }

    // Fungsi Utama Eksekusi Cetak (ESC/POS Encoder sederhana)
    async function printReceipt(text) {
        if (!printCharacteristic) {
            alert('Printer belum terhubung!');
            return;
        }

        try {
            // Encode teks menjadi ArrayBuffer/Uint8Array
            const encoder = new TextEncoder();
            // Tambahkan perintah ESC/POS untuk inisialisasi & reset printer
            const initPrinter = new Uint8Array([0x1B, 0x40]); 
            const textData = encoder.encode(text);
            
            // Gabungkan perintah dan teks
            const data = new Uint8Array(initPrinter.length + textData.length);
            data.set(initPrinter);
            data.set(textData, initPrinter.length);

            // Web Bluetooth punya batasan pengiriman ~512 bytes per paket. 
            // Untuk struk panjang, kita harus memecahnya (chunking).
            const CHUNK_SIZE = 300;
            for (let i = 0; i < data.length; i += CHUNK_SIZE) {
                const chunk = data.slice(i, i + CHUNK_SIZE);
                await printCharacteristic.writeValue(chunk);
            }
            
        } catch (error) {
            console.error("Gagal mencetak:", error);
            alert("Proses cetak terputus.");
        }
    }
});
