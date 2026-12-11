
import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

try:
    conn = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "zahranessa"),
        password=os.getenv("MYSQL_PASSWORD", "HALO"),
        database=os.getenv("MYSQL_DB", "loket_musikal")
    )

    print("BERHASIL TERHUBUNG KE MYSQL WAMPSERVER!")

    with conn.cursor() as cursor:
        cursor.execute("SELECT VERSION()")
        print("Versi MySQL:", cursor.fetchone()[0])

        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()

        print("\nDAFTAR TABEL MYSQL:")
        for table in tables:
            print("-", table[0])

    conn.close()

except Exception as e:
    print("KONEKSI MYSQL GAGAL!")
    print("Error:", e)

