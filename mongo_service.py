import os
import datetime as dt
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, BulkWriteError

def koneksi(uri=None, nama_db='loket_musikal'):
    uri = uri or os.environ.get('MONGO_URI', 'mongodb://127.0.0.1:27017/?directConnection=true')
    opsi = {}
    if uri.startswith('mongodb+srv://') or 'tls=true' in uri.lower():
        try:  
            import certifi
            opsi['tlsCAFile'] = certifi.where()
        except ImportError:
            pass
    client = MongoClient(uri, **opsi)
    return client, client[nama_db]


_MENDUKUNG = {}

def mendukung_transaksi(client):
    """Transaksi multi-dokumen hanya ada pada replica set (termasuk MongoDB Atlas)."""
    kunci = id(client)
    if kunci not in _MENDUKUNG:
        try:
            _MENDUKUNG[kunci] = client.admin.command('hello').get('setName') is not None
        except Exception:
            _MENDUKUNG[kunci] = False
    return _MENDUKUNG[kunci]

def _jalankan(client, kerja):
    """Menjalankan kerja(session, undo). Pada replica set memakai transaksi database (rollback otomatis).
    Pada MongoDB biasa (standalone) langkah dijalankan berurutan dan dipulihkan manual lewat daftar undo bila gagal."""
    if mendukung_transaksi(client):
        with client.start_session() as s:
            return s.with_transaction(lambda sesi: kerja(sesi, []))
    undo = []
    try:
        return kerja(None, undo)
    except BaseException:
        for pulihkan in reversed(undo):
            try:
                pulihkan()
            except Exception:
                pass
        raise

def next_id(db, nama, session=None):
    """Auto-increment manual lewat koleksi counters (atomic)."""
    r = db.counters.find_one_and_update({'_id': nama}, {'$inc': {'seq': 1}},
                                        return_document=ReturnDocument.AFTER, session=session)
    if r is None:  
        top = db[nama].find_one(sort=[('_id', -1)], session=session)
        try:
            db.counters.insert_one({'_id': nama, 'seq': top['_id'] if top else 0}, session=session)
        except DuplicateKeyError:
            pass
        r = db.counters.find_one_and_update({'_id': nama}, {'$inc': {'seq': 1}},
                                            return_document=ReturnDocument.AFTER, session=session)
    return r['seq']

def denah_kursi(db, id_pertunjukan):
    """Status setiap kursi (kosong/terisi) untuk tampilan denah."""
    pj = db.pertunjukan.find_one({'_id': id_pertunjukan})
    venue = db.venue.find_one({'_id': pj['id_venue']})
    terisi = {t['kursi'] for t in db.tiket.find(
        {'id_pertunjukan': id_pertunjukan, 'status_tiket': {'$ne': 'batal'}, 'kursi': {'$ne': None}})}
    return [{'kursi': f"{k['baris']}{k['nomor']}", 'baris': k['baris'], 'zona': k['zona'],
             'status': 'terisi' if f"{k['baris']}{k['nomor']}" in terisi else 'kosong'} for k in venue['kursi']]

def buat_pesanan(client, db, id_pelanggan, id_pertunjukan, pilihan_tiket, pesanan_makanan=(), metode_bayar='QRIS'):
    """pilihan_tiket: [{'kategori': 'VIP', 'kursi': 'A1'}, ...]; pesanan_makanan: [{'id_menu': 1, 'jumlah': 2}, ...]"""
    def kerja(session, undo):
        pel = db.pelanggan.find_one({'_id': id_pelanggan}, session=session)
        level = db.level_member.find_one({'_id': pel['id_level']}, session=session)
        pj = db.pertunjukan.find_one({'_id': id_pertunjukan}, session=session)
        venue = db.venue.find_one({'_id': pj['id_venue']}, session=session)
        kategori = {k['nama_kategori']: k for k in pj['kategori']}
        zona = {f"{k['baris']}{k['nomor']}": k['zona'] for k in venue['kursi']}
        id_trx = next_id(db, 'transaksi', session)
        tiket_docs, subtotal, dipesan = [], 0, {}
        for p in pilihan_tiket:
            kat = kategori.get(p['kategori'])
            if kat is None or zona.get(p['kursi']) != p['kategori']:
                raise ValueError('Kursi tidak sesuai venue atau zona kategori tiket')
            terjual = db.tiket.count_documents({'id_pertunjukan': id_pertunjukan, 'nama_kategori': p['kategori'],
                                                'status_tiket': {'$ne': 'batal'}}, session=session)
            if terjual + dipesan.get(p['kategori'], 0) >= kat['kuota']:
                raise ValueError('Kuota kategori tiket sudah habis')
            dipesan[p['kategori']] = dipesan.get(p['kategori'], 0) + 1
            id_tiket = next_id(db, 'tiket', session)
            tiket_docs.append({'_id': id_tiket, 'id_transaksi': id_trx, 'id_pertunjukan': id_pertunjukan,
                               'nama_kategori': p['kategori'], 'kursi': p['kursi'], 'kode_tiket': f'MSK-{id_tiket:06d}',
                               'harga_tiket': kat['harga'], 'status_tiket': 'aktif', 'waktu_checkin': None})
            subtotal += kat['harga']
        makanan = []
        for m in pesanan_makanan:  
            menu = db.menu_makanan.find_one_and_update({'_id': m['id_menu'], 'stok': {'$gte': m['jumlah']}},
                                                       {'$inc': {'stok': -m['jumlah']}}, session=session)
            if menu is None:
                raise ValueError('Stok menu tidak mencukupi')
            undo.append(lambda i=menu['_id'], n=m['jumlah']: db.menu_makanan.update_one({'_id': i}, {'$inc': {'stok': n}}))
            makanan.append({'id_menu': menu['_id'], 'nama_menu': menu['nama_menu'], 'jumlah': m['jumlah'],
                            'harga_satuan': menu['harga'], 'subtotal': menu['harga'] * m['jumlah']})
            subtotal += menu['harga'] * m['jumlah']
        potongan = int(subtotal * level['persen_diskon'] / 100)
        undo.append(lambda: (db.tiket.delete_many({'id_transaksi': id_trx}), db.transaksi.delete_one({'_id': id_trx})))
        db.transaksi.insert_one({'_id': id_trx, 'id_pelanggan': id_pelanggan, 'tanggal_transaksi': dt.datetime.now(),
                                 'subtotal': subtotal, 'potongan_diskon': potongan, 'total_bayar': subtotal - potongan,
                                 'makanan': makanan,
                                 'pembayaran': {'metode_bayar': metode_bayar, 'status_bayar': 'Pending', 'tanggal_bayar': None}},
                                session=session)
        db.tiket.insert_many(tiket_docs, session=session)
        return id_trx
    try:
        return _jalankan(client, kerja)
    except (DuplicateKeyError, BulkWriteError) as e:
        if isinstance(e, BulkWriteError) and not any(w.get('code') == 11000 for w in e.details.get('writeErrors', [])):
            raise
        raise ValueError('Kursi sudah terjual pada pertunjukan ini') 

def bayar(client, db, id_transaksi):
    """Pembayaran berhasil: tambah poin (1 per Rp10.000) lalu naikkan level (pengganti trigger MySQL)."""
    def kerja(session, undo):
        trx = db.transaksi.find_one_and_update(
            {'_id': id_transaksi, 'pembayaran.status_bayar': 'Pending'},
            {'$set': {'pembayaran.status_bayar': 'Berhasil', 'pembayaran.tanggal_bayar': dt.datetime.now()}},
            session=session)
        if trx is None:
            raise ValueError('Transaksi tidak ditemukan atau sudah dibayar')
        undo.append(lambda: db.transaksi.update_one({'_id': id_transaksi}, {'$set': {'pembayaran.status_bayar': 'Pending', 'pembayaran.tanggal_bayar': None}}))
        pel = db.pelanggan.find_one_and_update({'_id': trx['id_pelanggan']}, {'$inc': {'poin': trx['total_bayar'] // 10000}},
                                               return_document=ReturnDocument.AFTER, session=session)
        undo.append(lambda: db.pelanggan.update_one({'_id': pel['_id']}, {'$inc': {'poin': -(trx['total_bayar'] // 10000)}}))
        level = db.level_member.find_one({'min_poin': {'$lte': pel['poin']}}, sort=[('min_poin', -1)], session=session)
        db.pelanggan.update_one({'_id': pel['_id']}, {'$set': {'id_level': level['_id']}}, session=session)
        return pel['poin'], level['nama_level']
    return _jalankan(client, kerja)

def checkin(db, kode):
    t = db.tiket.find_one_and_update({'kode_tiket': kode, 'status_tiket': 'aktif'},
                                     {'$set': {'status_tiket': 'terpakai', 'waktu_checkin': dt.datetime.now()}})
    if t is None:
        ada = db.tiket.find_one({'kode_tiket': kode})
        raise ValueError('Kode tiket tidak ditemukan' if ada is None else 'Tiket sudah terpakai atau dibatalkan')

def batalkan_tiket(db, id_tiket):
    """Kursi dilepas (kursi = null) agar dapat dijual kembali; null tidak melanggar unique partial index."""
    return db.tiket.update_one({'_id': id_tiket, 'status_tiket': 'aktif'},
                               {'$set': {'status_tiket': 'batal', 'kursi': None}}).modified_count

def tulis_ulasan(db, id_pelanggan, id_musikal, rating, komentar):
    trx_ids = [t['_id'] for t in db.transaksi.find({'id_pelanggan': id_pelanggan}, {'_id': 1})]
    pert_ids = [p['_id'] for p in db.pertunjukan.find({'id_musikal': id_musikal}, {'_id': 1})]
    if not db.tiket.count_documents({'id_transaksi': {'$in': trx_ids}, 'id_pertunjukan': {'$in': pert_ids},
                                     'status_tiket': 'terpakai'}):
        raise ValueError('Ulasan hanya untuk pelanggan yang sudah menonton musikal ini')
    try:
        db.ulasan.insert_one({'_id': next_id(db, 'ulasan'), 'id_pelanggan': id_pelanggan, 'id_musikal': id_musikal,
                              'rating': rating, 'komentar': komentar, 'tanggal_ulasan': dt.datetime.now()})
    except DuplicateKeyError:
        raise ValueError('Pelanggan sudah pernah mengulas musikal ini')
