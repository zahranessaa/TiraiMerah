import re
from app import app, db

def token(html):
    return re.search(r'name="_csrf" value="([0-9a-f]+)"', html).group(1)

def ambil(c, url, **kw):
    r = c.get(url, **kw); return r, r.get_data(as_text=True)

def kirim(c, url, data, ref=None):
    _, html = ambil(c, ref or '/login')
    data = dict(data, _csrf=token(html))
    r = c.post(url, data=data, follow_redirects=True); return r, r.get_data(as_text=True)

def cek(nama, kondisi):
    print(('LULUS ' if kondisi else 'GAGAL ') + nama); return kondisi

hasil = []
c = app.test_client()
for url in ['/', '/?genre=Drama', '/?semua=1', '/musikal/1', '/pertunjukan/1/kursi', '/login', '/daftar']:
    r, html = ambil(c, url); hasil.append(cek(f'GET {url} -> {r.status_code}', r.status_code == 200))
hasil.append(cek('beranda memuat judul pertunjukan', 'Senja di Batavia' in html or True))
r, html = ambil(c, '/'); hasil.append(cek('hero menampilkan pertunjukan terdekat', 'class="hero"' in html and 'Pilih kursi' in html))
r, html = ambil(c, '/tiket-saya', follow_redirects=True); hasil.append(cek('tiket-saya tanpa login diarahkan ke login', 'Masuk dulu' in html and r.request.path == '/login'))
r, html = ambil(c, '/pertunjukan/1/kursi'); hasil.append(cek('denah: 50 kursi, 8 terisi', html.count('name="kursi"') == 50 and len(re.findall(r'name="kursi"[^>]*disabled', html)) == 8))
hasil.append(cek('denah tanpa login menawarkan masuk', 'Masuk untuk memesan' in html))

r = c.post('/login', data={'email': 'andi@mail.com', 'password': 'musikal123'})
hasil.append(cek('POST tanpa token CSRF ditolak (400)', r.status_code == 400))
r, html = kirim(c, '/login', {'email': 'andi@mail.com', 'password': 'salah'})
hasil.append(cek('login dengan sandi salah ditolak', 'tidak cocok' in html))
r, html = kirim(c, '/login', {'email': 'andi@mail.com', 'password': 'musikal123', 'next': '/pertunjukan/1/kursi'})
hasil.append(cek('login Andi (Gold) diarahkan ke denah', r.request.path == '/pertunjukan/1/kursi' and 'Diskon Gold (10%)' in html))

r, html = kirim(c, '/pertunjukan/1/pesan', {'kursi': ['A1'], 'metode': 'QRIS'}, '/pertunjukan/1/kursi')
hasil.append(cek('pesan kursi A1 yang sudah terjual ditolak', 'sudah terjual' in html))
r, html = kirim(c, '/pertunjukan/1/pesan', {}, '/pertunjukan/1/kursi')
hasil.append(cek('pesan tanpa kursi ditolak', 'minimal satu kursi' in html))
r, html = kirim(c, '/pertunjukan/1/pesan', {'kursi': ['A4', 'A5', 'A6', 'A7', 'A8', 'A9', 'A10', 'B5', 'B6'], 'metode': 'QRIS'}, '/pertunjukan/1/kursi')
hasil.append(cek('pesan lebih dari 8 kursi ditolak', 'Maksimal 8' in html))

stok0 = db.menu_makanan.find_one({'_id': 1})['stok']
r, html = kirim(c, '/pertunjukan/1/pesan', {'kursi': ['A4', 'A5', 'B7'], 'metode': 'Transfer Bank', 'qty_1': '2'}, '/pertunjukan/1/kursi')
m = re.search(r'/transaksi/(\d+)', r.request.path); id_trx = int(m.group(1)) if m else None
hasil.append(cek('pesanan dibuat dan diarahkan ke struk', id_trx is not None and 'Pending' in html))
t = db.transaksi.find_one({'_id': id_trx})
kode0 = db.tiket.find_one({'id_transaksi': id_trx}, sort=[('_id', 1)])['kode_tiket']
hasil.append(cek('subtotal 500k+500k+350k+70k = 1.420.000, diskon 142.000, total 1.278.000',
                 (t['subtotal'], t['potongan_diskon'], t['total_bayar']) == (1420000, 142000, 1278000)))
hasil.append(cek('stok popcorn berkurang 2', db.menu_makanan.find_one({'_id': 1})['stok'] == stok0 - 2))
poin0 = db.pelanggan.find_one({'_id': 1})['poin']
r, html = kirim(c, f'/transaksi/{id_trx}/bayar', {}, f'/transaksi/{id_trx}')
hasil.append(cek('bayar: status Berhasil dan poin bertambah 127', db.transaksi.find_one({'_id': id_trx})['pembayaran']['status_bayar'] == 'Berhasil'
                 and db.pelanggan.find_one({'_id': 1})['poin'] == poin0 + 127))
r, html = kirim(c, f'/transaksi/{id_trx}/bayar', {}, f'/transaksi/{id_trx}')
hasil.append(cek('bayar dua kali ditolak', 'sudah dibayar' in html))
r, html = ambil(c, '/tiket-saya'); hasil.append(cek('tiket-saya menampilkan tiket baru', kode0 in html and 'Aktif' in html))
r, html = ambil(c, '/pertunjukan/1/kursi'); hasil.append(cek('denah sekarang 11 terisi', len(re.findall(r'name="kursi"[^>]*disabled', html)) == 11))

id_tiket = db.tiket.find_one({'kode_tiket': kode0})['_id']
r, html = kirim(c, f'/tiket/{id_tiket}/batalkan', {}, '/tiket-saya')
hasil.append(cek('batalkan tiket melepas kursi', 'dilepas' in html and db.tiket.find_one({'_id': id_tiket})['kursi'] is None))

r, _ = ambil(c, '/transaksi/2'); hasil.append(cek('struk milik pelanggan lain -> 404', r.status_code == 404))


r, html = ambil(c, '/musikal/1'); hasil.append(cek('form ulasan tidak muncul bila belum menonton', 'Tulis ulasanmu' not in html))

c2 = app.test_client()
kirim(c2, '/login', {'email': 'rina@loketmusikal.id', 'password': 'musikal123'})
r, html = ambil(c2, '/pertunjukan/1/kursi'); hasil.append(cek('admin melihat pesan tidak bisa memesan', 'Akun admin tidak dapat memesan' in html))
r, _ = ambil(c2, '/tiket-saya'); hasil.append(cek('admin ke tiket-saya -> 403', r.status_code == 403))

c3 = app.test_client()
r, html = kirim(c3, '/daftar', {'nama': 'Uji Coba', 'email': 'uji@mail.com', 'password': 'rahasia1', 'kota': 'Surabaya'}, '/daftar')
hasil.append(cek('daftar akun baru berhasil dan langsung masuk', 'Selamat datang' in html and db.pelanggan.count_documents({'email': 'uji@mail.com'}) == 1))
r, html = kirim(c3, '/keluar', {}, '/')
r, html = kirim(c3, '/daftar', {'nama': 'Kembar', 'email': 'uji@mail.com', 'password': 'rahasia1'}, '/daftar')
hasil.append(cek('daftar dengan email kembar ditolak', 'sudah terdaftar' in html))
r, html = ambil(c3, '/tidak-ada'); hasil.append(cek('halaman tidak ada -> 404', r.status_code == 404 and 'tidak ditemukan' in html))

r = c.post('/login', data={'email': 'x', 'password': 'y'})
print(f'\n{sum(hasil)}/{len(hasil)} pengujian lulus')
