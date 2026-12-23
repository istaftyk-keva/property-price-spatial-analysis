# Property Price Spatial Analysis

Dashboard analisis harga properti dengan Flask, MySQL, Pandas, GeoPandas, Shapely, PyProj, dan Plotly. Aplikasi membuat 2.000 baris data dummy saat tombol inisialisasi dijalankan.

## 1. Kebutuhan
- Python 3.10 atau lebih baru
- MySQL Server (Laragon/XAMPP juga bisa)
- Browser modern

## 2. Buat database MySQL
Jalankan melalui phpMyAdmin atau MySQL client:

```sql
CREATE DATABASE property_spatial_db
CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

## 3. Instalasi di Windows
Buka terminal pada folder proyek:

```powershell
py -m venv venv
.\venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Jika perintah `py` tidak tersedia, gunakan `python`.

## 4. Atur koneksi database
Secara default aplikasi memakai:
`mysql+pymysql://root:@127.0.0.1:3306/property_spatial_db?charset=utf8mb4`

Jika MySQL memiliki password, atur environment variable sebelum menjalankan:

```powershell
$env:DATABASE_URL="mysql+pymysql://root:PASSWORD@127.0.0.1:3306/property_spatial_db?charset=utf8mb4"
```

Ganti `PASSWORD` dengan password MySQL milik sendiri. Jangan unggah kredensial database ke GitHub.

## 5. Jalankan aplikasi
Pastikan MySQL aktif, lalu:

```powershell
python app.py
```

Buka `http://127.0.0.1:5000`, kemudian klik **Inisialisasi Database + 2.000 Data Dummy**. Jika tabel sudah berisi data, aplikasi tidak akan menggandakan seed data.

## 6. Analisis yang diterapkan
- Pembersihan: menghapus nilai kosong, harga/luas tidak valid, dan koordinat di luar rentang geografis.
- CRS: koordinat titik dan poligon zona memakai EPSG:4326. CRS ini sesuai untuk penyimpanan koordinat lintang/bujur; jika menghitung jarak/luas geometri, reproyeksikan dahulu ke CRS proyeksi yang sesuai.
- Spatial join: `geopandas.sjoin(..., predicate="within")` menghubungkan titik properti ke poligon zona.
- Harga per m²: `harga / luas_tanah` untuk seluruh kategori. Untuk apartemen, kolom `luas_tanah` pada data dummy diartikan sebagai luas unit agar denominator konsisten.
- KPI: median harga, median harga/m², dan jumlah properti.
- Visualisasi: scatter map, choropleth map, scatter, box plot, histogram.
- Ekspor: CSV dan GeoJSON dari data yang sedang difilter.

## 7. Catatan interpretasi dan keterbatasan
Data dummy dibuat secara sintetis sehingga pola harga tidak mewakili pasar nyata. Koordinat dan enam zona berbentuk grid hanya untuk latihan spatial join, bukan batas administrasi resmi. Harga dipengaruhi faktor yang belum dimodelkan, misalnya akses transportasi, kondisi bangunan, usia properti, legalitas, fasilitas, dan kondisi pasar. Outlier dapat memengaruhi rata-rata; karena itu median digunakan sebagai KPI utama.

Untuk laporan, bandingkan median harga total dengan median harga/m² per kategori dan zona. Harga total yang tinggi belum tentu berarti lebih mahal setelah memperhitungkan luas. Gunakan scatter plot untuk melihat hubungan luas-harga dan box plot untuk membandingkan sebaran antar kategori. Rekomendasi untuk data nyata: gunakan data transaksi/penawaran terverifikasi, koordinat dan batas administrasi resmi, serta definisi luas yang sesuai dengan tiap jenis properti.

## Struktur
```
property_price_spatial_analysis/
├── app.py
├── requirements.txt
├── .env.example
├── README.md
├── templates/
│   └── index.html
└── static/
    └── style.css
```
