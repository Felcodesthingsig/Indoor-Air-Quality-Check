# Asisten Kualitas Udara Ruang Kelas (Sistem AI berbasis MCP)

Proyek Akhir AI Learning/Engineering — Aplikasi chat AIoT untuk memantau kondisi kualitas udara ruang kelas (suhu, kelembapan, CO₂, dan PM2.5) menggunakan arsitektur **Model Context Protocol (MCP)**, **SQLite**, **Groq LLM**, dan **Streamlit**.

## Deskripsi Aplikasi & Masalah yang Dipilih
Kondisi ruang kelas yang mulai pengap akibat kadar CO₂ tinggi atau suhu yang terlalu hangat sering kali tidak disadari oleh pengguna ruangan hingga mengganggu konsentrasi belajar. Aplikasi ini menyediakan asisten chat interaktif yang terhubung langsung ke database sensor ruangan melalui MCP Server, sehingga pengguna dapat memeriksa kondisi ruangan terbaru, melihat ringkasan tren sensor, dan mengetahui ruangan mana saja yang membutuhkan perhatian ventilasi.

### Alur Sistem
`Streamlit UI` → `mcp_chat.py (Groq LLM + FastMCP Client)` → `mcp_server.py (FastMCP SSE)` → `SQLite (data/air_quality.db)`

### Daftar Tool MCP
- `list_rooms`: Menampilkan daftar seluruh ruang kelas yang memiliki sensor aktif.
- `get_latest_reading(room_query)`: Mengambil data sensor terbaru (suhu, kelembapan, CO₂, PM2.5) beserta status kenyamanan ruangan.
- `get_room_summary(room_query, hours)`: Merangkum rata-rata, nilai minimum, dan maksimum sensor dalam rentang jam tertentu.
- `get_rooms_needing_attention(co2_threshold, temp_threshold)`: Mendeteksi ruangan yang nilainya melewati ambang batas nyaman.

## Cara Setup & Penggunaan

### 1. Clone Repositori
```bash
git clone <url-repo-anda>
cd proyek-akhir-mcp-udara
