import logging
import random
from aiogram import types, F
from aiogram.fsm.context import FSMContext
import database
from loader import bot, BotStates

# --- Текстові блоки ---

# Повна версія для старту та допомоги
FULL_NOTICE = (
    "⚠️ **Офіційні умови сервісу:**\n\n"
    "1️⃣ **Динамічність курсу:** Курси валют можуть змінюватися протягом дня залежно від ринку. "
    "Актуальним є курс на момент здійснення операції в касі. Адміністрація залишає за собою право "
    "коригувати курс у заявці при значних ринкових коливаннях.\n\n"
    "2️⃣ **Номінали банкнот:** Купюри номіналом **1, 2, 5, 10, 20** завжди розраховуються за **роздрібним курсом**(не стосується GBP).\n\n"
    "3️⃣ **Стан та вигляд банкнот:** Купюри з пошкодженнями, штампами, сторонніми написами, проколами, плямами "
    "або у «неходовому» (зношеному) стані можуть бути **не прийняті** до обміну або прийняті з нарахуванням "
    "додаткової комісії (інкасо)"
)

# Скорочена версія для робочих процесів
SHORT_NOTICE = (
    "ℹ️ _Курс динамічний (фіксується в касі). Дрібні номінали (1-20) — роздріб. "
    "Пошкоджені купюри можуть бути не прийняті._"
)

# --- Головні клавіатури (Reply) ---
main_menu = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="💱 Курси валют"), types.KeyboardButton(text="🔄 Крос-курси")],
        [types.KeyboardButton(text="📞 Контакти"), types.KeyboardButton(text="ℹ️ Допомога")],
        [types.KeyboardButton(text="🏠 Меню")]
    ],
    resize_keyboard=True,
    input_field_placeholder="Оберіть розділ меню..."
)

# --- Inline клавіатури ---
def currency_buttons() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [
            types.InlineKeyboardButton(text="💵 USD (Новий)", callback_data="currency_USD"),
            types.InlineKeyboardButton(text="🇺🇸 USD (Старий)", callback_data="currency_USDW")
        ],
        [
            types.InlineKeyboardButton(text="🇪🇺 EUR (Євро)", callback_data="currency_EUR"),
            types.InlineKeyboardButton(text="🇵🇱 PLN (Злотий)", callback_data="currency_PLN")
        ],
        [
            types.InlineKeyboardButton(text="🇬🇧 GBP (Фунт)", callback_data="currency_GBP"),
            types.InlineKeyboardButton(text="🇨🇦 CAD (Канада)", callback_data="currency_CAD")
        ],
        [
            types.InlineKeyboardButton(text="🇨🇿 CZK (Крона)", callback_data="currency_CZK"),
            types.InlineKeyboardButton(text="🇸🇪 SEK (Швеція)", callback_data="currency_SEK")
        ],
        [
            types.InlineKeyboardButton(text="🇨🇭 CHF (Франк)", callback_data="currency_CHF")
        ],
        [types.InlineKeyboardButton(text="📊 Прямий обмін (Крос-курси)", callback_data="show_cross")],
    ])

def calculation_choice_buttons() -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🧮 Розрахувати суму", callback_data="confirm_calc")],
        [types.InlineKeyboardButton(text="📝 Забронювати курс (Заявка)", callback_data="leave_request")],
        [types.InlineKeyboardButton(text="🏠 В головне меню", callback_data="back_to_main")]
    ])

# --- Обробники повідомлень (Handlers) ---

async def start_handler(event: types.Message | types.CallbackQuery, state: FSMContext):
    """Вітання + ПОВНИЙ дисклеймер"""
    await state.clear()
    text = (
        "👋 **Вітаємо у нашому сервісі обміну!**\n\n"
        f"{FULL_NOTICE}\n\n"
        "📍 **Що ви можете зробити:**\n"
        "• Дізнатися актуальні курси\n"
        "• Розрахувати суму обміну\n"
        "• Забронювати курс\n\n"
        "Оберіть потрібний розділ нижче 👇"
    )

    if isinstance(event, types.Message):
        await event.answer(text, reply_markup=main_menu, parse_mode="Markdown")
    else:
        try:
            await event.message.edit_text(text, reply_markup=main_menu, parse_mode="Markdown")
        except:
            await event.message.answer(text, reply_markup=main_menu, parse_mode="Markdown")
        await event.answer()

async def menu_handler(message: types.Message, state: FSMContext):
    text = message.text
    
    if text == "💱 Курси валют":
        await message.answer(
            "💰 **Оберіть валюту:**\n" + SHORT_NOTICE, 
            reply_markup=currency_buttons(), 
            parse_mode="Markdown"
        )
    
    elif text == "🔄 Крос-курси":
        await show_cross_rates_handler(message)

    elif text == "ℹ️ Допомога":
        await message.answer(
            "📖 **Допомога та правила:**\n\n"
            "1️⃣ **Курси:** Оберіть валюту для перегляду ціни.\n"
            "2️⃣ **Калькулятор:** Розрахунок фінальної суми.\n"
            "3️⃣ **Бронювання:** Створення заявки для менеджера.\n\n"
            f"{FULL_NOTICE}\n\n"
            "💎 **ОПТОВИЙ КУРС** діє при обміні від:\n"
            "• `400` USD / EUR / GBP  \n`1000` PLN",
            parse_mode="Markdown"
        )
    
    elif text == "📞 Контакти":
        await message.answer(
            "📲 **Наші контакти:**\n\n"
            "📞 Київстар: `+380 96 782 4474`\n"
            "📞 Vodafone: `+380 95 454 0922`\n\n"
            "📍 **Адреса:** м. Тисмениця, вул. Галицька 6",
            parse_mode="Markdown"
        )
    
    elif text == "🏠 Меню":
        await start_handler(message, state)
    
    else:
        await message.answer("⚠️ Використовуйте кнопки меню.", reply_markup=main_menu)

async def currency_callback(callback: types.CallbackQuery, state: FSMContext):
    """Вибір валюти + СКОРОЧЕНИЙ дисклеймер"""
    currency = callback.data.replace("currency_", "")
    
    if "/" in currency:
        rates = await database.get_cross_rate_single(currency)
    else:
        rates = await database.get_rate(currency)

    if not rates:
        await callback.answer("❌ Курс тимчасово недоступний.", show_alert=True)
        return

    await state.update_data(chosen_currency=currency)

    if "/" in currency:
        buy, sell = rates[0], rates[1]
        content = (
            f"📊 **Крос-курс {currency}:**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🟢 Купівля: `{buy:.4f}`\n"
            f"🔴 Продаж: `{sell:.4f}`\n"
        )
    else:
        buy, sell, buy_opt, sell_opt = rates
        content = (
            f"💰 **Курс {currency} до гривні:**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 **Роздріб:**\n"
            f"🟢 Купівля: `{buy:.2f}`\n"
            f"🔴 Продаж: `{sell:.2f}`\n\n"
        )
        if buy_opt:
            content += (
                f"💎 **ОПТ (від 400+):**\n"
                f"🟢 Купівля: `{buy_opt:.2f}`\n"
                f"🔴 Продаж: `{sell_opt:.2f}`\n\n"
            )

    full_text = content + "━━━━━━━━━━━━━━━━━━━━\n" + SHORT_NOTICE

    await callback.message.edit_text(full_text, reply_markup=calculation_choice_buttons(), parse_mode="Markdown")
    await callback.answer()

async def show_cross_rates_handler(event: types.CallbackQuery | types.Message):
    rates = await database.get_cross_rates()
    
    if not rates:
        text = "⚠️ Крос-курси оновлюються..."
        if isinstance(event, types.CallbackQuery): await event.answer(text, show_alert=True)
        else: await event.answer(text)
        return

    text = (
        "📊 **Прямий обмін (Крос-курси)**\n"
        "━━━━━━━━━━━━━━━\n"
        "🔍 `Пара` | `Купівля` | `Продаж` \n"
        "━━━━━━━━━━━━━━━\n"
    )
    
    buttons = []
    for pair, buy, sell in rates:
        text += f"🔹 **{pair}** | `{buy:.3f}` | `{sell:.3f}`\n"
        buttons.append([types.InlineKeyboardButton(text=f"🔄 Обміняти {pair}", callback_data=f"currency_{pair}")])
    
    text += "━━━━━━━━━━━━━━━\n" + SHORT_NOTICE
    buttons.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")])
    
    kb = types.InlineKeyboardMarkup(inline_keyboard=buttons)
    
    if isinstance(event, types.CallbackQuery):
        try: await event.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
        except: pass
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb, parse_mode="Markdown")

async def back_to_main_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "💰 **Оберіть валюту:**\n" + SHORT_NOTICE, 
        reply_markup=currency_buttons(), 
        parse_mode="Markdown"
    )
    await callback.answer()