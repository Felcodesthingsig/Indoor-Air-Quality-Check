from datetime import datetime, timedelta, timezone
from db import get_connection

WIB = timezone(timedelta(hours=7))


def seed() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS rooms (
            room_code TEXT PRIMARY KEY,
            room_name TEXT NOT NULL,
            building TEXT NOT NULL,
            capacity INTEGER NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS air_quality_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_key TEXT UNIQUE NOT NULL,
            room_code TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            temperature_c REAL NOT NULL,
            humidity_pct REAL NOT NULL,
            co2_ppm INTEGER NOT NULL,
            pm25_ug_m3 REAL NOT NULL,
            FOREIGN KEY (room_code) REFERENCES rooms(room_code)
        )
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_readings_room_time
        ON air_quality_readings (room_code, recorded_at DESC)
    """)

    rooms = [
        ("LAB-KOM-1", "Lab Komputer 1", "Gedung A", 40),
        ("R-301", "Ruang Kelas 301", "Gedung A", 35),
        ("R-302", "Ruang Kelas 302", "Gedung A", 35),
        ("PERPUS-LT2", "Perpustakaan Lantai 2", "Gedung B", 60),
    ]

    cur.executemany("""
        INSERT INTO rooms (room_code, room_name, building, capacity)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(room_code) DO UPDATE SET
            room_name = excluded.room_name,
            building = excluded.building,
            capacity = excluded.capacity
    """, rooms)

    now = datetime.now(WIB).replace(minute=0, second=0, microsecond=0)

    # Format: (sample_key, room_code, hours_ago, temp_c, humidity_pct, co2_ppm, pm25)
    readings = [
        # Lab Komputer 1 (cenderung pengap & CO2 tinggi saat dipakai praktikum)
        ("lab1_h9", "LAB-KOM-1", 9, 25.2, 56.0, 680, 14.5),
        ("lab1_h6", "LAB-KOM-1", 6, 26.5, 60.0, 940, 19.2),
        ("lab1_h3", "LAB-KOM-1", 3, 27.1, 63.5, 1120, 24.8),
        ("lab1_h0", "LAB-KOM-1", 0, 27.6, 65.0, 1240, 28.4),

        # Ruang Kelas 301 (kondisi nyaman & ideal)
        ("r301_h9", "R-301", 9, 23.4, 50.0, 480, 9.8),
        ("r301_h6", "R-301", 6, 23.9, 52.5, 550, 11.2),
        ("r301_h3", "R-301", 3, 24.1, 53.0, 590, 12.0),
        ("r301_h0", "R-301", 0, 23.8, 51.5, 540, 10.6),

        # Ruang Kelas 302 ( hangat dan agak lembap)
        ("r302_h9", "R-302", 9, 24.8, 59.0, 620, 13.0),
        ("r302_h6", "R-302", 6, 25.6, 64.0, 780, 16.5),
        ("r302_h3", "R-302", 3, 26.2, 67.5, 890, 18.9),
        ("r302_h0", "R-302", 0, 26.4, 68.0, 920, 20.1),

        # Perpustakaan Lantai 2 (sejuk dan sirkulasi baik)
        ("perp_h9", "PERPUS-LT2", 9, 22.5, 48.0, 430, 8.1),
        ("perp_h6", "PERPUS-LT2", 6, 22.8, 49.5, 460, 8.7),
        ("perp_h3", "PERPUS-LT2", 3, 23.0, 50.0, 490, 9.3),
        ("perp_h0", "PERPUS-LT2", 0, 22.9, 49.0, 455, 8.5),
    ]

    for key, code, hours_ago, temp, hum, co2, pm25 in readings:
        recorded_at = (now - timedelta(hours=hours_ago)).isoformat()
        cur.execute("""
            INSERT INTO air_quality_readings (
                sample_key, room_code, recorded_at,
                temperature_c, humidity_pct, co2_ppm, pm25_ug_m3
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sample_key) DO UPDATE SET
                room_code = excluded.room_code,
                recorded_at = excluded.recorded_at,
                temperature_c = excluded.temperature_c,
                humidity_pct = excluded.humidity_pct,
                co2_ppm = excluded.co2_ppm,
                pm25_ug_m3 = excluded.pm25_ug_m3
        """, (key, code, recorded_at, temp, hum, co2, pm25))

    conn.commit()
    conn.close()
    print(f"Database berhasil di-seed: {len(rooms)} ruangan dan {len(readings)} data sensor.")


if __name__ == "__main__":
    seed()
