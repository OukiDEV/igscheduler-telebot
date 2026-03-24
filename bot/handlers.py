"""
Telegram Bot Handlers
Semua command, callback, dan conversation flow
"""
import os
import asyncio
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from loguru import logger

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)

from database.crud import (
    get_or_create_user, get_user, get_ig_accounts, add_ig_account,
    delete_ig_account, add_to_queue, get_user_queue, cancel_queue_item,
    get_ig_account
)
from core.caption_ai import generate_caption, HASHTAG_PRESETS
from core.ig_uploader import login_account, check_session_valid

# States untuk conversation
(
    STATE_WAITING_IG_USER,
    STATE_WAITING_IG_PASS,
    STATE_WAITING_VIDEO,
    STATE_WAITING_CAPTION_CHOICE,
    STATE_WAITING_MANUAL_CAPTION,
    STATE_WAITING_ACCOUNT_SELECT,
    STATE_WAITING_SCHEDULE_TIME,
    STATE_WAITING_CATEGORY,
) = range(8)

user_temp = {}


def get_plan_limits(plan: str) -> int:
    limits = {
        "free": int(os.getenv("FREE_PLAN_MAX_ACCOUNTS", 1)),
        "pro": int(os.getenv("PRO_PLAN_MAX_ACCOUNTS", 5)),
        "unlimited": int(os.getenv("UNLIMITED_PLAN_MAX_ACCOUNTS", 999)),
    }
    return limits.get(plan, 1)


def format_queue_list(items) -> str:
    if not items:
        return "📭 Queue kosong"
    lines = ["📋 <b>Queue kamu:</b>\n"]
    status_emoji = {"pending": "⏳", "uploading": "📤", "done": "✅", "failed": "❌", "cancelled": "🚫"}
    for item in items:
        emoji = status_emoji.get(item.status, "❓")
        time_str = item.scheduled_at.strftime("%d/%m %H:%M")
        lines.append(f"{emoji} <code>#{item.id}</code> - {time_str} | {item.status}")
    return "\n".join(lines)


# ─── COMMANDS ────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db_user = await get_or_create_user(user.id, user.username, user.full_name)
    text = (
        f"👋 Halo, <b>{user.first_name}</b>!\n\n"
        f"🤖 <b>IG Auto Scheduler Bot</b>\n"
        f"Upload konten IG otomatis dengan AI caption.\n\n"
        f"📦 Plan kamu: <b>{db_user.plan.upper()}</b>\n\n"
        f"<b>Perintah utama:</b>\n"
        f"▸ /addaccount — Tambah akun IG\n"
        f"▸ /accounts — Lihat akun IG\n"
        f"▸ /upload — Upload + jadwalkan video\n"
        f"▸ /queue — Lihat antrian\n"
        f"▸ /cancel — Batalkan antrian\n"
        f"▸ /help — Bantuan lengkap"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 <b>Cara pakai bot ini:</b>\n\n"
        "<b>1. Tambah Akun IG</b>\n"
        "Ketik /addaccount → masukkan username &amp; password IG\n\n"
        "<b>2. Upload Video</b>\n"
        "Ketik /upload → kirim file video → AI generate caption → pilih jadwal\n\n"
        "<b>3. Cek Queue</b>\n"
        "Ketik /queue untuk lihat semua antrian upload\n\n"
        "<b>4. Batalkan</b>\n"
        "Ketik /cancel → pilih nomor antrian yang mau dibatalkan\n\n"
        "━━━━━━━━━━━━━━━\n"
        "💡 <b>Tips:</b>\n"
        "• Video harus format MP4, rasio 9:16\n"
        "• AI bisa buat sampai 3 variasi caption\n"
        "• Scheduler jalan otomatis tiap menit\n"
    )
    await update.message.reply_text(text, parse_mode="HTML")


# ─── ADD ACCOUNT FLOW ─────────────────────────────────────────────────────────

async def cmd_add_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db_user = await get_or_create_user(user.id)
    accounts = await get_ig_accounts(db_user.id)
    limit = get_plan_limits(db_user.plan)

    if len(accounts) >= limit:
        await update.message.reply_text(
            f"⚠️ Plan <b>{db_user.plan}</b> hanya bisa {limit} akun IG.\n"
            f"Upgrade plan untuk tambah lebih banyak.",
            parse_mode="HTML"
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "📱 <b>Tambah Akun Instagram</b>\n\n"
        "Ketik username IG kamu (tanpa @):\n\n"
        "<i>Ketik /cancel untuk batal</i>",
        parse_mode="HTML"
    )
    return STATE_WAITING_IG_USER


async def got_ig_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.strip().lstrip("@")
    user_temp[update.effective_user.id] = {"ig_username": username}
    await update.message.reply_text(
        f"✅ Username: @{username}\n\n"
        "🔒 Sekarang masukkan <b>password</b> IG:\n"
        "<i>(pesan password akan dihapus otomatis)</i>",
        parse_mode="HTML"
    )
    return STATE_WAITING_IG_PASS


async def got_ig_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = update.effective_user.id
    password = update.message.text.strip()

    try:
        await update.message.delete()
    except Exception:
        pass

    username = user_temp.get(tg_id, {}).get("ig_username")
    if not username:
        await update.message.reply_text("❌ Terjadi error, mulai ulang dengan /addaccount")
        return ConversationHandler.END

    msg = await update.message.reply_text(f"⏳ Login ke @{username}...")

    success, session_data, error = await login_account(username, password)

    if not success:
        await msg.edit_text(f"❌ Login gagal: {error}\n\nCoba lagi dengan /addaccount")
        return ConversationHandler.END

    db_user = await get_or_create_user(tg_id)
    await add_ig_account(db_user.id, username, session_data)

    await msg.edit_text(
        f"✅ Akun @{username} berhasil ditambahkan!\n\n"
        "Sekarang kamu bisa /upload video."
    )
    user_temp.pop(tg_id, None)
    return ConversationHandler.END


# ─── VIEW ACCOUNTS ────────────────────────────────────────────────────────────

async def cmd_accounts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db_user = await get_or_create_user(update.effective_user.id)
    accounts = await get_ig_accounts(db_user.id)

    if not accounts:
        await update.message.reply_text("📭 Belum ada akun IG.\nTambah dengan /addaccount")
        return

    lines = ["📱 <b>Akun IG kamu:</b>\n"]
    keyboard = []
    for acc in accounts:
        last = acc.last_upload_at.strftime("%d/%m %H:%M") if acc.last_upload_at else "belum pernah"
        lines.append(f"▸ @{acc.username} | Upload terakhir: {last}")
        keyboard.append([InlineKeyboardButton(f"🗑 Hapus @{acc.username}", callback_data=f"del_acc:{acc.id}")])

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def cb_delete_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    account_id = int(query.data.split(":")[1])
    db_user = await get_or_create_user(query.from_user.id)
    await delete_ig_account(account_id, db_user.id)
    await query.edit_message_text("✅ Akun berhasil dihapus.")


# ─── UPLOAD FLOW ─────────────────────────────────────────────────────────────

async def cmd_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db_user = await get_or_create_user(update.effective_user.id)
    accounts = await get_ig_accounts(db_user.id)

    if not accounts:
        await update.message.reply_text("❌ Belum ada akun IG.\nTambah dulu dengan /addaccount")
        return ConversationHandler.END

    await update.message.reply_text(
        "🎬 <b>Upload Video</b>\n\n"
        "Kirim file video MP4 kamu sekarang.\n"
        "<i>(Format: MP4, max 100MB, rasio 9:16 recommended)</i>\n\n"
        "<i>/cancel untuk batal</i>",
        parse_mode="HTML"
    )
    return STATE_WAITING_VIDEO


async def got_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = update.effective_user.id

    if not update.message.video and not update.message.document:
        await update.message.reply_text("❌ Kirim file video ya, bukan yang lain.")
        return STATE_WAITING_VIDEO

    msg = await update.message.reply_text("⏳ Mengunduh video...")

    file_obj = update.message.video or update.message.document
    save_dir = Path("downloads")
    save_dir.mkdir(exist_ok=True)
    save_path = str(save_dir / f"{tg_id}_{file_obj.file_id}.mp4")

    # Retry download sampai 3x kalau koneksi putus
    max_retry = 3
    for attempt in range(1, max_retry + 1):
        try:
            file = await context.bot.get_file(file_obj.file_id)
            await file.download_to_drive(save_path)
            break  # sukses, keluar loop
        except Exception as e:
            logger.warning(f"Download attempt {attempt}/{max_retry} gagal: {e}")
            if attempt == max_retry:
                await msg.edit_text(
                    "❌ Gagal mengunduh video setelah 3x percobaan.\n"
                    "Kemungkinan koneksi tidak stabil. Coba kirim ulang video."
                )
                return STATE_WAITING_VIDEO
            await asyncio.sleep(2)
            await msg.edit_text(f"⏳ Mengunduh video... (percobaan {attempt + 1}/{max_retry})")

    user_temp[tg_id] = {"video_path": save_path}

    await msg.edit_text(
        "✅ Video diterima!\n\n"
        "🤖 <b>Pilih cara caption:</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🤖 AI Generate Caption", callback_data="cap:ai")],
            [InlineKeyboardButton("✍️ Tulis Manual", callback_data="cap:manual")],
        ])
    )
    return STATE_WAITING_CAPTION_CHOICE


async def cb_caption_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tg_id = query.from_user.id
    choice = query.data.split(":")[1]

    if choice == "manual":
        await query.edit_message_text(
            "✍️ Ketik caption kamu:\n<i>(bisa pakai emoji dan hashtag)</i>",
            parse_mode="HTML"
        )
        user_temp[tg_id]["cap_mode"] = "manual"
        return STATE_WAITING_MANUAL_CAPTION

    categories = list(HASHTAG_PRESETS.keys())
    keyboard = [[InlineKeyboardButton(f"#{c}", callback_data=f"cat:{c}")] for c in categories]
    await query.edit_message_text(
        "📂 Pilih <b>kategori konten</b> untuk AI:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    user_temp[tg_id]["cap_mode"] = "ai"
    return STATE_WAITING_CATEGORY


async def cb_category_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tg_id = query.from_user.id
    category = query.data.split(":")[1]
    user_temp[tg_id]["category"] = category

    await query.edit_message_text(
        "💬 Ketik judul/deskripsi singkat video ini:\n"
        "<i>(AI akan buat caption dari sini)</i>",
        parse_mode="HTML"
    )
    return STATE_WAITING_MANUAL_CAPTION


async def got_caption_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = update.effective_user.id
    text_input = update.message.text.strip()
    mode = user_temp.get(tg_id, {}).get("cap_mode", "manual")

    msg = await update.message.reply_text("⏳ Memproses caption...")

    if mode == "ai":
        category = user_temp[tg_id].get("category", "viral")
        try:
            results = await generate_caption(title=text_input, category=category, variations=3)
            user_temp[tg_id]["caption_variants"] = results
            lines = ["🤖 <b>3 Variasi Caption AI:</b>\n"]
            keyboard = []
            for i, r in enumerate(results):
                lines.append(f"<b>[{i+1}]</b> {r['caption']}\n<i>{r['hashtags']}</i>\n")
                keyboard.append([InlineKeyboardButton(f"Pilih #{i+1}", callback_data=f"pickcap:{i}")])

            await msg.edit_text(
                "\n".join(lines),
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            # Tetap di state MANUAL_CAPTION supaya pickcap: callback bisa ditangkap
            return STATE_WAITING_MANUAL_CAPTION

        except Exception as e:
            await msg.edit_text(f"❌ AI error: {e}\nCoba lagi atau tulis manual.")
            return STATE_WAITING_CAPTION_CHOICE
    else:
        user_temp[tg_id]["final_caption"] = text_input
        user_temp[tg_id]["final_hashtags"] = ""
        await msg.delete()
        return await _show_account_select(update, context)


async def cb_pick_caption(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tg_id = query.from_user.id
    idx = int(query.data.split(":")[1])
    variants = user_temp[tg_id].get("caption_variants", [])
    if idx < len(variants):
        user_temp[tg_id]["final_caption"] = variants[idx]["caption"]
        user_temp[tg_id]["final_hashtags"] = variants[idx]["hashtags"]
    await query.edit_message_text("✅ Caption dipilih!")
    return await _show_account_select(query, context)


async def _show_account_select(update_or_query, context):
    if hasattr(update_or_query, 'effective_user'):
        tg_id = update_or_query.effective_user.id
        reply_fn = update_or_query.message.reply_text
    else:
        tg_id = update_or_query.from_user.id
        reply_fn = update_or_query.message.reply_text

    db_user = await get_or_create_user(tg_id)
    accounts = await get_ig_accounts(db_user.id)

    keyboard = [[InlineKeyboardButton(f"@{acc.username}", callback_data=f"acc:{acc.id}")] for acc in accounts]
    await reply_fn(
        "👤 Pilih akun IG untuk upload:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return STATE_WAITING_ACCOUNT_SELECT


async def cb_account_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tg_id = query.from_user.id
    account_id = int(query.data.split(":")[1])
    user_temp[tg_id]["ig_account_id"] = account_id

    now = datetime.now()
    options = [
        ("Sekarang", now),
        ("1 jam lagi", now + timedelta(hours=1)),
        ("3 jam lagi", now + timedelta(hours=3)),
        ("Besok 09:00", (now + timedelta(days=1)).replace(hour=9, minute=0, second=0)),
        ("Besok 18:00", (now + timedelta(days=1)).replace(hour=18, minute=0, second=0)),
    ]

    keyboard = [
        [InlineKeyboardButton(label, callback_data=f"sch:{dt.strftime('%Y%m%d%H%M')}")]
        for label, dt in options
    ]
    keyboard.append([InlineKeyboardButton("⌨️ Masukkan waktu manual", callback_data="sch:manual")])

    await query.edit_message_text(
        "⏰ <b>Pilih waktu upload:</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return STATE_WAITING_SCHEDULE_TIME


async def cb_schedule_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tg_id = query.from_user.id
    val = query.data.split(":")[1]

    if val == "manual":
        await query.edit_message_text(
            "⌨️ Ketik waktu upload:\nFormat: <code>DD/MM HH:MM</code>\nContoh: <code>25/12 18:00</code>",
            parse_mode="HTML"
        )
        return STATE_WAITING_SCHEDULE_TIME

    scheduled_at = datetime.strptime(val, "%Y%m%d%H%M")
    return await _finalize_queue(query, context, tg_id, scheduled_at)


async def got_manual_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = update.effective_user.id
    try:
        scheduled_at = datetime.strptime(update.message.text.strip(), "%d/%m %H:%M")
        scheduled_at = scheduled_at.replace(year=datetime.now().year)
    except ValueError:
        await update.message.reply_text(
            "❌ Format salah. Coba lagi: <code>25/12 18:00</code>",
            parse_mode="HTML"
        )
        return STATE_WAITING_SCHEDULE_TIME

    return await _finalize_queue(update, context, tg_id, scheduled_at)


async def _finalize_queue(update_or_query, context, tg_id, scheduled_at):
    if hasattr(update_or_query, 'effective_user'):
        reply_fn = update_or_query.message.reply_text
    else:
        reply_fn = update_or_query.message.reply_text

    temp = user_temp.get(tg_id, {})
    db_user = await get_or_create_user(tg_id)

    item = await add_to_queue(
        user_id=db_user.id,
        ig_account_id=temp["ig_account_id"],
        video_path=temp["video_path"],
        caption=temp.get("final_caption", ""),
        hashtags=temp.get("final_hashtags", ""),
        scheduled_at=scheduled_at,
    )

    account = await get_ig_account(temp["ig_account_id"])

    await reply_fn(
        f"✅ <b>Video masuk antrian!</b>\n\n"
        f"📋 ID: <code>#{item.id}</code>\n"
        f"👤 Akun: @{account.username if account else '?'}\n"
        f"⏰ Jadwal: {scheduled_at.strftime('%d/%m/%Y %H:%M')}\n\n"
        f"Cek /queue untuk lihat semua antrian.",
        parse_mode="HTML"
    )
    user_temp.pop(tg_id, None)
    return ConversationHandler.END


# ─── QUEUE & CANCEL ──────────────────────────────────────────────────────────

async def cmd_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db_user = await get_or_create_user(update.effective_user.id)
    items = await get_user_queue(db_user.id, limit=10)
    await update.message.reply_text(format_queue_list(items), parse_mode="HTML")


async def cmd_cancel_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db_user = await get_or_create_user(update.effective_user.id)
    items = await get_user_queue(db_user.id)
    pending = [i for i in items if i.status == "pending"]

    if not pending:
        await update.message.reply_text("📭 Tidak ada antrian yang bisa dibatalkan.")
        return

    keyboard = [
        [InlineKeyboardButton(
            f"#{item.id} - {item.scheduled_at.strftime('%d/%m %H:%M')}",
            callback_data=f"cancel_q:{item.id}"
        )]
        for item in pending
    ]
    await update.message.reply_text(
        "❌ Pilih antrian yang mau dibatalkan:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def cb_cancel_queue_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    item_id = int(query.data.split(":")[1])
    db_user = await get_or_create_user(query.from_user.id)
    success = await cancel_queue_item(item_id, db_user.id)
    if success:
        await query.edit_message_text(f"✅ Antrian #{item_id} dibatalkan.")
    else:
        await query.edit_message_text(f"❌ Tidak bisa membatalkan #{item_id}.")


async def cmd_cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_temp.pop(update.effective_user.id, None)
    await update.message.reply_text("❌ Dibatalkan.")
    return ConversationHandler.END


# ─── SETUP BOT ───────────────────────────────────────────────────────────────

def build_application():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN belum diset di .env")

    app = Application.builder().token(token).build()

    add_acc_conv = ConversationHandler(
        entry_points=[CommandHandler("addaccount", cmd_add_account)],
        states={
            STATE_WAITING_IG_USER: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_ig_username)],
            STATE_WAITING_IG_PASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_ig_password)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel_conversation)],
    )

    upload_conv = ConversationHandler(
        entry_points=[CommandHandler("upload", cmd_upload)],
        states={
            STATE_WAITING_VIDEO: [
                MessageHandler(filters.VIDEO | filters.Document.VIDEO, got_video)
            ],
            STATE_WAITING_CAPTION_CHOICE: [
                CallbackQueryHandler(cb_caption_choice, pattern="^cap:")
            ],
            STATE_WAITING_CATEGORY: [
                CallbackQueryHandler(cb_category_selected, pattern="^cat:")
            ],
            STATE_WAITING_MANUAL_CAPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_caption_text),
                CallbackQueryHandler(cb_pick_caption, pattern="^pickcap:"),
            ],
            STATE_WAITING_ACCOUNT_SELECT: [
                CallbackQueryHandler(cb_pick_caption, pattern="^pickcap:"),
                CallbackQueryHandler(cb_account_selected, pattern="^acc:"),
            ],
            STATE_WAITING_SCHEDULE_TIME: [
                CallbackQueryHandler(cb_schedule_selected, pattern="^sch:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_manual_schedule),
            ],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel_conversation)],
        per_message=False,
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("accounts", cmd_accounts))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CommandHandler("cancel", cmd_cancel_queue))
    app.add_handler(add_acc_conv)
    app.add_handler(upload_conv)
    app.add_handler(CallbackQueryHandler(cb_delete_account, pattern="^del_acc:"))
    app.add_handler(CallbackQueryHandler(cb_cancel_queue_item, pattern="^cancel_q:"))

    return app