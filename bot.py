import re
import sqlite3
import asyncio
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, ContextTypes, filters

BOT_TOKEN = "8672554743:AAGm4FwLv5NN0NR1s7S2QEbg2dnvpXJuvhA"
MAIN_CHANNEL = "@all_off_tg"

conn = sqlite3.connect("duplicates.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS messages (
    chat_id TEXT,
    message_id INTEGER,
    content TEXT,
    PRIMARY KEY(chat_id, message_id, content)
)
""")
conn.commit()

link_pattern = re.compile(r"(https?://\S+|t\.me/\S+|www\.\S+)", re.IGNORECASE)

def normalize(text):
    return " ".join(text.lower().strip().split())

def extract_links(text):
    if not text:
        return []
    return [normalize(link) for link in link_pattern.findall(normalize(text))]

async def auto_delete(msg, delay=60):
    await asyncio.sleep(delay)
    try:
        await msg.delete()
    except:
        pass

async def send_temp(update: Update, text: str):
    msg = await update.message.reply_text(text)
    asyncio.create_task(auto_delete(msg, 60))

async def save_content(chat_id, message_id, contents):
    for content in contents:
        cur.execute(
            "INSERT OR IGNORE INTO messages(chat_id, message_id, content) VALUES(?, ?, ?)",
            (str(chat_id), message_id, content)
        )
    conn.commit()

async def is_duplicate(chat_id, content):
    cur.execute(
        "SELECT message_id FROM messages WHERE chat_id=? AND content=? LIMIT 1",
        (str(chat_id), content)
    )
    return cur.fetchone() is not None

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message or update.channel_post
    if not message:
        return

    text = message.text or message.caption or ""
    if not text or text.startswith("/"):
        return

    chat_id = str(message.chat_id)
    message_id = message.message_id

    links = extract_links(text)
    contents = links if links else [normalize(text)]

    # 1) যদি source group/channel থেকে link আসে, আগে main channel/group এ শুধু link পাঠাবে
    # MAIN_CHANNEL থেকে আসা message আবার MAIN_CHANNEL এ send করবে না
    if links and str(message.chat.username or "").lower() != MAIN_CHANNEL.replace("@", "").lower():
        for link in links:
            try:
                await context.bot.send_message(
                    chat_id=MAIN_CHANNEL,
                    text=link,
                    disable_notification=True
                )
            except Exception as e:
                print("Forward/send link error:", e)

    # 2) এখন current chat duplicate check করবে
    duplicate_found = False
    for content in contents:
        if await is_duplicate(chat_id, content):
            duplicate_found = True
            break

    if duplicate_found:
        try:
            await message.delete()
            print(f"Duplicate deleted from {chat_id}")
        except Exception as e:
            print("Delete error:", e)
        return

    # 3) duplicate না হলে current chat database এ save করবে
    await save_content(chat_id, message_id, contents)

async def clear_database(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.message.chat_id)
    cur.execute("DELETE FROM messages WHERE chat_id=?", (chat_id,))
    conn.commit()
    await send_temp(update, "✅ এই চ্যাটের duplicate database clear করা হয়েছে।")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_temp(update, "✅ Duplicate Guard Bot Active!")

app = Application.builder().token(BOT_TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("clear", clear_database))

app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
app.add_handler(MessageHandler(filters.UpdateType.CHANNEL_POST, handle_message))

print("✅ Bot Running...")
app.run_polling()