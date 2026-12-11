from pymongo import ASCENDING

def buat_validator(db):
    def validator(required, props):
        return {'$jsonSchema': {'bsonType': 'object', 'required': required, 'properties': props}}
    db.create_collection('tiket', validator=validator(
        ['id_transaksi', 'id_pertunjukan', 'nama_kategori', 'kode_tiket', 'harga_tiket', 'status_tiket'],
        {'harga_tiket': {'bsonType': 'number', 'minimum': 0},
         'status_tiket': {'enum': ['aktif', 'terpakai', 'batal']},
         'kursi': {'bsonType': ['string', 'null']}}))
    db.create_collection('ulasan', validator=validator(
        ['id_pelanggan', 'id_musikal', 'rating'],
        {'rating': {'bsonType': 'number', 'minimum': 1, 'maximum': 5}}))
    db.create_collection('transaksi', validator=validator(
        ['id_pelanggan', 'tanggal_transaksi', 'subtotal', 'total_bayar', 'pembayaran'],
        {'total_bayar': {'bsonType': 'number', 'minimum': 0},
         'makanan': {'bsonType': 'array'},
         'pembayaran': {'bsonType': 'object', 'required': ['metode_bayar', 'status_bayar'],
                        'properties': {'status_bayar': {'enum': ['Pending', 'Berhasil', 'Gagal']}}}}))
    db.create_collection('pelanggan', validator=validator(
        ['nama_pelanggan', 'email', 'poin'], {'poin': {'bsonType': 'number', 'minimum': 0}}))

def buat_index(db):
    db.pelanggan.create_index('email', unique=True)
    db.admin.create_index('email', unique=True)
    db.tiket.create_index('kode_tiket', unique=True)
    db.tiket.create_index([('id_pertunjukan', ASCENDING), ('kursi', ASCENDING)], unique=True,
                          partialFilterExpression={'kursi': {'$type': 'string'}}, name='uq_kursi_pertunjukan')
    db.tiket.create_index('id_transaksi')
    db.ulasan.create_index([('id_pelanggan', ASCENDING), ('id_musikal', ASCENDING)], unique=True, name='uq_ulasan')
    db.transaksi.create_index('id_pelanggan')
    db.pertunjukan.create_index('tanggal_tayang')
    db.musikal.create_index('genre')

def buat_counter(db):
    """Counter untuk _id berurutan pada dokumen baru (transaksi, tiket, ulasan, pelanggan)."""
    for name in ['transaksi', 'tiket', 'ulasan', 'pelanggan']:
        top = db[name].find_one(sort=[('_id', -1)])
        db.counters.update_one({'_id': name}, {'$max': {'seq': top['_id'] if top else 0}}, upsert=True)

def pastikan_siap(db, tulis=print):
    """Dipanggil saat aplikasi mulai: memastikan counter dan index ada. Kegagalan hanya diberi peringatan."""
    from pymongo.errors import OperationFailure
    try:
        buat_counter(db)
    except OperationFailure as e:
        tulis('PERINGATAN: counter belum bisa dibuat:', e.details.get('errmsg', e) if e.details else e)
    try:
        buat_index(db)
    except OperationFailure as e:
        pesan = e.details.get('errmsg', str(e)) if e.details else str(e)
        tulis('PERINGATAN: index belum bisa dibuat, sehingga kursi yang sama bisa terjual dua kali.')
        tulis('  Penyebab:', pesan)
        if e.code == 14031:
            tulis('  MongoDB butuh ruang kosong minimal 500 MB pada drive tempat datanya disimpan.')
            tulis('  Kosongkan ruang drive tersebut atau jalankan mongod dengan --dbpath di drive yang lega (lihat README).')
