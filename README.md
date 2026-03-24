# 🤖 IG Auto Scheduler Bot

Bot Telegram untuk auto-schedule upload Reels Instagram dengan AI Caption Generator.

---

## 📦 Fitur

- ✅ Upload video lewat Telegram
- ✅ AI Generate Caption (pakai Claude AI)
- ✅ Queue system dengan jadwal fleksibel
- ✅ Scheduler otomatis (jalan tiap menit)
- ✅ Multi akun Instagram
- ✅ Plan management (Free/Pro/Unlimited)

---

## 🚀 Setup

### 1. Clone & Install

```bash
git clone <repo>
cd igscheduler
pip install -r requirements.txt
```

### 2. Config `.env`

```bash
cp .env.example .env
nano .env
```

Isi:
```
TELEGRAM_BOT_TOKEN=    ← dari @BotFather
ANTHROPIC_API_KEY=     ← dari console.anthropic.com
```

### 3. Jalankan

```bash
python main.py
```

---

## 📱 Cara Pakai (User)

| Command | Fungsi |
|---|---|
| `/start` | Mulai & lihat info plan |
| `/addaccount` | Tambah akun Instagram |
| `/accounts` | Lihat & hapus akun IG |
| `/upload` | Upload + jadwalkan video |
| `/queue` | Lihat antrian |
| `/cancel` | Batalkan antrian |

### Flow Upload:
```
/upload
  → Kirim file video MP4
  → Pilih: AI Caption / Manual
  → (Kalau AI) Pilih kategori → ketik judul video
  → Pilih 1 dari 3 variasi caption AI
  → Pilih akun IG
  → Pilih waktu jadwal
  → ✅ Masuk queue!
```

---

## 🏗️ Struktur Project

```
igscheduler/
├── main.py                  ← Entry point
├── requirements.txt
├── .env.example
│
├── bot/
│   └── handlers.py          ← Semua Telegram handler
│
├── core/
│   ├── caption_ai.py        ← AI Caption Generator
│   └── ig_uploader.py       ← Instagram upload engine
│
├── database/
│   ├── models.py            ← SQLAlchemy models
│   └── crud.py              ← Database operations
│
└── scheduler/
    └── worker.py            ← Auto-upload scheduler
```

---

## 💰 Model Bisnis (Panel)

Kamu bisa jual akses bot ini sebagai panel subscription:

| Plan | Akun IG | Harga |
|---|---|---|
| Free | 1 akun | Gratis |
| Pro | 5 akun | $10/bulan |
| Unlimited | ∞ akun | $30/bulan |

Untuk upgrade plan user, pakai command admin:
```
/setplan <telegram_id> pro
/setplan <telegram_id> unlimited
```
*(Admin command bisa ditambahkan di handlers.py)*

---

## ⚠️ Catatan Penting

- Gunakan hanya untuk **konten milik sendiri**
- Instagram bisa minta **challenge/verifikasi** saat login baru — selesaikan manual dari browser dulu
- Backup session data secara berkala
- Jangan upload terlalu sering (> 3x/hari per akun) untuk menghindari limit

---

## 🔧 Tips Production

```bash
# Pakai screen/tmux biar tetap jalan
screen -S igbot
python main.py

# Atau pakai systemd service
# Atau Docker
```
