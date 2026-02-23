import asyncio
import logging
import random
from aiogram import types
from aiogram.fsm.context import FSMContext
import database
from loader import bot, BotStates, ADMIN_ID
from config import ADMIN_PASSWORD
import handlers

# --- КЛАВІАТУРИ АДМІНІСТРАТОРА ---

def get_admin_kb():
    """Головне меню адмін-панелі"""
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"),
         types.InlineKeyboardButton(text="📩 Заявки", callback_data="admin_requests")],
        [types.InlineKeyboardButton(text="🔒 Вихід", callback_data="admin_logout")]
    ])

def markup_selector_kb(selected):
    """Клавіатура вибору валют для націнки з галочками ✅/❌"""
    all_currencies = ["USD", "USDW", "EUR", "PLN", "GBP", "CAD", "CZK", "SEK", "CHF"]
    buttons = []
    for i in range(0, len(all_currencies), 2):
        row = []
        for c in all_currencies[i:i+2]:
            mark = "✅" if c in selected else "❌"
            row.append(types.InlineKeyboardButton(text=f"{mark} {c}", callback_data=f"toggle_{c}"))
        buttons.append(row)
    
    buttons.append([types.InlineKeyboardButton(text="💎 ЗАСТОСУВАТИ ДО ВСІХ", callback_data="select_all_markup")])
    if selected:
        buttons.append([types.InlineKeyboardButton(text="🚀 Ввести значення", callback_data="apply_markup_now")])
    buttons.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_home")])
    return types.InlineKeyboardMarkup(inline_keyboard=buttons)

# --- ОБРОБНИКИ ВХОДУ ТА НАВІГАЦІЇ ---

async def login_handler(message: types.Message, state: FSMContext):
    """Вхід в адмін-панель"""
    if message.from_user.id != ADMIN_ID:
        return

    try:
        parts = message.text.split()
        if len(parts) < 2:
            await message.answer("❌ Використовуйте: `/login ПАРОЛЬ`", parse_mode="Markdown")
            return
            
        password_input = parts[1]
        if password_input == ADMIN_PASSWORD:
            await state.set_state(BotStates.admin_active)
            await message.answer(
                "⚙️ **Вітаємо в панелі керування!**\nОберіть потрібний інструмент:",
                reply_markup=get_admin_kb(),
                parse_mode="Markdown"
            )
        else:
            await message.answer("❌ Невірний пароль.")
    except Exception as e:
        logging.error(f"Login error: {e}")

async def admin_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обробка основних кнопок адмін-панелі"""
    if callback.from_user.id != ADMIN_ID:
        return await callback.answer("Доступ заборонено", show_alert=True)

    action = callback.data.replace("admin_", "")
    
    if action == "home":
        await callback.message.edit_text("⚙️ **Панель керування:**", reply_markup=get_admin_kb(), parse_mode="Markdown")
    
    elif action == "stats":
        users, top, reqs = await database.get_extended_stats()
        text = (
            f"📊 **Статистика бота:**\n\n"
            f"👥 Всього користувачів: `{users}`\n"
            f"📝 Заявок за 24г: `{reqs}`\n\n"
            f"🔥 **Популярні валюти (сьогодні):**\n"
        )
        for curr, count in top:
            text += f"• {curr}: {count} запитів\n"
        
        kb = types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_home")]]
        )
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")

    elif action == "requests":
        # Отримуємо 5 останніх заявок
        reqs = await database.get_recent_requests(5)
        text = "📩 **Останні 5 заявок:**\n\n"
        
        if not reqs:
            text += "Заявок поки немає."
        else:
            for r in reqs:
                # r[0]=username, r[1]=contact, r[2]=details, r[3]=timestamp, r[4]=order_code
                order_id = r[4] if len(r) > 4 else "---"
                text += (
                    f"🆔 **Замовлення: #{order_id}**\n"
                    f"👤 Клієнт: @{r[0]}\n"
                    f"📞 Контакт: `{r[1]}`\n"
                    f"💰 Деталі: {r[2]}\n"
                    f"🕒 Час: {r[3]}\n"
                    f"━━━━━━━━━━━━━━━\n"
                )
        
        kb = types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_home")]]
        )
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")

    elif action == "logout":
        await state.clear()
        await callback.message.edit_text("🔒 Режим адміністратора вимкнено.")

    await callback.answer()

# --- НАЦІНКА КУРСУ (Markup) ---

async def admin_markup_start(callback: types.CallbackQuery, state: FSMContext):
    """Початок процесу масової зміни курсів"""
    await state.update_data(selected_currencies=[])
    await callback.message.edit_text(
        "💱 **Оберіть валюти для зміни курсу:**",
        reply_markup=markup_selector_kb([]),
        parse_mode="Markdown"
    )

async def admin_markup_toggle(callback: types.CallbackQuery, state: FSMContext):
    """Перемикання вибору валюти"""
    currency = callback.data.replace("toggle_", "")
    data = await state.get_data()
    selected = data.get("selected_currencies", [])
    
    if currency in selected:
        selected.remove(currency)
    else:
        selected.append(currency)
    
    await state.update_data(selected_currencies=selected)
    await callback.message.edit_reply_markup(reply_markup=markup_selector_kb(selected))
    await callback.answer()

async def admin_markup_enter_value(callback: types.CallbackQuery, state: FSMContext):
    """Запит значення націнки"""
    if callback.data == "select_all_markup":
        await state.update_data(selected_currencies=[]) 
    
    await state.set_state(BotStates.waiting_for_markup_value)
    await callback.message.answer(
        "📈 **Введіть суму зміни курсу**\n(напр. `0.15` або `-0.10`):",
        parse_mode="Markdown"
    )
    await callback.answer()

async def admin_markup_apply_handler(message: types.Message, state: FSMContext):
    """Фіксація змін у базі даних"""
    try:
        value = float(message.text.replace(",", "."))
        data = await state.get_data()
        selected = data.get("selected_currencies")
        
        await database.apply_markup(value, selected if selected else None)
        
        target = "всіх валют" if not selected else ", ".join(selected)
        await message.answer(f"✅ Успішно! До курсу **{target}** додано `{value}`")
        await state.set_state(BotStates.admin_active)
    except ValueError:
        await message.answer("🔢 Помилка! Введіть число (наприклад: 0.10)")

# --- СИСТЕМНІ КОМАНДИ ---

async def set_rate_handler(message: types.Message):
    """Ручне оновлення курсу: /setrate USD 41.2 41.5 41.3 41.4"""
    if message.from_user.id != ADMIN_ID: return
    try:
        p = message.text.split()
        if len(p) < 4: raise ValueError
        await database.set_rate(p[1], float(p[2]), float(p[3]), 
                                float(p[4]) if len(p)>4 else None, 
                                float(p[5]) if len(p)>5 else None)
        await message.answer(f"✅ Курс {p[1].upper()} оновлено!")
    except:
        await message.answer("❌ Формат: `/setrate ВАЛЮТА КУП ПРОД [КУП_ОПТ ПРОД_ОПТ]`")

# admin_panel.py

async def set_cross_rate_handler(message: types.Message):
    """
    Формат: /setcross EUR/USD(2009+) 1.08 1.09
    Або: /setcross EUR/USD(2001-2006) 1.05 1.07
    """
    if message.from_user.id != ADMIN_ID: return
    
    try:
        parts = message.text.split()
        if len(parts) < 4:
            raise ValueError
            
        pair_name = parts[1].upper() # Наприклад: EUR/USD(2009+)
        buy = float(parts[2])
        sell = float(parts[3])
        
        await database.set_cross_rate(pair_name, buy, sell)
        await message.answer(f"✅ Крос-курс **{pair_name}** встановлено:\n📈 Купівля: {buy}\n📉 Продаж: {sell}", parse_mode="Markdown")
    except Exception as e:
        await message.answer("❌ **Помилка!**\nФормат: `/setcross ПАРА(РІК) КУП ПРОД`\nПриклад: `/setcross EUR/USD(2009+) 1.082 1.092`", parse_mode="Markdown")
async def get_rate_handler(message: types.Message):
    """Перевірка курсу: /getrate USD"""
    if message.from_user.id != ADMIN_ID: return
    try:
        currency = message.text.split()[-1].upper()
        rates = await database.get_rate(currency)
        if rates:
            await message.answer(f"📌 {currency}:\nРоздріб: {rates[0]} / {rates[1]}\nОПТ: {rates[2]} / {rates[3]}")
        else:
            await message.answer("❌ Не знайдено.")
    except:
        await message.answer("❌ Формат: `/getrate USD`")

async def logout_handler(message: types.Message, state: FSMContext):
    """Команда виходу"""
    if message.from_user.id == ADMIN_ID:
        await state.clear()
        await message.answer("🔒 Вихід виконано.")