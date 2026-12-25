# Peta Rute Terpendek — Algoritma Dijkstra vs BFS (OpenStreetMap)

Aplikasi web interaktif pencarian rute terpendek berbasis jaringan jalan nyata **OpenStreetMap** yang membandingkan **Algoritma Dijkstra (Min-Heap)** buatan sendiri terhadap **Breadth-First Search (BFS)** sebagai pembanding tanpa bobot.

| Informasi | Detail |
| --- | --- |
| **Nama** | Yusup Aulia Permana |
| **NPM** | 240621005 |
| **Mata Kuliah** | Desain dan Analisis Algoritma (UAS) |
| **Institusi** | Universitas Widyatama |

---

## Deskripsi Aplikasi

Aplikasi ini membangun graf jaringan jalan nyata dari OpenStreetMap (menggunakan `OSMnx` dan `NetworkX`), memetakan koordinat asal dan tujuan pengguna ke simpul persimpangan terdekat, lalu menjalankan implementasi **Dijkstra (`heapq` min-heap)** dan **BFS (`collections.deque`)** dari nol pada modul `algorithms/`. Hasil rute divisualisasikan pada peta interaktif Folium dengan lekukan jalan nyata (`LineString`), metrik perbandingan jarak, estimasi waktu tempuh, jumlah persimpangan (*hops*), jumlah simpul dikunjungi, waktu eksekusi, serta daftar urutan nama jalan.

---

## Fitur Utama

- **Pencarian Alamat Autocomplete (`streamlit-searchbox` + Nominatim):** Pencarian lokasi bebas di seluruh Indonesia yang memprioritaskan saran terdekat dari posisi pengguna.
- **Deteksi Lokasi Terkini (`streamlit-js-eval`):** Mendeteksi koordinat GPS browser secara otomatis, menampilkan titik biru lokasi + lingkaran akurasi, dan menyediakan tombol cepat **Lokasi Saya**.
- **Mode `Klik di Peta` Bebas:** Klik langsung 2 titik di mana saja pada peta (atau kombinasikan **Lokasi Saya** sebagai asal lalu klik tujuan) tanpa perlu memilih wilayah manual terlebih dahulu.
- **4 Pilihan Moda Kendaraan + Estimasi Waktu Tempuh (ETA):**
  - **Mobil:** Jalur kendaraan utama termasuk jalan tol (`motorway`).
  - **Motor:** Rute non-tol (melarang `motorway` & `motorway_link`).
  - **Sepeda:** Jalur sepeda dan jalan non-tol.
  - **Jalan Kaki:** Jalur pejalan kaki dan jalan non-tol.
- **Tata Letak 2 Kolom ala Google Maps:** Panel kontrol & tab analisis (*Ringkasan*, *Langkah Jalan*, *Info Graf*) di sisi kiri yang dapat dilipat (`«` / `» Buka Panel`) untuk tampilan peta penuh 100%.
- **Tampilan Peta & Tema Adaptif:**
  - Switch **`Peta Standar`** (OpenStreetMap) dan **`Satelit`** (Esri World Imagery gratis tanpa API key) yang tersimpan persisten di `st.session_state`.
  - Switch tema **`Terang`** dan **`Gelap`** lengkap dengan mode peta gelap otomatis pada layer tile standar (tanpa memengaruhi warna asli foto satelit maupun warna rute).
- **Hierarki Jaringan Jalan Multi-Skala:** Penyesuaian otomatis cakupan jalan berdasarkan jarak (`Lokal < 5 km`, `Regional 5–35 km`, `Antar Kota 35–150 km`, `Nasional >= 150 km`).
- **Ketahanan Unduh Data (3-Tier Overpass Fallback + OpenStreetMap API v0.6):** Fallback otomatis antar mirror Overpass serta fallback ke `https://api.openstreetmap.org/api/0.6/map` saat seluruh server Overpass sedang sibuk/`502`.
- **Local Patch Merge + Edge Splitting:** Pada skala regional/antar kota, aplikasi mengunduh patch jalan lingkungan/gang beradius 750 m (tersimpan terpisah di cache mikro `data/patch_*.graphml`), menggabungkannya di memori dengan graf utama (`nx.compose`), lalu melakukan *edge splitting* pada ruas jalan utama agar rute keluar mulus dari mulut gang tanpa putar balik (*U-turn*).

---

## Perbandingan Kompleksitas Algoritma

| Aspek | Algoritma Dijkstra (Min-Heap) | Breadth-First Search (BFS) |
| --- | --- | --- |
| **Struktur Data Utama** | Priority Queue / Min-Heap (`heapq`) | Antrean FIFO (`collections.deque`) |
| **Pertimbangan Bobot** | Berbobot panjang jalan nyata (`length` dalam meter) | Tanpa bobot (meminimalkan jumlah *hops*) |
| **Kompleksitas Waktu** | $O((V + E) \log V)$ | $O(V + E)$ |
| **Kompleksitas Ruang** | $O(V)$ | $O(V)$ |
| **Optimalitas Jarak** | Dijamin menghasilkan jarak terpendek (bobot non-negatif) | Tidak menjamin jarak terpendek pada graf berbobot |

*Keterangan: $V$ adalah jumlah simpul (persimpangan jalan) dan $E$ adalah jumlah sisi (ruas jalan).*

---

## Struktur Folder Proyek

```text
dijkstra-rute-terpendek/
├── app.py                     # Antarmuka web Streamlit 2 kolom ala Google Maps
├── requirements.txt           # Daftar dependensi Python
├── README.md                  # Dokumentasi proyek
├── .gitignore                 # Aturan file/folder yang diabaikan Git
├── algorithms/
│   ├── __init__.py
│   ├── dijkstra.py            # Implementasi Algoritma Dijkstra (min-heap) dari nol
│   └── bfs.py                 # Implementasi Algoritma BFS (tanpa bobot) sebagai pembanding
├── utils/
│   ├── __init__.py
│   ├── map_loader.py          # Loader OSMnx multi-skala, Nominatim, fallback API v0.6, patch & edge splitting
│   └── benchmark.py           # Skrip pengujian otomatis 20 skenario & skalabilitas + pembuat grafik PNG/CSV
├── data/                      # Cache lokal graf jalan (.graphml) dan micro-patch
└── outputs/                   # Hasil benchmark CSV & grafik PNG (DPI 150) untuk laporan UAS
    ├── hasil_benchmark.csv
    ├── grafik_perbandingan_jarak.png
    ├── grafik_kompleksitas_waktu.png
    └── grafik_node_dikunjungi.png
```

---

## Panduan Instalasi & Cara Menjalankan

### 1. Clone Repositori & Buat Virtual Environment

```bash
git clone https://github.com/yusup-permana/dijkstra-rute-terpendek.git
cd dijkstra-rute-terpendek
python -m venv .venv
```

### 2. Aktivasi Virtual Environment

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Windows (Command Prompt):**
  ```cmd
  .venv\Scripts\activate.bat
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

### 3. Instalasi Dependensi

```bash
pip install -r requirements.txt
```

### 4. Menjalankan Aplikasi Web (Streamlit)

```bash
streamlit run app.py
```

Aplikasi akan terbuka otomatis di browser pada alamat `http://localhost:8501`.

### 5. Menjalankan Benchmark & Menghasilkan Grafik Laporan

```bash
python utils/benchmark.py
```

Hasil pengujian otomatis (20 skenario acak dengan `seed=42` + uji skalabilitas ukuran graf) akan disimpan ke folder `outputs/`:
- `outputs/hasil_benchmark.csv`
- `outputs/grafik_perbandingan_jarak.png`
- `outputs/grafik_kompleksitas_waktu.png`
- `outputs/grafik_node_dikunjungi.png`

---

© 2026 **Yusup Aulia Permana (240621005)** — UAS Desain dan Analisis Algoritma, Universitas Widyatama.
