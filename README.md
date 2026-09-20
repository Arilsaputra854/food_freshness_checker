# Food Freshness Checker

Sistem monitoring kualitas makanan industri berbasis AI dan IoT. Aplikasi ini menggunakan **tombol Capture manual** untuk mengambil snapshot kamera dan **Gemini Vision** untuk analisis kesegaran serta deteksi benda asing secara mendalam.

## 🚀 Fitur Utama

- **Capture Manual**: Tekan tombol Capture & Analisis untuk snapshot dan analisis AI (ringan, tanpa model lokal).
- **Analisis AI (Gemini Vision)**: Mendeteksi benda asing, perubahan warna, dan tingkat kesegaran makanan melalui cloud (model bisa dipilih via Settings).
- **Integrasi Sensor Arduino**: Monitoring suhu dan kadar gas (amonia/gas busuk) secara langsung.
- **Sistem Skor Keputusan**: Memberikan status akhir (Aman, Risiko, Bahaya) berdasarkan gabungan data sensor dan visual.
- **Pengumuman Suara (TTS)**: Memberikan peringatan suara dalam Bahasa Indonesia.
- **Native Desktop App**: Berjalan sebagai aplikasi Windows mandiri (EXE) tanpa perlu browser.

## 🛠️ Persyaratan Sistem

- Windows 10/11
- Arduino (dengan sensor DS18B20 & MQ series)
- Webcam / Kamera USB
- Koneksi Internet (untuk Gemini API)

## 📦 Cara Instalasi (Pengembangan)

1. Clone repositori:
   ```bash
   git clone https://github.com/Arilsaputra854/food_freshness_checker.git
   ```
2. Install dependensi:
   ```bash
   pip install -r requirements.txt
   ```
3. Masukkan Gemini API Key Anda melalui menu **Settings** di dalam aplikasi.
4. Jalankan aplikasi:
   ```bash
   python main.py
   ```

## 🏗️ Build ke EXE

Projek ini menggunakan PyInstaller untuk bundling:
```bash
python -m PyInstaller main.spec
```

## 📝 Catatan Penggunaan

- Pastikan Arduino terhubung pada port yang benar (bisa diatur via menu Settings).
- Jika menggunakan file EXE, pastikan folder `_internal` berada di samping file executable.

---
**Developed with ❤️ by Antigravity AI**
