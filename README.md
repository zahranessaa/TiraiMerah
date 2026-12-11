# Loket Musikal

Aplikasi web pemesanan tiket pertunjukan musikal (Flask + MongoDB). Proyek Basis Data, Universitas Negeri Surabaya.

Fitur: daftar pertunjukan dan filter genre, detail musikal dengan pemain dan ulasan, denah kursi interaktif,
pemesanan tiket dan makanan dengan diskon member, pembayaran (simulasi), tiket saya dengan pembatalan, login dan pendaftaran.

## Cara cepat (Windows, macOS, Linux)

Yang dibutuhkan: Python 3 dan MongoDB (lokal atau MongoDB Atlas). MySQL **tidak** dibutuhkan untuk menjalankan aplikasi.

1. Pasang paket Python:
   ```
   pip install -r requirements.txt
   ```
2. Pastikan MongoDB berjalan. Pilih salah satu:
   - **MongoDB lokal (Community Server)**: setelah dipasang, layanannya biasanya otomatis berjalan di `127.0.0.1:27017`.
     Tidak perlu pengaturan tambahan; aplikasi memakai mode biasa tanpa transaksi database.
   - **MongoDB Atlas** (gratis, tanpa instalasi): buat cluster gratis, salin connection string, lalu atur sebelum menjalankan
     (Command Prompt Windows): `set MONGO_URI=mongodb+srv://pengguna:sandi@cluster.xxxx.mongodb.net/`
     (PowerShell: `$env:MONGO_URI="..."`, macOS/Linux: `export MONGO_URI="..."`).
     Cara yang lebih mudah: salin `.env.example` menjadi `.env`, isi `MONGO_URI` di sana. `app.py`, `muat_data.py`, dan
     `test_mongo.py` semuanya membaca berkas `.env` otomatis.
3. Muat data contoh ke MongoDB dari folder `data` (cukup sekali, bisa diulang untuk mengembalikan data awal):
   ```
   python muat_data.py
   ```
4. Jalankan aplikasi:
   ```
   python app.py
   ```
   lalu buka http://127.0.0.1:5000

## Melihat data di MongoDB Compass

1. Buka Compass, klik **Add new connection**, lalu tempel nilai `MONGO_URI` yang sama dengan di `.env`
   (lokal: `mongodb://127.0.0.1:27017`), klik **Connect**.
2. Di panel kiri pilih database `loket_musikal`. Koleksinya (musikal, pertunjukan, venue, tiket, transaksi, dst.) akan muncul
   setelah `python muat_data.py` dijalankan.
3. Cek cepat dari terminal: `python test_mongo.py` (mencetak daftar koleksi dan jumlah dokumen; harus sama dengan Compass).
4. Untuk Atlas: di dashboard Atlas buka **Network Access** dan tambahkan IP-mu (atau `0.0.0.0/0` untuk latihan), serta pastikan
   user di **Database Access** punya hak baca/tulis. Karakter khusus pada sandi (`@`, `:`, `/`) harus di-URL-encode.

## Akun demo (kata sandi `musikal123`)

| Peran | Email |
|---|---|
| Pelanggan Gold (diskon 10%) | andi@mail.com |
| Pelanggan Basic | dewi@mail.com |
| Pelanggan Platinum (diskon 15%) | citra@mail.com |
| Admin | rina@loketmusikal.id |

## Jika muncul error OutOfDiskSpace (kode 14031)

MongoDB menolak membuat index bila drive tempat datanya disimpan punya ruang kosong kurang dari 500 MB. Drive itu belum tentu
drive tempat proyek ini berada (biasanya C:). Periksa lokasinya di mongosh:

```
db.adminCommand({ getCmdLineOpts: 1 }).parsed.storage.dbPath
```

Pilih salah satu penyelesaian:
1. Kosongkan ruang pada drive tersebut hingga lebih dari 500 MB (hapus berkas sementara, kosongkan Recycle Bin).
2. Jalankan MongoDB dengan data di drive yang lega. Hentikan layanan MongoDB (services.msc, MongoDB Server, Stop), buat folder
   `D:\mongodata`, lalu jalankan di Command Prompt: `mongod --dbpath "D:\mongodata"` (biarkan jendelanya terbuka).
3. Pakai MongoDB Atlas (gratis) dan atur `MONGO_URI`.

Setelah itu jalankan `python muat_data.py` lagi. Aplikasi juga mencoba membuat index dan counter yang kurang saat dijalankan, dan
mencetak PERINGATAN di terminal bila belum berhasil. Tanpa index unik, kursi yang sama dapat terjual dua kali.

## Opsional: migrasi dari MySQL

Data pada folder `data` adalah hasil migrasi dari database MySQL `loket_musikal`. Jika ingin mengulang migrasinya sendiri
(MySQL harus berjalan di komputermu dan skrip SQL sudah dimuat), jalankan `python seed_mongo.py` dan `pip install pymysql`.
Kredensial MySQL dibaca dari variabel `MYSQL_HOST` (bawaan 127.0.0.1), `MYSQL_PORT` (3306), `MYSQL_USER` (root),
`MYSQL_PASSWORD` (kosong), dan `MYSQL_DB` (loket_musikal).

## Transaksi database

Jika MongoDB berupa replica set (Atlas otomatis), pemesanan dan pembayaran memakai transaksi database.
Pada MongoDB biasa, langkah dijalankan berurutan dan dipulihkan manual bila gagal (stok dikembalikan, dokumen dihapus).
Hasilnya sama bagi pengguna; perbedaannya hanya pada nomor urut id yang bisa melompat saat ada pesanan gagal.

## Variabel lingkungan

| Variabel | Fungsi | Bawaan |
|---|---|---|
| `MONGO_URI` | Alamat MongoDB | `mongodb://127.0.0.1:27017/?directConnection=true` |
| `MONGO_DB` | Nama database | `loket_musikal` |
| `SECRET_KEY` | Kunci sesi Flask | nilai contoh (ganti di produksi) |
| `TANGGAL_DEMO` | Tanggal acuan "hari ini", format `2026-12-10`. Pakai jika jadwal contoh sudah lewat | tanggal sistem |

## Struktur

```
app.py            rute dan halaman web
queries.py        query baca (aggregation pipeline) untuk halaman
mongo_service.py  logika bisnis: pesan, bayar, check-in, batal, ulasan
skema_mongo.py    validasi skema, index, dan counter
muat_data.py      memuat data contoh dari folder data (tanpa MySQL)
seed_mongo.py     migrasi MySQL ke MongoDB (opsional)
data/             data contoh dalam format JSON
templates/        halaman HTML (Jinja2)
static/           CSS, JavaScript denah kursi, font
uji_app.py        pengujian alur aplikasi
```

Uji alur: `python uji_app.py` (mengubah data, jalankan `python muat_data.py` lagi setelahnya).
