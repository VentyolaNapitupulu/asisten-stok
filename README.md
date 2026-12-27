# Asisten Stok Toko

## Tujuan

Proyek ini mengolah transaksi historis menjadi perkiraan kebutuhan stok dan membantu pemilik toko memahami apakah barang perlu dipesan. Stok dan lead time pada contoh adalah asumsi demo, bukan data stok atau pemasok nyata.

Proyek ini dikerjakan dengan bantuan GitHub Copilot.

![Diagram alur data, peran, dan penjelasan](docs/alur-sistem.svg)

## Tampilan aplikasi

### Detail barang dan penjelasan AI

![Detail barang StockCode 22984 dan penjelasan dari AI lokal](docs/1-detail-penjelasan-ai.png)

*Detail StockCode 22984 menampilkan status PESAN dan penjelasan AI lokal.*

### Daftar barang PESAN

![Daftar rekomendasi barang PESAN](docs/2-daftar-barang-pesan.png)

*Daftar PESAN menampilkan barang yang perlu diperiksa untuk pemesanan.*

### Log pemeriksaan hak akses

![Log server yang menunjukkan autentikasi dan pembatasan akses](docs/3-log-hak-akses.png)

*Log menunjukkan autentikasi gagal, penolakan akses, dan permintaan yang berhasil.*

### Daftar Semua barang untuk Admin

![Tab Semua barang dengan status PESAN dan AMAN](docs/4-semua-barang-admin.png)

*Admin dapat melihat daftar gabungan PESAN dan AMAN beserta statusnya.*

## Sumber data

Dataset berasal dari [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), dengan lisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). File Excel tidak disertakan dalam proyek; letakkan `online_retail_II.xlsx` di folder `data`. Pengolahan membaca lembar pertama.

## Alur data

1. [`data/bersihkan.py`](data/bersihkan.py) menghasilkan `data/bersih.csv`. Baris invoice pembatalan (Invoice berawalan `C`), Quantity nol atau negatif, Description kosong, dan kode non-barang/kode uji yang disetujui dihapus. Customer ID kosong tetap dipertahankan.
2. [`data/penjualan_harian.py`](data/penjualan_harian.py) menjumlahkan Quantity menurut StockCode dan tanggal, lalu mengisi tanggal tanpa penjualan dengan 0.
3. [`data/rekomendasi_stok.py`](data/rekomendasi_stok.py) menghitung statistik dari jendela 90 hari kalender terakhir pada data. Produk yang pertama kali terjual dalam jendela itu hanya dihitung mulai tanggal penjualan pertamanya; produk yang sudah ada sebelumnya dihitung untuk seluruh jendela.
4. [`api.py`](api.py) menyediakan daftar PESAN, daftar lengkap untuk Admin, detail barang, dan penjelasan rekomendasi.

File keluaran CSV dan Excel di folder `data` tidak disertakan sebagai sumber proyek. Saat pertama dijalankan, skrip rekomendasi membuat `data/asumsi_stok.csv` bila file tersebut belum ada. Skrip tidak menimpa file asumsi yang sudah ada.

## Asumsi demo dan rumus

Nilai awal pada setiap StockCode adalah:

| Kolom | Asumsi awal |
| --- | ---: |
| `Stok_saat_ini_asumsi_unit` | 20 unit |
| `Lead_time_asumsi_hari` | 7 hari |

Nilai ini bisa diubah per barang di `data/asumsi_stok.csv`. Perhitungannya:

- Rata-rata penjualan harian dihitung dari hari-hari dalam periode barang tersebut.
- Simpangan baku adalah simpangan baku sampel penjualan harian. Jika hanya satu hari yang dihitung, simpangan baku diisi 0.
- `safety_stock = 1.65 × simpangan_baku × √lead_time`
- `reorder_point = rata_rata_harian × lead_time + safety_stock`
- Status `PESAN` jika stok asumsi kurang dari atau sama dengan reorder point; selebihnya `AMAN`.

Untuk barang yang sudah pernah terjual tetapi tidak memiliki penjualan selama jendela 90 hari, rata-rata dan simpangan baku pada periode itu 0, sehingga safety stock dan reorder point juga 0. Dengan stok asumsi awal 20 unit, statusnya menjadi `AMAN`. StockCode yang tidak pernah memiliki penjualan positif tidak menghasilkan statistik rekomendasi.

## Peran dan API

Kirim API key pada header `X-API-Key`. Server memeriksa nilainya terhadap environment variable `KUNCI_ADMIN` dan `KUNCI_STAF`; keduanya harus tersedia dan berbeda. Endpoint `GET /auth/me` mengembalikan peran yang telah ditentukan server (`admin` atau `staf`). Halaman menampilkan label **Admin** atau **Staf** dari respons tersebut, bukan dari isi kunci di browser.

| Fitur | Staf | Admin |
| --- | :---: | :---: |
| Daftar barang berstatus `PESAN` | Ya | Ya |
| Detail barang `PESAN` | Ya | Ya |
| Detail barang `AMAN` | Tidak | Ya |
| Tab **Semua barang** (`PESAN` dan `AMAN`) | Tidak | Ya |
| Penjelasan untuk detail yang boleh diakses | Ya | Ya |

Daftar memiliki 20 barang per halaman. Daftar PESAN diurutkan menurut selisih reorder point dan stok terbesar; daftar Semua barang Admin diurutkan menurut StockCode.

| Endpoint | Fungsi dan akses |
| --- | --- |
| `GET /auth/me` | Memastikan API key dan mendapatkan peran dari server. |
| `GET /rekomendasi/pesan?halaman=1` | Daftar PESAN; tersedia untuk Staf dan Admin. |
| `GET /admin/rekomendasi?halaman=1` | Semua barang; hanya Admin. Akses langsung Staf ditolak API. |
| `GET /rekomendasi/{stock_code}` | Detail barang; Staf hanya dapat melihat PESAN. |
| `POST /rekomendasi/{stock_code}/penjelasan` | Penjelasan rekomendasi; hak aksesnya sama dengan detail barang. |

## Penjelasan rekomendasi dengan Ollama

API menggunakan Ollama lokal (`llama3.2`, alamat lokal `http://127.0.0.1:11434`) untuk merapikan kalimat. Kode, bukan model, menentukan angka, status, dan alasan:

1. Stok kurang dari kebutuhan selama lead time.
2. Stok cukup untuk lead time tetapi masih pada atau di bawah reorder point karena safety stock.
3. Status `AMAN` karena stok di atas reorder point.

Kode membulatkan rata-rata penjualan per hari, kebutuhan selama menunggu, dan stok sebelum mengirim fakta ke model. Ollama hanya merapikan kalimat berdasarkan fakta dan alasan itu. Jika jawaban dimulai dengan satu baris yang diawali `Berikut` dan diakhiri `:`, baris pembuka tersebut dibuang. Sisa jawaban tetap diperiksa: harus dua kalimat, urutan semua angkanya harus sama persis dengan sumber, klausa alasan wajib harus muncul utuh, status/alasan harus tetap sesuai, tidak boleh ada saran tambahan, dan format harus valid. Jika Ollama tidak tersedia atau jawaban gagal diperiksa, API menggunakan kalimat template yang dibuat kode.

## Menyiapkan dan menjalankan

Gunakan PowerShell dari folder proyek. Letakkan dataset Excel di `data`, lalu siapkan lingkungan dan dependensi:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Jalankan pengolahan data secara berurutan:

```powershell
python .\data\bersihkan.py
python .\data\penjualan_harian.py
python .\data\rekomendasi_stok.py
```

Sebelum memulai API, atur `KUNCI_ADMIN` dan `KUNCI_STAF` melalui pengelolaan environment variable yang aman. Jangan masukkan nilai kunci ke README, kode, atau repositori. Lalu jalankan:

```powershell
python -m uvicorn api:app --reload
```

Buka `http://127.0.0.1:8000/`, masukkan API key pada halaman, lalu muat daftar. Setelah server mengenali peran, halaman menunjukkan labelnya; tab **Semua barang** hanya muncul untuk Admin. Detail barang dapat dicari berdasarkan StockCode dan dijelaskan dengan tombol **Jelaskan**.

Untuk menghentikan server, tekan `Ctrl+C` pada jendela PowerShell tempat server berjalan.

## Menjalankan dengan Docker Compose

Docker image hanya berisi API dan berkas `static/`. Folder `data/` tidak disalin ke image; Compose memasang folder lokal `data/` ke `/app/data` di container agar CSV dan asumsi tetap tersimpan di host. Siapkan data rekomendasi di folder tersebut sebelum menggunakan API.

Atur `KUNCI_ADMIN` dan `KUNCI_STAF` di environment host atau melalui secret manager sebelum menjalankan Compose. Compose berhenti dengan pesan kesalahan bila salah satu variabel tidak tersedia. Kunci tidak disimpan di Dockerfile atau `docker-compose.yml`.

Jalankan dari folder proyek:

```powershell
docker compose up --build -d
docker compose ps
```

API tersedia di `http://127.0.0.1:8000/`. Jika port 8000 sudah dipakai, atur `API_PORT` pada environment host ke port lain sebelum menjalankan Compose. Ollama tetap berjalan di laptop; di dalam container API mengaksesnya melalui `host.docker.internal:11434`. Pastikan Ollama menerima koneksi dari container pada port tersebut dan batasi akses jaringan dengan firewall. Periksa log dengan `docker compose logs -f api`, lalu hentikan layanan dengan `docker compose down`. Folder `data/` tetap berada di host.

Untuk tes otomatis, gunakan lingkungan Python proyek di host:

```powershell
python -m pytest -q
```

## Hasil pengujian

- Tes otomatis: **27 tes lulus** dengan `python -m pytest -q`. Tes API tidak memerlukan Ollama aktif.
- Uji Ollama lokal pada **6 sampel** StockCode `22984`, `16010`, `84347`, `17003`, `84077`, dan `21206`: **6 dari 6** lolos pemeriksaan pada uji terakhir. Panggilan pertama untuk `22984` tidak menghasilkan respons; percobaan ulang berhasil. Sampel ini bukan seluruh barang dan hasilnya bukan jaminan semua jawaban model akan lolos.

## Keterbatasan

- Transaksi dataset berasal dari 2009–2010 dan tidak menggambarkan penjualan toko saat ini.
- Data sumber tidak berisi stok nyata atau lead time pemasok. Nilai 20 unit dan 7 hari hanyalah asumsi demo; sesuaikan sebelum memakai rekomendasi untuk keputusan pembelian.
- Model menggunakan jendela 90 hari dan faktor safety stock tetap 1.65. Musim, perubahan permintaan, pemasok, dan kondisi operasional lain tidak dimodelkan.
- Barang lama tanpa penjualan dalam 90 hari memiliki reorder point 0; statusnya bergantung pada stok asumsi.
- Transaksi pembatalan, Quantity nonpositif, deskripsi kosong, serta kode non-barang/kode uji yang disetujui tidak masuk perhitungan.
- API memakai API key bersama per peran, bukan akun pengguna individual. Ollama harus tersedia secara lokal agar penjelasan AI dapat dibuat; template menjadi cadangan saat model tidak tersedia atau jawabannya tidak lolos pemeriksaan.
