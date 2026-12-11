import os, sys
try:
    from dotenv import load_dotenv
    load_dotenv()   
except ImportError:
    pass
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError, ConfigurationError, OperationFailure
from bson import json_util
from werkzeug.security import generate_password_hash
from skema_mongo import buat_validator

URI = os.environ.get('MONGO_URI', 'mongodb://127.0.0.1:27017/?directConnection=true')
NAMA_DB = os.environ.get('MONGO_DB', 'loket_musikal')
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
PASSWORD_DEMO = 'musikal123'

try:
    db = MongoClient(URI, serverSelectionTimeoutMS=8000)[NAMA_DB]
    db.command('ping')
except (ServerSelectionTimeoutError, ConfigurationError, OperationFailure) as e:
    tujuan = URI.split('@')[-1] if '@' in URI else URI   # sembunyikan nama pengguna dan sandi
    sys.exit('Tidak bisa terhubung ke MongoDB di ' + tujuan + '. Pastikan MongoDB berjalan, atau untuk Atlas '
             'periksa MONGO_URI di .env (nama pengguna, sandi, host) dan Network Access (IP) di dashboard Atlas.\nDetail: ' + str(e)[:200])

for nama in db.list_collection_names():
    db.drop_collection(nama)
buat_validator(db)
for berkas in sorted(os.listdir(FOLDER)):
    if not berkas.endswith('.json') or berkas == 'counters.json':
        continue
    with open(os.path.join(FOLDER, berkas), encoding='utf-8') as f:
        dokumen = json_util.loads(f.read())
    if dokumen:
        db[berkas[:-5]].insert_many(dokumen)
hash_demo = generate_password_hash(PASSWORD_DEMO)
for koleksi in ('pelanggan', 'admin'):
    db[koleksi].update_many({}, {'$set': {'password_hash': hash_demo}})
from skema_mongo import pastikan_siap
pastikan_siap(db)

for nama in sorted(db.list_collection_names()):
    print(f'{nama:15s} {db[nama].count_documents({})}')
print('Selesai. Masuk dengan akun demo, kata sandi:', PASSWORD_DEMO)
