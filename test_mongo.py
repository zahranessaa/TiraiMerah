import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

uri = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017/?directConnection=true")
db_name = os.getenv("MONGO_DB", "loket_musikal")

try:
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")

    print("BERHASIL TERHUBUNG KE MONGODB!")
    print("Server    :", uri.split("@")[-1] if "@" in uri else uri)
    print("Database  :", db_name)

    db = client[db_name]
    nama_koleksi = sorted(db.list_collection_names())
    if not nama_koleksi:
        print("Database masih kosong. Jalankan: python muat_data.py")
    for nama in nama_koleksi:
        print(f"  {nama:15s} {db[nama].count_documents({})} dokumen")

    client.close()

except Exception as e:
    print("KONEKSI GAGAL!")
    print("Error:", e)
