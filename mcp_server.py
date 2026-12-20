import os
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from fastmcp import FastMCP
from db import get_connection

load_dotenv()

WIB = timezone(timedelta(hours=7))
mcp = FastMCP("classroom-air-quality-mcp")


def _classify_condition(co2_ppm: int, temp_c: float, humidity_pct: float) -> dict:
    issues = []
    if co2_ppm >= 1000:
        issues.append("CO2 tinggi (>= 1000 ppm), segera tingkatkan ventilasi atau buka jendela")
    elif co2_ppm >= 800:
        issues.append("CO2 mulai meningkat (800-999 ppm), disarankan membuka sirkulasi udara")

    if temp_c > 26.0:
        issues.append("suhu ruangan terlalu hangat (> 26°C)")
    elif temp_c < 20.0:
        issues.append("suhu ruangan terlalu dingin (< 20°C)")

    if humidity_pct > 65.0:
        issues.append("kelembapan tinggi (> 65%)")
    elif humidity_pct < 40.0:
        issues.append("udara terlalu kering (< 40%)")

    if co2_ppm >= 1000 or temp_c > 27.0:
        status = "Kurang Nyaman / Perlu Ventilasi Segera"
    elif issues:
        status = "Perlu Perhatian"
    else:
        status = "Nyaman"

    return {
        "status": status,
        "catatan": issues if issues else ["Semua parameter berada pada rentang nyaman untuk belajar."],
    }


def _find_room(conn, room_query: str):
    q = room_query.strip()
    cur = conn.cursor()
    row = cur.execute(
        """
        SELECT room_code, room_name, building, capacity
        FROM rooms
        WHERE UPPER(room_code) = UPPER(?)
           OR LOWER(room_name) LIKE LOWER(?)
           OR LOWER(room_code) LIKE LOWER(?)
        LIMIT 1
        """,
        (q, f"%{q}%", f"%{q}%"),
    ).fetchone()
    return dict(row) if row else None


@mcp.tool()
def list_rooms() -> dict:
    """Menampilkan daftar seluruh ruang kelas yang memiliki sensor kualitas udara aktif."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT room_code, room_name, building, capacity FROM rooms ORDER BY room_code"
        ).fetchall()
        rooms = [dict(r) for r in rows]
        return {
            "total_rooms": len(rooms),
            "rooms": rooms,
        }
    finally:
        conn.close()


@mcp.tool()
def get_latest_reading(room_query: str) -> dict:
    """Mengambil pembacaan sensor kualitas udara terbaru untuk satu ruangan berdasarkan nama atau kode ruangan."""
    conn = get_connection()
    try:
        room = _find_room(conn, room_query)
        if not room:
            available = [
                f"{r['room_name']} ({r['room_code']})"
                for r in conn.execute("SELECT room_code, room_name FROM rooms").fetchall()
            ]
            return {
                "found": False,
                "message": f"Data sensor untuk ruangan '{room_query}' tidak ditemukan di database.",
                "available_rooms": available,
            }

        row = conn.execute(
            """
            SELECT recorded_at, temperature_c, humidity_pct, co2_ppm, pm25_ug_m3
            FROM air_quality_readings
            WHERE room_code = ?
            ORDER BY recorded_at DESC
            LIMIT 1
            """,
            (room["room_code"],),
        ).fetchone()

        if not row:
            return {
                "found": False,
                "room": room,
                "message": f"Ruangan {room['room_name']} terdaftar, tetapi belum memiliki data sensor.",
            }

        reading = dict(row)
        assessment = _classify_condition(
            reading["co2_ppm"], reading["temperature_c"], reading["humidity_pct"]
        )
        return {
            "found": True,
            "room": room,
            "latest_reading": reading,
            "assessment": assessment,
        }
    finally:
        conn.close()


@mcp.tool()
def get_room_summary(room_query: str, hours: int = 12) -> dict:
    """Merangkum statistik (rata-rata, min, maks) suhu, kelembapan, CO2, dan PM2.5 suatu ruangan dalam rentang jam terakhir."""
    conn = get_connection()
    try:
        room = _find_room(conn, room_query)
        if not room:
            return {
                "found": False,
                "message": f"Ruangan '{room_query}' tidak ditemukan di database sensor.",
            }

        since = (datetime.now(WIB) - timedelta(hours=hours)).isoformat()
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_samples,
                ROUND(AVG(temperature_c), 2) AS avg_temp_c,
                MIN(temperature_c) AS min_temp_c,
                MAX(temperature_c) AS max_temp_c,
                ROUND(AVG(humidity_pct), 2) AS avg_humidity_pct,
                ROUND(AVG(co2_ppm), 1) AS avg_co2_ppm,
                MIN(co2_ppm) AS min_co2_ppm,
                MAX(co2_ppm) AS max_co2_ppm,
                ROUND(AVG(pm25_ug_m3), 2) AS avg_pm25_ug_m3
            FROM air_quality_readings
            WHERE room_code = ? AND recorded_at >= ?
            """,
            (room["room_code"], since),
        ).fetchone()

        summary = dict(row)
        if summary["total_samples"] == 0:
            return {
                "found": False,
                "room": room,
                "hours": hours,
                "message": f"Tidak ada pembacaan sensor untuk {room['room_name']} dalam {hours} jam terakhir.",
            }

        return {
            "found": True,
            "room": room,
            "hours": hours,
            "summary": summary,
        }
    finally:
        conn.close()


@mcp.tool()
def get_rooms_needing_attention(co2_threshold: int = 1000, temp_threshold: float = 26.0) -> dict:
    """Mencari ruangan yang pembacaan terbarunya melebihi ambang batas CO2 atau suhu nyaman."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT r.room_code, r.room_name, r.building,
                   a.recorded_at, a.temperature_c, a.humidity_pct, a.co2_ppm, a.pm25_ug_m3
            FROM rooms r
            JOIN air_quality_readings a ON r.room_code = a.room_code
            WHERE a.recorded_at = (
                SELECT MAX(a2.recorded_at)
                FROM air_quality_readings a2
                WHERE a2.room_code = r.room_code
            )
            ORDER BY a.co2_ppm DESC
            """
        ).fetchall()

        flagged = []
        for r in rows:
            item = dict(r)
            if item["co2_ppm"] >= co2_threshold or item["temperature_c"] > temp_threshold:
                item["assessment"] = _classify_condition(
                    item["co2_ppm"], item["temperature_c"], item["humidity_pct"]
                )
                flagged.append(item)

        return {
            "thresholds": {"co2_ppm": co2_threshold, "temperature_c": temp_threshold},
            "total_flagged": len(flagged),
            "rooms_needing_attention": flagged,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8000"))
    print(f"Menjalankan MCP Server di http://{host}:{port}/sse")
    mcp.run(transport="sse", host=host, port=port) 
