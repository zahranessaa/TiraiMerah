"""Query baca (read) untuk halaman web. Semuanya aggregation pipeline MongoDB."""
import datetime as dt

def jadwal(db, dari=None, genre=None):
    """Daftar pertunjukan lengkap: musikal, venue, rating, harga mulai, dan sisa kursi."""
    pipeline = []
    if dari is not None:
        pipeline.append({'$match': {'tanggal_tayang': {'$gte': dari}}})
    pipeline += [
        {'$lookup': {'from': 'musikal', 'localField': 'id_musikal', 'foreignField': '_id', 'as': 'm'}},
        {'$unwind': '$m'},
    ]
    if genre:
        pipeline.append({'$match': {'m.genre': genre}})
    pipeline += [
        {'$lookup': {'from': 'venue', 'localField': 'id_venue', 'foreignField': '_id', 'as': 'v'}},
        {'$unwind': '$v'},
        {'$lookup': {'from': 'ulasan', 'localField': 'id_musikal', 'foreignField': 'id_musikal', 'as': 'u'}},
        {'$project': {'_id': 1, 'id_musikal': 1, 'judul': '$m.judul', 'genre': '$m.genre', 'durasi': '$m.durasi_menit',
                      'nama_venue': '$v.nama_venue', 'kapasitas': {'$size': '$v.kursi'},
                      'tanggal_tayang': 1, 'jam_mulai': 1,
                      'harga_mulai': {'$min': '$kategori.harga'},
                      'rating': {'$avg': '$u.rating'}, 'jumlah_ulasan': {'$size': '$u'}}},
        {'$sort': {'tanggal_tayang': 1, 'jam_mulai': 1}},
    ]
    hasil = list(db.pertunjukan.aggregate(pipeline))
    terisi = {r['_id']: r['n'] for r in db.tiket.aggregate([
        {'$match': {'status_tiket': {'$ne': 'batal'}}},
        {'$group': {'_id': '$id_pertunjukan', 'n': {'$sum': 1}}}])}
    for h in hasil:
        h['sisa'] = h['kapasitas'] - terisi.get(h['_id'], 0)
    return hasil

def daftar_genre(db):
    return sorted({g for m in db.musikal.find({}, {'genre': 1}) for g in m['genre']})

def detail_musikal(db, id_musikal):
    m = db.musikal.find_one({'_id': id_musikal})
    if m is None:
        return None
    ulasan = list(db.ulasan.aggregate([
        {'$match': {'id_musikal': id_musikal}},
        {'$lookup': {'from': 'pelanggan', 'localField': 'id_pelanggan', 'foreignField': '_id', 'as': 'p'}},
        {'$unwind': '$p'},
        {'$project': {'rating': 1, 'komentar': 1, 'tanggal_ulasan': 1, 'nama': '$p.nama_pelanggan'}},
        {'$sort': {'tanggal_ulasan': -1}}]))
    m['ulasan'] = ulasan
    m['rating'] = round(sum(u['rating'] for u in ulasan) / len(ulasan), 1) if ulasan else None
    return m

def tiket_pelanggan(db, id_pelanggan):
    """Semua tiket milik pelanggan beserta judul musikal dan jadwalnya."""
    return list(db.tiket.aggregate([
        {'$lookup': {'from': 'transaksi', 'localField': 'id_transaksi', 'foreignField': '_id', 'as': 'trx'}},
        {'$unwind': '$trx'},
        {'$match': {'trx.id_pelanggan': id_pelanggan}},
        {'$lookup': {'from': 'pertunjukan', 'localField': 'id_pertunjukan', 'foreignField': '_id', 'as': 'pj'}},
        {'$unwind': '$pj'},
        {'$lookup': {'from': 'musikal', 'localField': 'pj.id_musikal', 'foreignField': '_id', 'as': 'm'}},
        {'$unwind': '$m'},
        {'$lookup': {'from': 'venue', 'localField': 'pj.id_venue', 'foreignField': '_id', 'as': 'v'}},
        {'$unwind': '$v'},
        {'$project': {'kode_tiket': 1, 'kursi': 1, 'nama_kategori': 1, 'harga_tiket': 1, 'status_tiket': 1,
                      'id_transaksi': 1, 'status_bayar': '$trx.pembayaran.status_bayar',
                      'id_musikal': '$m._id', 'judul': '$m.judul', 'nama_venue': '$v.nama_venue',
                      'tanggal_tayang': '$pj.tanggal_tayang', 'jam_mulai': '$pj.jam_mulai'}},
        {'$sort': {'tanggal_tayang': -1, 'kode_tiket': 1}}]))

def transaksi_pelanggan(db, id_pelanggan):
    return list(db.transaksi.find({'id_pelanggan': id_pelanggan}).sort('tanggal_transaksi', -1))
