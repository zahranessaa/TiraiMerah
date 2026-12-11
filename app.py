from dotenv import load_dotenv

load_dotenv()
import os, datetime as dt, secrets
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
from pymongo.errors import DuplicateKeyError, OperationFailure

import mongo_service as svc
import queries as q


app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'ganti-di-produksi')
client, db = svc.koneksi(os.environ.get('MONGO_URI', 'mongodb://127.0.0.1:27017/?directConnection=true'),
                         os.environ.get('MONGO_DB', 'loket_musikal'))
from skema_mongo import pastikan_siap
pastikan_siap(db)

BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
HARI = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']
HARI_PENUH = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']
MAKS_KURSI = 8

def hari_ini():
    """Tanggal acuan 'hari ini'. Atur TANGGAL_DEMO=2026-12-10 jika data contoh sudah lewat."""
    demo = os.environ.get('TANGGAL_DEMO')
    d = dt.date.fromisoformat(demo) if demo else dt.date.today()
    return dt.datetime(d.year, d.month, d.day)


@app.template_filter('rupiah')
def rupiah(n):
    return 'Rp' + f'{int(n or 0):,}'.replace(',', '.')

@app.template_filter('tgl')
def tgl(d):
    return f'{d.day} {BULAN[d.month - 1]} {d.year}'

@app.template_filter('hari')
def hari(d):
    return HARI[d.weekday()]

@app.template_filter('hari_penuh')
def hari_penuh(d):
    return HARI_PENUH[d.weekday()]

@app.template_filter('desimal')
def desimal(x):
    return f'{x:.1f}'.replace('.', ',')

@app.template_filter('bulan')
def bulan(d):
    return BULAN[d.month - 1]


def pengguna():
    if 'uid' not in session:
        return None
    if not hasattr(g, 'pengguna'):
        koleksi = db.admin if session.get('peran') == 'admin' else db.pelanggan
        g.pengguna = koleksi.find_one({'_id': session['uid']})
        if g.pengguna is not None and session.get('peran') != 'admin':
            g.pengguna['level'] = db.level_member.find_one({'_id': g.pengguna['id_level']})
    return g.pengguna

def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_hex(16)
    return session['_csrf']

@app.before_request
def cek_csrf():
    if request.method == 'POST' and request.form.get('_csrf') != session.get('_csrf'):
        abort(400, 'Sesi formulir kedaluwarsa. Muat ulang halaman lalu coba lagi.')

@app.context_processor
def konteks():
    return {'user': pengguna(), 'peran': session.get('peran'), 'csrf_token': csrf_token}

def wajib_login(f):
    @wraps(f)
    def bungkus(*a, **kw):
        if pengguna() is None:
            flash('Masuk dulu untuk melanjutkan.', 'info')
            return redirect(url_for('login', next=request.full_path.rstrip('?')))
        return f(*a, **kw)
    return bungkus

def wajib_pelanggan(f):
    @wraps(f)
    @wajib_login
    def bungkus(*a, **kw):
        if session.get('peran') != 'pelanggan':
            abort(403, 'Halaman ini hanya untuk akun pelanggan.')
        return f(*a, **kw)
    return bungkus

def aman_next(url):
    return url if url and url.startswith('/') and not url.startswith('//') else url_for('index')


@app.route('/')
def index():
    genre = request.args.get('genre') or None
    semua = request.args.get('semua') == '1'
    sekarang = hari_ini()
    data = q.jadwal(db, None if semua else sekarang, genre)
    mendatang = [d for d in data if d['tanggal_tayang'] >= sekarang]
    sorotan = mendatang[0] if mendatang else None
    return render_template('index.html', jadwal=data, sorotan=sorotan, genre_aktif=genre, semua=semua,
                           daftar_genre=q.daftar_genre(db), sekarang=sekarang)

@app.route('/musikal/<int:id_musikal>')
def musikal(id_musikal):
    m = q.detail_musikal(db, id_musikal)
    if m is None:
        abort(404)
    jadwal = [j for j in q.jadwal(db) if j['id_musikal'] == id_musikal]
    boleh_ulas = False
    if session.get('peran') == 'pelanggan':
        sudah = db.ulasan.count_documents({'id_pelanggan': session['uid'], 'id_musikal': id_musikal})
        boleh_ulas = not sudah and any(t['status_tiket'] == 'terpakai' and t['id_musikal'] == id_musikal
                                        for t in q.tiket_pelanggan(db, session['uid']))
    return render_template('musikal.html', m=m, jadwal=jadwal, sekarang=hari_ini(), boleh_ulas=boleh_ulas)

@app.route('/musikal/<int:id_musikal>/ulasan', methods=['POST'])
@wajib_pelanggan
def ulasan(id_musikal):
    try:
        svc.tulis_ulasan(db, session['uid'], id_musikal, int(request.form.get('rating', 0)),
                         request.form.get('komentar', '').strip())
        flash('Ulasanmu sudah tersimpan. Terima kasih!', 'ok')
    except ValueError as e:
        flash(str(e), 'error')
    except OperationFailure:
        flash('Rating harus bernilai 1 sampai 5.', 'error')
    return redirect(url_for('musikal', id_musikal=id_musikal))


def data_pertunjukan(id_pertunjukan):
    pj = db.pertunjukan.find_one({'_id': id_pertunjukan})
    if pj is None:
        abort(404)
    pj['musikal'] = db.musikal.find_one({'_id': pj['id_musikal']})
    pj['venue'] = db.venue.find_one({'_id': pj['id_venue']})
    return pj

@app.route('/pertunjukan/<int:id_pertunjukan>/kursi')
def kursi(id_pertunjukan):
    pj = data_pertunjukan(id_pertunjukan)
    denah = svc.denah_kursi(db, id_pertunjukan)
    baris = {}
    for k in denah:
        baris.setdefault(k['baris'], []).append(k)
    kategori = {k['nama_kategori']: k for k in pj['kategori']}
    for nama, kat in kategori.items():
        kat['sisa'] = sum(1 for k in denah if k['zona'] == nama and k['status'] == 'kosong')
    menu = list(db.menu_makanan.find({'stok': {'$gt': 0}}).sort([('jenis', 1), ('nama_menu', 1)]))
    u = pengguna() if session.get('peran') == 'pelanggan' else None
    konfig = {'harga': {n: k['harga'] for n, k in kategori.items()},
              'diskon': u['level']['persen_diskon'] if u else 0,
              'maks': MAKS_KURSI,
              'menu': {str(m['_id']): {'nama': m['nama_menu'], 'harga': m['harga'], 'stok': m['stok']} for m in menu}}
    sudah_lewat = pj['tanggal_tayang'] < hari_ini()
    return render_template('kursi.html', pj=pj, baris=baris, kategori=kategori, menu=menu,
                           konfig=konfig, sudah_lewat=sudah_lewat)

@app.route('/pertunjukan/<int:id_pertunjukan>/pesan', methods=['POST'])
@wajib_pelanggan
def pesan(id_pertunjukan):
    pj = data_pertunjukan(id_pertunjukan)
    if pj['tanggal_tayang'] < hari_ini():
        flash('Pertunjukan ini sudah lewat.', 'error')
        return redirect(url_for('kursi', id_pertunjukan=id_pertunjukan))
    pilih = request.form.getlist('kursi')
    if not pilih:
        flash('Pilih minimal satu kursi.', 'error')
        return redirect(url_for('kursi', id_pertunjukan=id_pertunjukan))
    if len(pilih) > MAKS_KURSI or len(set(pilih)) != len(pilih):
        flash(f'Maksimal {MAKS_KURSI} kursi per pesanan.', 'error')
        return redirect(url_for('kursi', id_pertunjukan=id_pertunjukan))
    zona = {f"{k['baris']}{k['nomor']}": k['zona'] for k in pj['venue']['kursi']}
    tiket = [{'kategori': zona.get(k), 'kursi': k} for k in pilih]
    makanan = []
    for m in db.menu_makanan.find():
        try:
            n = int(request.form.get(f"qty_{m['_id']}", 0) or 0)
        except ValueError:
            n = 0
        if n > 0:
            makanan.append({'id_menu': m['_id'], 'jumlah': n})
    metode = request.form.get('metode') if request.form.get('metode') in ('QRIS', 'Transfer Bank') else 'QRIS'
    try:
        id_trx = svc.buat_pesanan(client, db, session['uid'], id_pertunjukan, tiket, makanan, metode)
    except ValueError as e:
        flash(str(e), 'error')
        return redirect(url_for('kursi', id_pertunjukan=id_pertunjukan))
    except OperationFailure as e:
        flash('Pesanan gagal diproses oleh database. Coba lagi sebentar lagi.', 'error')
        return redirect(url_for('kursi', id_pertunjukan=id_pertunjukan))
    flash('Pesanan dibuat. Selesaikan pembayaran agar tiketmu aktif.', 'ok')
    return redirect(url_for('struk', id_transaksi=id_trx))

@app.route('/transaksi/<int:id_transaksi>')
@wajib_pelanggan
def struk(id_transaksi):
    t = db.transaksi.find_one({'_id': id_transaksi, 'id_pelanggan': session['uid']})
    if t is None:
        abort(404)
    tiket = list(db.tiket.find({'id_transaksi': id_transaksi}).sort('_id', 1))
    pj = db.pertunjukan.find_one({'_id': tiket[0]['id_pertunjukan']}) if tiket else None
    m = db.musikal.find_one({'_id': pj['id_musikal']}) if pj else None
    v = db.venue.find_one({'_id': pj['id_venue']}, {'nama_venue': 1}) if pj else None
    return render_template('struk.html', t=t, tiket=tiket, pj=pj, m=m, v=v)

@app.route('/transaksi/<int:id_transaksi>/bayar', methods=['POST'])
@wajib_pelanggan
def bayar(id_transaksi):
    if db.transaksi.count_documents({'_id': id_transaksi, 'id_pelanggan': session['uid']}) == 0:
        abort(404)
    level_lama = pengguna()['level']['nama_level']
    try:
        poin, level = svc.bayar(client, db, id_transaksi)
        msg = f'Pembayaran berhasil. Kamu mendapat poin, total sekarang {poin}.'
        if level != level_lama:
            msg += f' Selamat, levelmu naik menjadi {level}!'
        flash(msg, 'ok')
    except ValueError as e:
        flash(str(e), 'error')
    return redirect(url_for('struk', id_transaksi=id_transaksi))

@app.route('/tiket-saya')
@wajib_pelanggan
def tiket_saya():
    return render_template('tiket_saya.html', tiket=q.tiket_pelanggan(db, session['uid']),
                           transaksi=q.transaksi_pelanggan(db, session['uid']), sekarang=hari_ini())

@app.route('/tiket/<int:id_tiket>/batalkan', methods=['POST'])
@wajib_pelanggan
def batalkan(id_tiket):
    t = next((x for x in q.tiket_pelanggan(db, session['uid']) if x['_id'] == id_tiket), None)
    if t is None:
        abort(404)
    if t['tanggal_tayang'] < hari_ini():
        flash('Tiket pertunjukan yang sudah lewat tidak bisa dibatalkan.', 'error')
    elif svc.batalkan_tiket(db, id_tiket):
        flash(f"Tiket {t['kode_tiket']} dibatalkan dan kursi {t['kursi']} dilepas.", 'ok')
    else:
        flash('Tiket ini tidak dapat dibatalkan.', 'error')
    return redirect(url_for('tiket_saya'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    nxt = request.values.get('next', '')
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        sandi = request.form.get('password', '')
        for peran, koleksi in (('pelanggan', db.pelanggan), ('admin', db.admin)):
            akun = koleksi.find_one({'email': email})
            if akun and check_password_hash(akun['password_hash'], sandi):
                session.clear()
                session['uid'], session['peran'] = akun['_id'], peran
                flash(f"Halo, {akun.get('nama_pelanggan') or akun['nama_admin']}!", 'ok')
                return redirect(aman_next(nxt))
        flash('Email atau kata sandi tidak cocok.', 'error')
    return render_template('login.html', next=nxt)

@app.route('/daftar', methods=['GET', 'POST'])
def daftar():
    if request.method == 'POST':
        f = request.form
        email = f.get('email', '').strip().lower()
        if len(f.get('password', '')) < 6:
            flash('Kata sandi minimal 6 karakter.', 'error')
        elif not f.get('nama', '').strip() or '@' not in email:
            flash('Isi nama dan email yang valid.', 'error')
        else:
            try:
                uid = svc.next_id(db, 'pelanggan')
                db.pelanggan.insert_one({'_id': uid, 'id_level': 1, 'nama_pelanggan': f['nama'].strip(), 'email': email,
                                         'password_hash': generate_password_hash(f['password']),
                                         'no_telepon': f.get('no_telepon', '').strip(), 'kota': f.get('kota', '').strip(),
                                         'poin': 0})
                session.clear()
                session['uid'], session['peran'] = uid, 'pelanggan'
                flash('Akun dibuat. Selamat datang di Loket Musikal!', 'ok')
                return redirect(url_for('index'))
            except DuplicateKeyError:
                flash('Email ini sudah terdaftar. Coba masuk.', 'error')
    return render_template('daftar.html')

@app.route('/keluar', methods=['POST'])
def keluar():
    session.clear()
    flash('Kamu sudah keluar.', 'info')
    return redirect(url_for('index'))

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
def galat(e):
    return render_template('galat.html', e=e), e.code

if __name__ == '__main__':
    app.run(debug=True)
