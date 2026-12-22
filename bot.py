import json
import os
import re
import time
from datetime import datetime
from threading import Thread
from flask import Flask
import telebot
from telebot import types

app = Flask('')

@app.route('/')
def home():
    return "Бот работает 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    Thread(target=run_web).start()

TOKEN = os.environ.get("BOT_TOKEN", "ТВОЙ_ТОКЕН_СЮДА")
bot = telebot.TeleBot(TOKEN)
DATA_FILE = "bot_data_v3.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"stats": {}, "rules": {}}

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

data = load_data()

def get_today():
    return datetime.now().strftime("%Y-%m-%d")

def is_admin(chat_id, user_id):
    try:
        return bot.get_chat_member(chat_id, user_id).status in ['creator', 'administrator']
    except Exception:
        return False

def get_chat_rules(chat_id):
    k = str(chat_id)
    if k not in data["rules"]:
        data["rules"][k] = {"block_links": False, "bad_words": []}
    return data["rules"][k]

def get_settings_keyboard(chat_id):
    rules = get_chat_rules(chat_id)
    markup = types.InlineKeyboardMarkup()
    st = "🔴 ВКЛ (удалять)" if rules["block_links"] else "🟢 ВЫКЛ (разрешены)"
    markup.row(types.InlineKeyboardButton(f"Ссылки: {st}", callback_data="toggle_links"))
    markup.row(types.InlineKeyboardButton(f"Стоп-слова ({len(rules['bad_words'])})", callback_data="show_words"))
    return markup

@bot.message_handler(commands=['settings'])
def open_settings(message):
    if message.chat.type not in ['group', 'supergroup']:
        bot.reply_to(message, "Эта команда работает только в группах!")
        return
    if not is_admin(message.chat.id, message.from_user.id):
        bot.reply_to(message, "⛔ Настраивать правила могут только админы.")
        return
    text = "⚙️ **Настройки модерации**\n• Добавить слово: `/banword слово`\n• Удалить слово: `/unbanword слово`\n⚠️ *Выдайте боту права админа!*"
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=get_settings_keyboard(message.chat.id))

@bot.message_handler(commands=['banword'])
def add_bad_word(message):
    if message.chat.type not in ['group', 'supergroup'] or not is_admin(message.chat.id, message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "Пример: `/banword казино`", parse_mode="Markdown")
        return
    word = parts[1].strip().lower()
    rules = get_chat_rules(message.chat.id)
    if word not in rules["bad_words"]:
        rules["bad_words"].append(word)
        save_data()
        bot.reply_to(message, f"✅ Слово **«{word}»** добавлено.", parse_mode="Markdown")

@bot.message_handler(commands=['unbanword'])
def remove_bad_word(message):
    if message.chat.type not in ['group', 'supergroup'] or not is_admin(message.chat.id, message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        return
    word = parts[1].strip().lower()
    rules = get_chat_rules(message.chat.id)
    if word in rules["bad_words"]:
        rules["bad_words"].remove(word)
        save_data()
        bot.reply_to(message, f"🗑 Слово **«{word}»** удалено.", parse_mode="Markdown")
def get_stats_keyboard():
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("📅 За сегодня", callback_data="stats_today"),
        types.InlineKeyboardButton("🏆 За всё время", callback_data="stats_all")
    )
    return markup

def format_stats_text(chat_id, period="all"):
    k = str(chat_id)
    if k not in data["stats"]:
        return "В этом чате пока пусто!"
    today = get_today()
    totals = []
    for uid, u in data["stats"][k].items():
        src = u.get("daily", {}).get(today, {}) if period == "today" else u
        cnt = src.get("text", 0) + src.get("stickers", 0) + src.get("voice", 0)
        if cnt > 0:
            totals.append((u["name"], cnt))
    if not totals:
        return "Сегодня ещё никто не писал 😴"
    totals.sort(key=lambda x: x[1], reverse=True)
    title = "📅 **Топ за сегодня:**\n\n" if period == "today" else "🏆 **Топ за всё время:**\n\n"
    medals = ["🥇", "🥈", "🥉"]
    lines = [title]
    for i, (name, cnt) in enumerate(totals[:15], 1):
        p = medals[i - 1] if i <= 3 else f"{i}."
        lines.append(f"{p} **{name}** — {cnt} сообщ.")
    return "\n".join(lines)

@bot.message_handler(commands=['stats'])
def send_stats(message):
    bot.send_message(message.chat.id, format_stats_text(message.chat.id, "all"), parse_mode="Markdown", reply_markup=get_stats_keyboard())

@bot.message_handler(commands=['me'])
def send_my_stats(message):
    k, u_id = str(message.chat.id), str(message.from_user.id)
    if k not in data["stats"] or u_id not in data["stats"][k]:
        bot.reply_to(message, "Напиши пару сообщений, чтобы я тебя запомнил!")
        return
    u = data["stats"][k][u_id]
    tot = u.get("text", 0) + u.get("stickers", 0) + u.get("voice", 0)
    bot.reply_to(message, f"👤 **{u['name']}** — сообщений: **{tot}** (стикеров: {u.get('stickers', 0)}, голосовых: {u.get('voice', 0)})", parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    cid = call.message.chat.id
    if call.data in ["stats_today", "stats_all"]:
        per = "today" if call.data == "stats_today" else "all"
        try:
            bot.edit_message_text(format_stats_text(cid, per), cid, call.message.message_id, parse_mode="Markdown", reply_markup=get_stats_keyboard())
        except Exception:
            pass
        bot.answer_callback_query(call.id)
    elif call.data == "toggle_links":
        if not is_admin(cid, call.from_user.id):
            bot.answer_callback_query(call.id, "⛔ Только для админов!", show_alert=True)
            return
        r = get_chat_rules(cid)
        r["block_links"] = not r["block_links"]
        save_data()
        bot.edit_message_reply_markup(cid, call.message.message_id, reply_markup=get_settings_keyboard(cid))
        bot.answer_callback_query(call.id, "Обновлено!")
    elif call.data == "show_words":
        words = get_chat_rules(cid)["bad_words"]
        bot.answer_callback_query(call.id, f"Стоп-слова: {', '.join(words) if words else 'пусто'}", show_alert=True)

def check_violation(message):
    if is_admin(message.chat.id, message.from_user.id):
        return False
    rules = get_chat_rules(message.chat.id)
    txt = (message.text or message.caption or "").lower()
    violated, reason = False, ""
    if rules["block_links"]:
        if re.search(r'(https?://|t\.me/|www\.|@[a-zA-Z0-9_]{4,})', txt):
            violated, reason = True, "ссылки запрещены"
        for ent in (message.entities or []) + (message.caption_entities or []):
            if ent.type in ['url', 'text_link', 'mention']:
                violated, reason = True, "ссылки запрещены"
    if not violated:
        for bad in rules["bad_words"]:
            if bad in txt:
                violated, reason = True, "запрещённое слово"
                break
    if violated:
        try:
            bot.delete_message(message.chat.id, message.message_id)
            w = bot.send_message(message.chat.id, f"⚠️ {message.from_user.first_name}, удалено ({reason}).")
            Thread(target=lambda: (time.sleep(5), bot.delete_message(message.chat.id, w.message_id))).start()
            return True
        except Exception:
            pass
    return False

@bot.message_handler(content_types=['text', 'sticker', 'voice', 'video_note', 'photo', 'video'])
def handle_msgs(message):
    if message.chat.type not in ['group', 'supergroup'] or message.from_user.is_bot:
        return
    if check_violation(message):
        return
    k, u_id, name, today = str(message.chat.id), str(message.from_user.id), message.from_user.first_name, get_today()
    if k not in data["stats"]:
        data["stats"][k] = {}
    if u_id not in data["stats"][k]:
        data["stats"][k][u_id] = {"name": name, "text": 0, "stickers": 0, "voice": 0, "daily": {}}
    data["stats"][k][u_id]["name"] = name
    if today not in data["stats"][k][u_id]["daily"]:
        data["stats"][k][u_id]["daily"][today] = {"text": 0, "stickers": 0, "voice": 0}
    ctype = "stickers" if message.content_type == "sticker" else ("voice" if message.content_type in ["voice", "video_note"] else "text")
    data["stats"][k][u_id][ctype] += 1
    data["stats"][k][u_id]["daily"][today][ctype] += 1
    save_data()

keep_alive()
print("Бот v3.0 запущен!")
bot.infinity_polling()
