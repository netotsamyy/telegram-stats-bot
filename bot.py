import json
import os
from datetime import datetime
from threading import Thread
from flask import Flask
import telebot
from telebot import types

# --- Мини-сервер, чтобы бесплатный хостинг не усыплял бота ---
app = Flask('')

@app.route('/')
def home():
    return "Бот работает 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()
# -------------------------------------------------------------

# Токен будем брать из безопасных настроек сервера (Environment Variables)
TOKEN = os.environ.get("BOT_TOKEN", "ТВОЙ_ТОКЕН_СЮДА")
bot = telebot.TeleBot(TOKEN)
DATA_FILE = "stats_v2.json"

def load_stats():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_stats():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=4)

stats = load_stats()

def get_today():
    return datetime.now().strftime("%Y-%m-%d")

def get_stats_keyboard():
    markup = types.InlineKeyboardMarkup()
    btn_today = types.InlineKeyboardButton("📅 За сегодня", callback_data="stats_today")
    btn_all = types.InlineKeyboardButton("🏆 За всё время", callback_data="stats_all")
    markup.row(btn_today, btn_all)
    return markup

def format_stats_text(chat_id, period="all"):
    chat_key = str(chat_id)
    if chat_key not in stats:
        return "В этом чате пока пусто. Напишите пару сообщений!"

    today = get_today()
    user_totals = []

    for user_id, u_data in stats[chat_key].items():
        name = u_data["name"]
        if period == "today":
            day_data = u_data.get("daily", {}).get(today, {})
            total = day_data.get("text", 0) + day_data.get("stickers", 0) + day_data.get("voice", 0)
            stickers = day_data.get("stickers", 0)
            voice = day_data.get("voice", 0)
        else:
            total = u_data.get("text", 0) + u_data.get("stickers", 0) + u_data.get("voice", 0)
            stickers = u_data.get("stickers", 0)
            voice = u_data.get("voice", 0)

        if total > 0:
            user_totals.append((name, total, stickers, voice))

    if not user_totals:
        return "Сегодня в этом чате ещё никто не писал 😴"

    user_totals.sort(key=lambda x: x[1], reverse=True)
    title = "📅 **Топ активности за сегодня:**\n\n" if period == "today" else "🏆 **Топ активности за всё время:**\n\n"
    
    medals = ["🥇", "🥈", "🥉"]
    lines = [title]
    for idx, (name, total, stickers, voice) in enumerate(user_totals[:15], 1):
        prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
        details = []
        if stickers > 0:
            details.append(f"🎭 {stickers}")
        if voice > 0:
            details.append(f"🎤 {voice}")
        extra = f" ({', '.join(details)})" if details else ""
        lines.append(f"{prefix} **{name}** — {total} сообщ.{extra}")

    return "\n".join(lines)

@bot.message_handler(commands=['stats'])
def send_stats(message):
    text = format_stats_text(message.chat.id, period="all")
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=get_stats_keyboard())

@bot.message_handler(commands=['me'])
def send_my_stats(message):
    chat_key = str(message.chat.id)
    user_key = str(message.from_user.id)
    
    if chat_key not in stats or user_key not in stats[chat_key]:
        bot.reply_to(message, "Я тебя ещё не запомнил. Напиши пару сообщений в чат!")
        return

    u = stats[chat_key][user_key]
    total = u.get("text", 0) + u.get("stickers", 0) + u.get("voice", 0)
    text = (
        f"👤 **Карточка участника: {u['name']}**\n\n"
        f"💬 Всего сообщений: **{total}**\n"
        f"📝 Текстом: {u.get('text', 0)}\n"
        f"🎭 Стикеров: {u.get('stickers', 0)}\n"
        f"🎤 Голосовых/кружочков: {u.get('voice', 0)}"
    )
    bot.reply_to(message, text, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data in ["stats_today", "stats_all"])
def handle_stats_buttons(call):
    period = "today" if call.data == "stats_today" else "all"
    new_text = format_stats_text(call.message.chat.id, period=period)
    try:
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=new_text,
            parse_mode="Markdown",
            reply_markup=get_stats_keyboard()
        )
    except Exception:
        pass
    bot.answer_callback_query(call.id)

@bot.message_handler(content_types=['text', 'sticker', 'voice', 'video_note', 'photo', 'video'])
def count_all(message):
    if message.chat.type not in ['group', 'supergroup'] or message.from_user.is_bot:
        return

    chat_key = str(message.chat.id)
    user_key = str(message.from_user.id)
    user_name = message.from_user.first_name
    today = get_today()

    if chat_key not in stats:
        stats[chat_key] = {}
    if user_key not in stats[chat_key]:
        stats[chat_key][user_key] = {"name": user_name, "text": 0, "stickers": 0, "voice": 0, "daily": {}}
    
    stats[chat_key][user_key]["name"] = user_name
    
    if today not in stats[chat_key][user_key]["daily"]:
        stats[chat_key][user_key]["daily"][today] = {"text": 0, "stickers": 0, "voice": 0}

    if message.content_type == 'sticker':
        stats[chat_key][user_key]["stickers"] += 1
        stats[chat_key][user_key]["daily"][today]["stickers"] += 1
    elif message.content_type in ['voice', 'video_note']:
        stats[chat_key][user_key]["voice"] += 1
        stats[chat_key][user_key]["daily"][today]["voice"] += 1
    else:
        stats[chat_key][user_key]["text"] += 1
        stats[chat_key][user_key]["daily"][today]["text"] += 1

    save_stats()

keep_alive()
print("Бот v2.0 запущен 24/7!")
bot.infinity_polling()
