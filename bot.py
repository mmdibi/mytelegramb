# bot.py
import os
import sqlite3
from telegram import Bot, Update
from telegram.ext import Updater, CommandHandler, CallbackContext
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
import random

# ---------- تنظیمات ----------
TOKEN = "8446142556:AAFQJMfNj4lTMRMWkKqU1NzutwCYoIrBFso"  # در محیط محلی می‌تونی مستقیم بذاری یا از متغیر محیطی استفاده کن
VIDEOS_FOLDER = "videos"                # پوشه‌ای که ویدیوها را قرار می‌دهی
DB_PATH = "subscribers.db"
SEND_HOUR_UTC = 6   # ساعت ارسال روزانه به صورت UTC (مثلاً 6 = 09:00 محلی شما — تنظیم کن)
# ------------------------------

bot = Bot(token=TOKEN)

# ---------- دیتابیس ساده برای ذخیره چت‌آی‌دی و file_id ویدیو ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS subs (chat_id INTEGER PRIMARY KEY)""")
    c.execute("""CREATE TABLE IF NOT EXISTS videos (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, file_id TEXT)""")
    conn.commit()
    conn.close()

def add_sub(chat_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO subs (chat_id) VALUES (?)", (chat_id,))
    conn.commit()
    conn.close()

def get_all_subs():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT chat_id FROM subs")
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]

def add_video_record(filename, file_id=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO videos (filename, file_id) VALUES (?, ?)", (filename, file_id))
    conn.commit()
    conn.close()

def get_videos():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, filename, file_id FROM videos ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return rows

def update_video_file_id(video_id, file_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE videos SET file_id = ? WHERE id = ?", (file_id, video_id))
    conn.commit()
    conn.close()

# ---------- فرمان‌های ربات ----------
def start(update: Update, context: CallbackContext):
    chat_id = update.effective_chat.id
    add_sub(chat_id)
    update.message.reply_text("خوش آمدی! عضویت شما ثبت شد. هر روز یک ویدیو دریافت می‌کنی. برای لغو /stop را بزن.")

def stop(update: Update, context: CallbackContext):
    chat_id = update.effective_chat.id
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM subs WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()
    update.message.reply_text("عضویت شما لغو شد.")

# ---------- ارسال روزانه ویدیو ----------
def send_daily_video():
    subs = get_all_subs()
    videos = get_videos()
    if not subs or not videos:
        print("هیچ عضو یا ویدیویی موجود نیست.")
        return

    # انتخاب ویدیو (اینجا بصورت چرخشی یا تصادفی)
    vid = random.choice(videos)  # (id, filename, file_id)
    vid_id, filename, saved_file_id = vid
    print(f"{datetime.utcnow()} - sending video {filename} to {len(subs)} subscribers")

    # اگر قبلاً upload نشده (file_id ذخیره نشده) -> آپلود و ذخیره file_id
    if not saved_file_id:
        path = os.path.join(VIDEOS_FOLDER, filename)
        if not os.path.exists(path):
            print("فایل ویدیو وجود ندارد:", path)
            return
        # آپلود یک بار و گرفتن file_id
        with open(path, "rb") as f:
            # ارسال به یک چت تست (مثلاً اولین عضو) برای گرفتن file_id
            test_chat = subs[0]
            msg = bot.send_video(chat_id=test_chat, video=f)
            file_id = msg.video.file_id
            update_video_file_id(vid_id, file_id)
            saved_file_id = file_id

    # حالا با file_id برای همه می‌فرستیم (سریع‌تر و کم‌هزینه‌تر)
    for chat_id in subs:
        try:
            bot.send_video(chat_id=chat_id, video=saved_file_id)
        except Exception as e:
            print("خطا در ارسال به", chat_id, e)

# ---------- راه‌اندازی اصلی ----------
def main():
    init_db()
    # درصورتی که ویدیوها رو دستی داخل DB نداریم، آنها را لیست و ذخیره اولیه می‌کنیم
    existing = get_videos()
    if not existing:
        if not os.path.exists(VIDEOS_FOLDER):
            os.makedirs(VIDEOS_FOLDER)
        for fn in sorted(os.listdir(VIDEOS_FOLDER)):
            if fn.lower().endswith((".mp4", ".mov", ".mkv", ".webm")):
                add_video_record(fn, None)

    updater = Updater(token=TOKEN, use_context=True)
    dp = updater.dispatcher
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("stop", stop))

    # زمان‌بندی روزانه با APScheduler (مثال: ساعت SEND_HOUR_UTC به‌صورت UTC)
    import pytz
    scheduler = BackgroundScheduler(timezone=pytz.utc)
    scheduler.add_job(send_daily_video, 'cron', hour=SEND_HOUR_UTC, minute=0)
    scheduler.start()

    updater.start_polling()
    print("Bot started. Press Ctrl+C to stop.")
    updater.idle()

if __name__ == "__main__":
    main()
