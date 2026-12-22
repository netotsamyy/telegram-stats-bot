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
    return "Бот-модератор и аналитик работает 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()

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
        member = bot.get_chat_member(chat_id, user_id)
        return member.status in ['creator', 'administrator']
    except Exception:
        return False

def get_chat_rules(chat_id):
    chat_key = str(chat_id)
    if chat_key not in data["rules"]:
        data["rules"][chat_key] = {
            "block_links": False,
            "bad_words": []
        }
    return data["rules"][chat_key]

def get_settings_keyboard(chat_id):
    rules = get_chat_rules(chat_id)
    markup = types.InlineKeyboardMarkup()
    
    links_status = "🔴 ВКЛ (удалять)" if rules["block_links"] else "🟢 ВЫКЛ (разрешены)"
    btn_links = types.InlineKeyboardButton(f"Ссылки: {links_status}", callback_data="toggle_links")
    btn_words = types.InlineKeyboardButton(f"Стоп-слова ({len(rules['bad_words'])})", callback_data="show_words")
    
    markup.row(btn_links)
    markup.row(btn_words)
    return markup

@bot.message_handler(commands=['settings'])
def open_settings(message):
    if message.chat.type not in ['group', 'supergroup']:
        bot.reply_to(message, "Эта команда работает только в групповых чатах!")
        return
    if not is_admin(message.chat.id, message.from_user.id):
        bot.reply_to(message, "⛔ Настраивать правила могут только администраторы чата.")
        return

    text = (
        "⚙️ **Настройки модерации чата**\n\n"
        "Нажми на кнопку ниже, чтобы изменить правило.\n"
        "• Добавить стоп-слово: `/banword слово`\n"
        "• Удалить стоп-слово: `/unbanword слово`\n\n"
        "⚠️ *Не забудь выдать боту права админа на удаление сообщений!*"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=get_settings_keyboard(message.chat.id))

@bot.message_handler(commands=['banword'])
def add_bad_word(message):
    if message.chat.type not in ['group', 'supergroup'] or not is_admin(message.chat.id, message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "Напиши слово после команды. Пример: `/banword казино`", parse_mode="Markdown")
        return
    
    word = parts[1].strip().lower()
    rules = get_chat_rules(message.chat.id)
    if word not in rules["bad_words"]:
        rules["bad_words"].append(word)
        save_data()
        bot.reply_to(message, f"✅ Слово **«{word}»** добавлено в чёрный список.", parse_mode="Markdown")
    else:
        bot.reply_to(message, "Это слово уже есть в списке.")

@bot.message_handler(commands=['unbanword'])
def remove_bad_word(message):
    if message.chat.type not in ['group', 'supergroup'] or not is_admin(message.chat.id, message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "Напиши слово после команды. Пример: `/unbanword казино`", parse_mode="Markdown")
        return
    
    word = parts[1].strip().lower()
    rules = get_chat_rules(message.chat.id)
    if word in rules["bad_words"]:
        rules["bad_words"].remove(word)
        save_data()
        bot.reply_to(message, f"🗑 Слово **«{word}»** удалено из списка.", parse_mode="Markdown")

def get_stats_keyboard():
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("📅 За сегодня", callback_data="stats_today"),
        types.InlineKeyboardButton("🏆 За всё время", callback_data="stats_all")
    )
    return markup

def format_stats_text(chat_id, period="all"):
    chat_key = str(chat_id)
    if chat_key not in data["stats"]:
        return "В этом чате пока пусто. Напишите пару сообщений!"

    today = get_today()
    user_totals = []

    for user_id, u_data in data["stats"][chat_key].items():
        name = u_data["name"]
        source = u_data.get("daily", {}).get(today, {}) if period == "today" else u_data
        total = source.get("text", 0) + source.get("stickers", 0) + source.get("voice", 0)
        if total > 0:
            user_totals.append((name, total, source.get("stickers", 0), source.get("voice", 0)))

    if not user_totals:
        return "Сегодня в этом чате ещё никто не писал 😴"

    user_totals.sort(key=lambda x: x[1], reverse=True)
    title = "📅 **Топ активности за сегодня:**\n\n" if period == "today" else "🏆 **Топ активности за всё время:**\n\n"
    medals = ["🥇", "🥈", "🥉"]
    lines = [title]
    for idx, (name, total, stickers, voice) in enumerate(user_totals[:15], 1):
        prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
        lines.append(f"{prefix} **{name}** — {total} сообщ.")
    return "\n".join(lines)

@bot.message_handler(commands=['stats'])
def send_stats(message):
    text = format_stats_text(message.chat.id, period="all")
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=get_stats_keyboard())

@bot.message_handler(commands=['me'])
def send_my_stats(message):
    chat_key = str(message.chat.id)
    user_key = str(message.from_user.id)
    if chat_key not in data["stats"] or user_key not in data["stats"][chat_key]:
        bot.reply_to(message, "Я тебя ещё не запомнил. Напиши пару сообщений в чат!")
        return
    u = data["stats"][chat_key][user_key]
    total = u.get("text", 0) + u.get("stickers", 0) + u.get("voice", 0)
    bot.reply_to(message, f"👤 **{u['name']}** — всего сообщений: **{total}** (стикеров: {u.get('stickers', 0)}, голосовых: {u.get('voice', 0)})", parse_mode="Markdown")
    
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    chat_id = call.message.chat.id
    if call.data in ["stats_today", "stats_all"]:
        period = "today" if call.data == "stats_today" else "all"
        try:
            bot.edit_message_text(format_stats_text(chat_id, period), chat_id, call.message.message_id, parse_mode="Markdown", reply_markup=get_stats_keyboard())
        except Exception:
            pass
        bot.answer_callback_query(call.id)
    
    elif call.data == "toggle_links":
        if not is_admin(chat_id, call.from_user.id):
            bot.answer_callback_query(call.id, "⛔ Только для админов!", show_alert=True)
            return
        rules = get_chat_rules(chat_id)
        rules["block_links"] = not rules["block_links"]
        save_data()
        bot.edit_message_reply_markup(chat_id, call.message.message_id, reply_markup=get_settings_keyboard(chat_id))
        bot.answer_callback_query(call.id, "Настройка обновлена!")

    elif call.data == "show_words":
        if not is_admin(chat_id, call.from_user.id):
            bot.answer_callback_query(call.id, "⛔ Только для админов!", show_alert=True)
            return
        words = get_chat_rules(chat_id)["bad_words"]
        words_str = ", ".join(words) if words else "Список пуст"
        bot.answer_callback_query(call.id, f"Стоп-слова: {words_str}", show_alert=True)


def check_and_delete_violation(message):
    
    if is_admin(message.chat.id, message.from_user.id):
        return False

    rules = get_chat_rules(message.chat.id)
    text_to_check = (message.text or message.caption or "").lower()
    violated = False
    reason = ""

    if rules["block_links"]:
        if re.search(r'(https?://|t\.me/|www\.|@[a-zA-Z0-9_]{4,})', text_to_check):
            violated = True
            reason = "ссылки запрещены правилами чата"
       
        entities = (message.entities or []) + (message.caption_entities or [])
        for ent in entities:
            if ent.type in ['url', 'text_link', 'mention']:
                violated = True
                reason = "ссылки запрещены правилами чата"
                
    if not violated and rules["bad_words"]:
        for bad in rules["bad_words"]:
            if bad in text_to_check:
                violated = True
                reason = "использовано запрещённое слово"
                break

    if violated:
        try:
            bot.delete_message(message.chat.id, message.message_id)
            warn = bot.send_message(message.chat.id, f"⚠️ {message.from_user.first_name}, сообщение удалено ({reason}).")
            Thread(target=lambda: (time.sleep(5), bot.delete_message(message.chat.id, warn.message_id))).start()
            return True
        except Exception as e:
            print(f"Не удалось удалить сообщение (нет прав админа?): {e}")
    return False

@bot.message_handler(content_types=['text', 'sticker', 'voice', 'video_note', 'photo', 'video'])
def handle_group_messages(message):
    if message.chat.type not in ['group', 'supergroup'] or message.from_user.is_bot:
return
if check_and_delete_violation(message):
return
chat_key = str(message.chat.id)
user_key = str(message.from_user.id)
user_name = message.from_user.first_name
today = get_today()
if chat_key not in data["stats"]:
data["stats"][chat_key] = {}
if user_key not in data["stats"][chat_key]:
data["stats"][chat_key][user_key] = {"name": user_name, "text": 0, "stickers": 0, "voice": 0, "daily": {}}
data["stats"][chat_key][user_key]["name"] = user_name
if today not in data["stats"][chat_key][user_key]["daily"]:
data["stats"][chat_key][user_key]["daily"][today] = {"text": 0, "stickers": 0, "voice": 0}
if message.content_type == 'sticker':
data["stats"][chat_key][user_key]["stickers"] += 1
data["stats"][chat_key][user_key]["daily"][today]["stickers"] += 1
elif message.content_type in ['voice', 'video_note']:
data["stats"][chat_key][user_key]["voice"] += 1
data["stats"][chat_key][user_key]["daily"][today]["voice"] += 1
else:
data["stats"][chat_key][user_key]["text"] += 1
data["stats"][chat_key][user_key]["daily"][today]["text"] += 1
save_data()
keep_alive()
print("Бот v3.0 (Аналитик + Модератор) запущен!")
bot.infinity_polling()
