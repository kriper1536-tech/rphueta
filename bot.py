import sqlite3
import asyncio
import logging
import os
import random
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from thefuzz import process, fuzz

# --- КОНФИГУРАЦИЯ ---
TOKEN = '8487903541:AAF1jADHMzzTiRfePlVo0v6cMDPYqnrCDN4'
SUPER_ADMIN_ID = 792157306  # ЗАМЕНИ НА СВОЙ ID

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Словарь категорий
CATEGORIES = {
    "terms": "📖 RP Термины",
    "common": "📜 Общие правила",
    "gos": "🚓 Гос. структуры",
    "crime": "🔫 ОПГ / Мафии",
    "zz": "🌳 Зеленые зоны"
}

class States(StatesGroup):
    reg_nick = State()
    support = State()
    mailing = State()
    admin_reply = State() # Новое состояние для ответа на тикет

# --- БАЗА ДАННЫХ ---
def db_query(query, params=(), fetchone=False, fetchall=False, commit=False):
    with sqlite3.connect('rp_helper.db') as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        if commit: conn.commit()
        if fetchone: return cursor.fetchone()
        if fetchall: return cursor.fetchall()

def init_db():
    db_query('CREATE TABLE IF NOT EXISTS faq (id INTEGER PRIMARY KEY, server_id INTEGER, category TEXT, question TEXT, answer TEXT, likes INTEGER DEFAULT 0, dislikes INTEGER DEFAULT 0)', commit=True)
    db_query('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, nickname TEXT, server_id INTEGER)', commit=True)
    db_query('CREATE TABLE IF NOT EXISTS stats (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, date TIMESTAMP)', commit=True)
    db_query('CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)', commit=True)
    db_query('INSERT OR IGNORE INTO admins VALUES (?)', (SUPER_ADMIN_ID,), commit=True)
    # Новая таблица для тикетов
    db_query('CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, question TEXT, status TEXT DEFAULT "open")', commit=True)

async def is_admin(user_id):
    res = db_query('SELECT user_id FROM admins WHERE user_id = ?', (user_id,), fetchone=True)
    return res is not None

# --- КЛАВИАТУРЫ ---
def main_reply_kb():
    builder = ReplyKeyboardBuilder()
    builder.button(text="👤 Мой профиль")
    builder.button(text="🏠 Главное меню")
    builder.button(text="🆘 Поддержка")
    builder.adjust(2, 1)
    return builder.as_markup(resize_keyboard=True)

def categories_inline_kb():
    builder = InlineKeyboardBuilder()
    for callback_data, name in CATEGORIES.items():
        builder.button(text=name, callback_data=f"cat_{callback_data}")
    builder.adjust(1)
    return builder.as_markup()

def admin_panel_kb():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🎟 Тикеты (Вопросы)", callback_data="adm_tickets"))
    builder.row(types.InlineKeyboardButton(text="📢 Рассылка", callback_data="adm_mailing"))
    builder.row(types.InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats"))
    return builder.as_markup()

# ==========================================
# ОБРАБОТЧИКИ КОМАНД И КНОПОК МЕНЮ
# ==========================================

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    init_db()
    await state.clear()
    user = db_query('SELECT nickname FROM users WHERE user_id = ?', (message.from_user.id,), fetchone=True)
    if user:
        await message.answer(f"С возвращением, {user[0]}!", reply_markup=main_reply_kb())
        await show_main_menu(message, state)
    else:
        await message.answer("Добро пожаловать! Введите ваш Nick_Name для регистрации:")
        await state.set_state(States.reg_nick)


@dp.message(Command("admin"))
async def admin_cmd(message: types.Message):
    if await is_admin(message.from_user.id):
        await message.answer("🛠 <b>Панель администратора:</b>", reply_markup=admin_panel_kb(), parse_mode="HTML")
    else:
        await message.answer("У вас нет прав администратора.")


@dp.message(F.text == "🏠 Главное меню")
async def show_main_menu(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "📂 <b>Выберите интересующую категорию:</b>\n"
        "<i>Или просто напишите название термина в чат.</i>",
        reply_markup=categories_inline_kb(),
        parse_mode="HTML"
    )


@dp.message(F.text == "👤 Мой профиль")
async def profile_handler(message: types.Message):
    user = db_query('SELECT nickname FROM users WHERE user_id = ?', (message.from_user.id,), fetchone=True)
    if not user: return

    q_count = db_query('SELECT COUNT(*) FROM stats WHERE user_id = ?', (message.from_user.id,), fetchone=True)[0]
    is_adm = await is_admin(message.from_user.id)

    if is_adm:
        status = "👑 Администратор"
    elif q_count >= 50:
        status = "💎 Легенда"
    elif q_count >= 10:
        status = "🥉 Продвинутый"
    else:
        status = "🐣 Новичок"

    await message.answer(
        f"👤 <b>ПРОФИЛЬ</b>\n━━━━━━━━━━━━━━\n"
        f"📝 Ник: <code>{user[0]}</code>\n"
        f"📊 Статус: <b>{status}</b>\n"
        f"❓ Вопросов: <code>{q_count}</code>",
        parse_mode="HTML"
    )


@dp.message(F.text == "🆘 Поддержка")
async def support_handler(message: types.Message, state: FSMContext):
    await message.answer("Опишите ваш вопрос или проблему. Администрация увидит ваше сообщение и ответит вам:")
    await state.set_state(States.support)


# ==========================================
# ОБРАБОТЧИКИ СОСТОЯНИЙ (ТЕКСТА)
# ==========================================

@dp.message(States.reg_nick)
async def reg_process(message: types.Message, state: FSMContext):
    db_query('INSERT OR IGNORE INTO users VALUES (?, ?, 0)', (message.from_user.id, message.text), commit=True)
    await state.clear()
    await message.answer(f"Добро пожаловать, <b>{message.text}</b>!", reply_markup=main_reply_kb(), parse_mode="HTML")
    await show_main_menu(message, state)


# Юзер отправляет тикет
@dp.message(States.support)
async def process_support(message: types.Message, state: FSMContext):
    db_query('INSERT INTO tickets (user_id, question) VALUES (?, ?)', (message.from_user.id, message.text), commit=True)
    await state.clear()
    await message.answer("✅ Ваш вопрос успешно отправлен в поддержку! Ожидайте ответа.")

    # Оповещаем админов
    admins = db_query('SELECT user_id FROM admins', fetchall=True)
    for adm in admins:
        try:
            await bot.send_message(adm[0], "🔔 <b>Новый тикет!</b> Зайдите в /admin чтобы ответить.", parse_mode="HTML")
        except:
            pass


# Админ пишет ответ на тикет
@dp.message(States.admin_reply)
async def send_ticket_reply(message: types.Message, state: FSMContext):
    data = await state.get_data()
    t_id = data.get("ticket_id")
    user_id = data.get("ticket_user")

    # Отправляем ответ игроку
    try:
        await bot.send_message(user_id, f"🔔 <b>Ответ поддержки на ваш вопрос #{t_id}:</b>\n\n{message.text}",
                               parse_mode="HTML")
        await message.answer("✅ Ответ успешно отправлен пользователю!")
    except Exception as e:
        await message.answer("⚠️ Не удалось отправить сообщение. Возможно пользователь заблокировал бота.")

    # Закрываем тикет
    db_query("UPDATE tickets SET status = 'closed' WHERE id = ?", (t_id,), commit=True)
    await state.clear()


@dp.message(States.mailing)
async def adm_mailing_send(message: types.Message, state: FSMContext):
    users = db_query("SELECT user_id FROM users", fetchall=True)
    count = 0
    for user in users:
        try:
            await bot.send_message(user[0], f"📢 <b>ВАЖНОЕ ОБЪЯВЛЕНИЕ:</b>\n\n{message.text}", parse_mode="HTML")
            count += 1
            await asyncio.sleep(0.05)
        except:
            continue
    await state.clear()
    await message.answer(f"✅ Рассылка завершена! Получили: {count} чел.")


@dp.message(F.document, F.from_user.id == SUPER_ADMIN_ID)
async def merge_db_file(message: types.Message):
    if message.document.file_name == "rp_helper.db":
        temp_path = "temp_db.db"
        file = await bot.get_file(message.document.file_id)
        await bot.download_file(file.file_path, temp_path)
        try:
            with sqlite3.connect(temp_path) as incoming_conn:
                new_rules = incoming_conn.cursor().execute(
                    "SELECT server_id, category, question, answer FROM faq").fetchall()
            added = 0
            for rule in new_rules:
                exists = db_query("SELECT id FROM faq WHERE server_id = ? AND question = ?", (rule[0], rule[2]),
                                  fetchone=True)
                if not exists:
                    db_query("INSERT INTO faq (server_id, category, question, answer) VALUES (?, ?, ?, ?)", rule,
                             commit=True)
                    added += 1
            await message.answer(f"✅ Готово! Добавлено {added} новых правил.")
        except Exception as e:
            await message.answer(f"❌ Ошибка слияния: {e}")
        finally:
            if os.path.exists(temp_path): os.remove(temp_path)


# ==========================================
# ОБРАБОТЧИКИ INLINE КНОПОК
# ==========================================

# 1. Открытие списка тикетов
@dp.callback_query(F.data == "adm_tickets")
async def adm_tickets_list(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id): return
    await state.clear()

    open_tickets = db_query("SELECT id FROM tickets WHERE status = 'open'", fetchall=True)

    if not open_tickets:
        await callback.message.edit_text("🎉 Открытых тикетов нет! Все вопросы решены.", reply_markup=admin_panel_kb())
        return

    builder = InlineKeyboardBuilder()
    for t in open_tickets:
        builder.button(text=f"Тикет #{t[0]}", callback_data=f"ticket_view_{t[0]}")
    builder.button(text="🔙 Назад в меню", callback_data="adm_back")
    builder.adjust(2)  # Кнопки по 2 в ряд

    await callback.message.edit_text("🎟 <b>Список открытых тикетов:</b>", reply_markup=builder.as_markup(),
                                     parse_mode="HTML")


# 2. Просмотр конкретного тикета
@dp.callback_query(F.data.startswith("ticket_view_"))
async def view_ticket(callback: types.CallbackQuery, state: FSMContext):
    t_id = int(callback.data.split("_")[2])
    ticket = db_query("SELECT user_id, question FROM tickets WHERE id = ?", (t_id,), fetchone=True)

    if not ticket:
        await callback.answer("Тикет не найден или уже закрыт!", show_alert=True)
        return

    await state.update_data(ticket_id=t_id, ticket_user=ticket[0])
    await state.set_state(States.admin_reply)

    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена (Назад)", callback_data="adm_tickets")

    await callback.message.edit_text(
        f"🎟 <b>Тикет #{t_id}</b>\n"
        f"👤 От пользователя (ID): <code>{ticket[0]}</code>\n"
        f"❓ <b>Вопрос:</b>\n<i>{ticket[1]}</i>\n\n"
        f"✍️ <b>Напишите ваш ответ следующим сообщением:</b>",
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )


# 3. Возврат в админ меню
@dp.callback_query(F.data == "adm_back")
async def adm_back_btn(callback: types.CallbackQuery):
    await callback.message.edit_text("🛠 <b>Панель администратора:</b>", reply_markup=admin_panel_kb(),
                                     parse_mode="HTML")


@dp.callback_query(F.data.startswith("cat_"))
async def show_category_rules(callback: types.CallbackQuery):
    cat_key = callback.data.split("_")[1]
    cat_name = CATEGORIES.get(cat_key, "Правила")
    rules = db_query("SELECT question FROM faq WHERE category = ?", (cat_key,), fetchall=True)
    if not rules:
        await callback.answer("В этой категории пока нет правил.", show_alert=True)
        return
    text = f"🗂 <b>Категория: {cat_name}</b>\n\n"
    for r in rules: text += f"• {r[0].upper()}\n"
    text += "\n<i>Напишите название любого термина из списка выше, чтобы узнать подробности!</i>"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=categories_inline_kb())
    await callback.answer()


@dp.callback_query(F.data.startswith("rate_"))
async def process_rating(callback: types.CallbackQuery):
    action, r_id = callback.data.split("_")[1], callback.data.split("_")[2]
    col = "likes" if action == "like" else "dislikes"
    db_query(f'UPDATE faq SET {col} = {col} + 1 WHERE id = ?', (r_id,), commit=True)
    thanks = ["Ваш вклад в развитие проекта принят! ❤️", "Спасибо за отзыв! Это делает бота лучше. ✨",
              "Благодарим! Ваше мнение очень важно для нас. 🙏"]
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f"{random.choice(thanks)}\n\n<b>Жду ваш следующий вопрос!</b>", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_stats")
async def adm_stats(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id): return
    total_users = db_query("SELECT COUNT(*) FROM users", fetchone=True)[0]
    await callback.message.answer(f"📊 <b>ОТЧЕТ</b>\n👥 Юзеров в базе: {total_users}", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "adm_mailing")
async def adm_mailing_start(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id): return
    await callback.message.answer("Введите текст рассылки (сообщение получат все игроки):")
    await state.set_state(States.mailing)
    await callback.answer()


# ==========================================
# УМНЫЙ ПОИСК (ВСЕГДА В САМОМ КОНЦЕ!)
# ==========================================

@dp.message(F.text)
async def smart_search(message: types.Message, state: FSMContext):
    if await state.get_state(): return

    db_query('INSERT INTO stats (user_id, text, date) VALUES (?, ?, ?)',
             (message.from_user.id, message.text, datetime.now()), commit=True)
    query = message.text.lower().replace("что такое", "").replace("это", "").strip()

    rules = db_query('SELECT id, question, answer FROM faq', fetchall=True)
    if rules:
        qs = [r[1] for r in rules]
        match, score = process.extractOne(query, qs, scorer=fuzz.token_set_ratio)
        if score > 75:
            res = next(r for r in rules if r[1] == match)
            kb = InlineKeyboardBuilder()
            kb.button(text="👍 Понятно", callback_data=f"rate_like_{res[0]}")
            kb.button(text="👎 Непонятно", callback_data=f"rate_dis_{res[0]}")
            await message.answer(f"📖 <b>{res[1].upper()}</b>\n\n{res[2]}", parse_mode="HTML",
                                 reply_markup=kb.as_markup())
            return

    await message.answer("🔍 Ничего не найдено. Попробуйте выбрать категорию в <b>Главном меню</b>.", parse_mode="HTML")


# --- ЗАПУСК ---
async def main():
    init_db()
    print("Бот успешно запущен!")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())