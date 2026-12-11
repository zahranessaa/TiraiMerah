import json, datetime as dt
import pymysql
from werkzeug.security import generate_password_hash
from pymongo import MongoClient
from skema_mongo import buat_validator, buat_index, buat_counter
from bson import json_util

import os
from dotenv import load_dotenv
load_dotenv()
MYSQL = dict(user=os.environ.get('MYSQL_USER', 'root'), password=os.environ.get('MYSQL_PASSWORD', ''),
             database=os.environ.get('MYSQL_DB', 'loket_musikal'),
             cursorclass=pymysql.cursors.DictCursor)
if os.environ.get('MYSQL_SOCKET'):          
    MYSQL['unix_socket'] = os.environ['MYSQL_SOCKET']
else:                                         
    MYSQL['host'] = os.environ.get('MYSQL_HOST', '127.0.0.1')
    MYSQL['port'] = int(os.environ.get('MYSQL_PORT', '3306'))
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://127.0.0.1:27017/?directConnection=true')


def rows(cur, sql):
    cur.execute(sql); return cur.fetchall()
def money(x): return int(x)                       
def hhmm(td): s = int(td.total_seconds()); return f'{s//3600:02d}:{s%3600//60:02d}'
def dday(d): return dt.datetime(d.year, d.month, d.day)

my = pymysql.connect(**MYSQL).cursor()
db = MongoClient(MONGO_URI)['loket_musikal']

def copy_aman(nama_koleksi, dokumen):
    """Menyalin dokumen tanpa menimpa data yang sudah ada."""
    koleksi = db[nama_koleksi]

    for data in dokumen:
        koleksi.update_one(
            {'_id': data['_id']},
            {'$setOnInsert': data},
            upsert=True
        )

buat_validator(db)

db.level_member.insert_many([{'_id': r['id_level'], 'nama_level': r['nama_level'], 'min_poin': r['min_poin'],
                              'persen_diskon': int(r['persen_diskon'])} for r in rows(my, 'SELECT * FROM level_member')])
db.admin.insert_many([{'_id': r['id_admin'], 'nama_admin': r['nama_admin'], 'email': r['email'],
                       'password_hash': PW_HASH} for r in rows(my, 'SELECT * FROM admin')])
db.pemain.insert_many([{'_id': r['id_pemain'], 'nama_pemain': r['nama_pemain'], 'biografi': r['biografi']}
                       for r in rows(my, 'SELECT * FROM pemain')])
db.menu_makanan.insert_many([{'_id': r['id_menu'], 'nama_menu': r['nama_menu'], 'jenis': r['jenis'],
                              'harga': money(r['harga']), 'stok': r['stok']} for r in rows(my, 'SELECT * FROM menu_makanan')])
db.pelanggan.insert_many([{'_id': r['id_pelanggan'], 'id_level': r['id_level'], 'nama_pelanggan': r['nama_pelanggan'],
                           'email': r['email'], 'password_hash': PW_HASH, 'no_telepon': r['no_telepon'],
                           'kota': r['kota'], 'poin': r['poin']} for r in rows(my, 'SELECT * FROM pelanggan')])

venues = []
for v in rows(my, 'SELECT * FROM venue'):
    ks = rows(my, f"SELECT baris,nomor,zona FROM kursi WHERE id_venue={v['id_venue']} ORDER BY baris,nomor")
    venues.append({'_id': v['id_venue'], 'nama_venue': v['nama_venue'], 'alamat': v['alamat'],
                   'kapasitas': v['kapasitas'], 'kursi': ks})
db.venue.insert_many(venues)

mus = []
for m in rows(my, 'SELECT * FROM musikal'):
    gen = [r['nama_genre'] for r in rows(my, f"SELECT g.nama_genre FROM musikal_genre mg JOIN genre g USING(id_genre) WHERE mg.id_musikal={m['id_musikal']} ORDER BY g.nama_genre")]
    cast = rows(my, f"SELECT p.id_pemain, p.nama_pemain, pr.nama_peran FROM pemeran pr JOIN pemain p USING(id_pemain) WHERE pr.id_musikal={m['id_musikal']} ORDER BY p.id_pemain")
    mus.append({'_id': m['id_musikal'], 'judul': m['judul'], 'sinopsis': m['sinopsis'],
                'durasi_menit': m['durasi_menit'], 'genre': gen, 'pemeran': cast})
db.musikal.insert_many(mus)

pj = []
for p in rows(my, 'SELECT * FROM pertunjukan'):
    kat = [{'nama_kategori': k['nama_kategori'], 'harga': money(k['harga']), 'kuota': k['kuota']}
           for k in rows(my, f"SELECT * FROM kategori_tiket WHERE id_pertunjukan={p['id_pertunjukan']} ORDER BY id_kategori")]
    pj.append({'_id': p['id_pertunjukan'], 'id_musikal': p['id_musikal'], 'id_venue': p['id_venue'],
               'id_admin': p['id_admin'], 'tanggal_tayang': dday(p['tanggal_tayang']),
               'jam_mulai': hhmm(p['jam_mulai']), 'kategori': kat})
db.pertunjukan.insert_many(pj)

trx = []
for t in rows(my, 'SELECT * FROM transaksi'):
    mk = [{'id_menu': r['id_menu'], 'nama_menu': r['nama_menu'], 'jumlah': r['jumlah'],
           'harga_satuan': money(r['harga']), 'subtotal': money(r['subtotal'])}
          for r in rows(my, f"SELECT dm.*, m.nama_menu, m.harga FROM detail_makanan dm JOIN menu_makanan m USING(id_menu) WHERE dm.id_transaksi={t['id_transaksi']}")]
    b = rows(my, f"SELECT * FROM pembayaran WHERE id_transaksi={t['id_transaksi']}")[0]
    trx.append({'_id': t['id_transaksi'], 'id_pelanggan': t['id_pelanggan'], 'tanggal_transaksi': t['tanggal_transaksi'],
                'subtotal': money(t['subtotal']), 'potongan_diskon': money(t['potongan_diskon']),
                'total_bayar': money(t['total_bayar']), 'makanan': mk,
                'pembayaran': {'metode_bayar': b['metode_bayar'], 'status_bayar': b['status_bayar'],
                               'tanggal_bayar': b['tanggal_bayar']}})
db.transaksi.insert_many(trx)

tk = []
for r in rows(my, """SELECT t.*, kt.nama_kategori, k.baris, k.nomor FROM tiket t
                     JOIN kategori_tiket kt ON kt.id_kategori=t.id_kategori
                     LEFT JOIN kursi k ON k.id_kursi=t.id_kursi"""):
    tk.append({'_id': r['id_tiket'], 'id_transaksi': r['id_transaksi'], 'id_pertunjukan': r['id_pertunjukan'],
               'nama_kategori': r['nama_kategori'], 'kursi': f"{r['baris']}{r['nomor']}" if r['baris'] else None,
               'kode_tiket': r['kode_tiket'], 'harga_tiket': money(r['harga_tiket']),
               'status_tiket': r['status_tiket'], 'waktu_checkin': r['waktu_checkin']})
db.tiket.insert_many(tk)

db.ulasan.insert_many([{'_id': r['id_ulasan'], 'id_pelanggan': r['id_pelanggan'], 'id_musikal': r['id_musikal'],
                        'rating': r['rating'], 'komentar': r['komentar'], 'tanggal_ulasan': r['tanggal_ulasan']}
                       for r in rows(my, 'SELECT * FROM ulasan')])

buat_index(db)

buat_counter(db)

for name in sorted(db.list_collection_names()):
    print(f'{name:15s} {db[name].count_documents({})}')

os.makedirs('data', exist_ok=True)
for name in db.list_collection_names():
    with open(f'data/{name}.json', 'w', encoding='utf-8') as f:
        json.dump(list(db[name].find()), f, default=json_util.default, ensure_ascii=False, indent=1)
