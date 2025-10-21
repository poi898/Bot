import sqlite3
import urllib.request
import time
import threading
from telegram import Bot
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
import asyncio
import re

BOT_TOKEN = "8045242324:AAFl86X8a-T1uVnRbGJHrlemk0TD50bh4ds"  # ← توکنت

def init_db():
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS sources (url TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS targets (chat_id TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS last_posts (url TEXT PRIMARY KEY, last_text TEXT)''')
    conn.commit()
    conn.close()

init_db()

# **URL کامل https://t.me/s/**
def fix_url(url):
    url = url.strip()
    # همیشه https://t.me/s/ اضافه کن
    if not url.startswith('https://t.me/s/'):
        if 't.me/s/' in url:
            url = 'https://' + url
        else:
            url = f'https://t.me/s/{url}'
    return url

# **کپی تضمینی - ساده + قوی**
def scrape_channel(raw_url):
    url = fix_url(raw_url)
    print(f"🔍 **URL کامل:** {url}")
    
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            html = urllib.request.urlopen(req, timeout=20).read().decode()
            print(f"✅ HTML لود شد ({len(html)} بایت)")
            
            # **روش ساده - دقیق**
            start = html.find('class="tgme_widget_message_text"')
            if start != -1:
                start += len('class="tgme_widget_message_text">')
                end = html.find('</div>', start)
                text = html[start:end].strip()
                
                if len(text) > 5:
                    print(f"✅ **متن پیدا شد!** {text[:50]}...")
                    
                    # چک تکراری
                    conn = sqlite3.connect('bot.db')
                    c = conn.cursor()
                    c.execute("SELECT last_text FROM last_posts WHERE url=?", (url,))
                    last = c.fetchone()
                    conn.close()
                    
                    if last and last[0] == text:
                        print("⏭️ تکراری - رد")
                        return None
                    
                    # ذخیره
                    conn = sqlite3.connect('bot.db')
                    c = conn.cursor()
                    c.execute("INSERT OR REPLACE INTO last_posts (url, last_text) VALUES (?, ?)", (url, text))
                    conn.commit()
                    conn.close()
                    
                    return {'text': text}
            
            # **روش جایگزین - هر متن طولانی**
            texts = re.findall(r'>([^<]{20,200})<', html)
            if texts:
                text = texts[0]
                print(f"✅ **روش جایگزین:** {text[:50]}...")
                return {'text': text}
            
            print(f"⚠️ تلاش {attempt+1}: متن نیست")
            time.sleep(2)
            
        except Exception as e:
            print(f"❌ تلاش {attempt+1}: {e}")
            time.sleep(3)
    
    print("❌ کپی نشد!")
    return None

# کپی
async def copy_message(text, bot):
    print(f"📤 **کپی میشه!** {text[:30]}...")
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    c.execute("SELECT chat_id FROM targets")
    targets = [row[0] for row in c.fetchall()]
    conn.close()
    
    for target in targets:
        try:
            await bot.send_message(target, text)
            print(f"✅ **کپی شد!** → {target}")
        except Exception as e:
            print(f"❌ خطا {target}: {e}")

# ========== ربات ==========
async def start(update, context):
    keyboard = [
        [InlineKeyboardButton("📺 منابع", callback_data="sources")],
        [InlineKeyboardButton("📤 مقصدها", callback_data="targets")],
        [InlineKeyboardButton("🧪 تست کپی", callback_data="test")],
        [InlineKeyboardButton("▶️ شروع", callback_data="start_monitor")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🤖 **کپی تضمینی - https://t.me/s/**", reply_markup=reply_markup)

async def button(update, context):
    query = update.callback_query
    await query.answer()
    
    if query.data == "sources":
        conn = sqlite3.connect('bot.db')
        c = conn.cursor()
        c.execute("SELECT url FROM sources")
        sources = [row[0] for row in c.fetchall()]
        conn.close()
        text = f"📺 **منابع ({len(sources)}):**\n\n"
        for s in sources:
            text += f"• {fix_url(s)}\n"
        if not sources:
            text += "❌ **هیچ!**\n"
        text += f"\n**بنویس:** `freesignal4949` **(خودکار کامل میشه) **"
        context.user_data['mode'] = 'source'
        
    elif query.data == "targets":
        conn = sqlite3.connect('bot.db')
        c = conn.cursor()
        c.execute("SELECT chat_id FROM targets")
        targets = [row[0] for row in c.fetchall()]
        conn.close()
        text = f"📤 **مقصدها ({len(targets)}):**\n\n" + "\n".join([f"• {t}" for t in targets or ['هیچ!']])
        text += f"\n\n**بنویس:** `@my_channel`"
        context.user_data['mode'] = 'target'
        
    elif query.data == "test":
        conn = sqlite3.connect('bot.db')
        c = conn.cursor()
        c.execute("SELECT url FROM sources")
        sources = [row[0] for row in c.fetchall()]
        conn.close()
        
        if not sources:
            await query.edit_message_text("❌ **اول منبع اضافه کن!**")
            return
            
        await query.edit_message_text("🧪 **تست کپی... 5 ثانیه**")
        threading.Thread(target=test_all, args=(context.bot, sources), daemon=True).start()
        return
        
    elif query.data == "start_monitor":
        conn = sqlite3.connect('bot.db')
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM sources")
        src = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM targets")
        tgt = c.fetchone()[0]
        conn.close()
        
        if src == 0 or tgt == 0:
            await query.edit_message_text(f"❌ **ناقص!**\n📺: {src} | 📤: {tgt}")
        else:
            await query.edit_message_text("✅ **شروع! فقط پست جدید...**")
            threading.Thread(target=monitor_loop, args=(context.bot,), daemon=True).start()
        return
    
    keyboard = [[InlineKeyboardButton("🔙 بازگشت", callback_data="back")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(text, reply_markup=reply_markup)

async def handle_message(update, context):
    mode = context.user_data.get('mode')
    if not mode: return
        
    text = update.message.text.strip()
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    
    if mode == 'source':
        fixed = fix_url(text)
        c.execute("INSERT OR IGNORE INTO sources (url) VALUES (?)", (fixed,))
        c.execute("DELETE FROM last_posts WHERE url=?", (fixed,))
        await update.message.reply_text(f"✅ `{fixed}` **اضافه شد!**")
    
    elif mode == 'target':
        c.execute("INSERT OR IGNORE INTO targets (chat_id) VALUES (?)", (text,))
        await update.message.reply_text(f"✅ `{text}` **اضافه شد!**")
    
    conn.commit()
    conn.close()
    context.user_data['mode'] = None
    await start(update, context)

def test_all(bot, sources):
    for url in sources:
        print(f"\n🧪 تست: {fix_url(url)}")
        msg = scrape_channel(url)
        if msg and msg['text']:
            asyncio.run_coroutine_threadsafe(copy_message(msg['text'], bot), bot.loop)
            time.sleep(3)
        else:
            print(f"❌ {url}: کپی نشد")
        time.sleep(2)

def monitor_loop(bot):
    print("🔄 مانیتور شروع!")
    while True:
        try:
            conn = sqlite3.connect('bot.db')
            c = conn.cursor()
            c.execute("SELECT url FROM sources")
            sources = [row[0] for row in c.fetchall()]
            conn.close()
            
            for url in sources:
                msg = scrape_channel(url)
                if msg and msg['text']:
                    asyncio.run_coroutine_threadsafe(copy_message(msg['text'], bot), bot.loop)
                time.sleep(3)
            
            time.sleep(15)
        except:
            time.sleep(10)

def main():
    print("🚀 ربات کپی - https://t.me/s/ تضمینی!")
    application = Application.builder().token(BOT_TOKEN).read_timeout(60).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("✅ آماده! /start بزن")
    application.run_polling(drop_pending_updates=True, timeout=60)

if __name__ == "__main__":
    main()
