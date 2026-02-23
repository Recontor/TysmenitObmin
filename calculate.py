import logging
import asyncio
import random
from aiogram import types
from aiogram.fsm.context import FSMContext
import database
from loader import bot, BotStates, ADMIN_ID
import handlers

# --- ВИБІР ДІЇ (Розрахунок / Заявка) ---

async def calc_choice_handler(callback: types.CallbackQuery, state: FSMContext):
    """Вибір: почати розрахунок або скасувати"""
    try:
        if callback.data == "confirm_calc":
            data = await state.get_data()
            currency = data.get("chosen_currency")
            
            if not currency:
                await callback.answer("⚠️ Помилка: валюту не обрано. Спробуйте ще раз.", show_alert=True)
                return
            
            await callback.message.edit_text(
                f"🔄 **Операція з {currency}**\n\nБудь ласка, оберіть тип операції:",
                reply_markup=handlers.operation_type_buttons(),
                parse_mode="Markdown"
            )
        elif callback.data == "cancel_calc":
            await callback.message.delete()
            await callback.message.answer(
                "🏠 Повертаємось до головного меню. Чим ще можу допомогти?",
                reply_markup=handlers.main_menu
            )
        await callback.answer()
    except Exception as e:
        logging.error(f"calc_choice_handler error: {e}")

async def operation_type_handler(callback: types.CallbackQuery, state: FSMContext):
    """Уточнення дії для крос-курсів та звичайних валют"""
    try:
        op_type = callback.data.replace("op_", "")  # buy або sell
        await state.update_data(op_type=op_type)
        
        data = await state.get_data()
        pair = data.get("chosen_currency")
        
        await state.set_state(BotStates.waiting_for_amount)
        
        if "/" in pair:
            # Логіка для КРОС-КУРСІВ (наприклад EUR/USD)
            base_curr = pair.split("/")[0] # EUR
            quote_curr = pair.split("/")[1].split("(")[0].strip() # USD
            
            if op_type == "buy":
                action_text = f"яку суму **{base_curr}** ви хочете **отримати**, віддавши {quote_curr}"
            else:
                action_text = f"яку суму **{base_curr}** ви хочете **здати**, щоб отримати {quote_curr}"
        else:
            # Логіка для ЗВИЧАЙНИХ валют (до гривні)
            action_text = "яку суму валюти ви хочете " + ("**придбати**" if op_type == "buy" else "**здати**")
        
        await callback.message.edit_text(
            f"💰 **Введення суми ({pair})**\n\nВкажіть, {action_text}?\n"
            "_(Надішліть у відповідь лише число)_",
            parse_mode="Markdown"
        )
        await callback.answer()
    except Exception as e:
        logging.error(f"operation_type_handler error: {e}")
        
# --- ОСНОВНИЙ КАЛЬКУЛЯТОР ---

async def convert_handler(message: types.Message, state: FSMContext):
    """
    Обробка введеної суми, розрахунок результату 
    та вивід фінального чека для клієнта.
    """
    try:
        # Очищуємо текст від пробілів та замінюємо кому на крапку для float
        clean_text = message.text.replace(",", ".").replace(" ", "").strip()
        amount = float(clean_text)
        
        if amount <= 0:
            await message.answer("⚠️ Будь ласка, введіть суму більшу за нуль.")
            return

        data = await state.get_data()
        pair = data.get("chosen_currency")  # Наприклад: "USD" або "EUR/USD"
        op_type = data.get("op_type")       # "buy" або "sell"

        # --- 1. Отримання курсу та визначення валюти результату ---
        if "/" in pair:
            # Логіка для КРОС-КУРСІВ
            rates = await database.get_cross_rate_single(pair)
            if not rates:
                await message.answer("❌ Помилка: курс для цієї пари не знайдено.")
                return
            
            buy, sell = rates
            # Якщо клієнт КУПУЄ першу валюту пари, ми беремо курс продажу (sell)
            rate = sell if op_type == "buy" else buy
            
            # Визначаємо символ валюти, яку клієнт віддає/отримує (друга в парі)
            # Наприклад, в EUR/USD (2009+) результатом буде USD
            target_symbol = pair.split("/")[1].split("(")[0].strip()
            is_cross = True
        else:
            # Логіка для ЗВИЧАЙНИХ валют (до гривні)
            rates = await database.get_rate(pair)
            if not rates:
                await message.answer("❌ Помилка: не вдалося завантажити актуальний курс гривні.")
                return
                
            buy_r, sell_r, buy_o, sell_o = rates
            # Клієнт купує по курсу продажу обмінника (sell_r)
            rate = sell_r if op_type == "buy" else buy_r
            target_symbol = "UAH"
            is_cross = False

        # --- 2. Перевірка на ОПТ (тільки для звичайних валют) ---
        limit = 1000 if pair == "PLN" else 400
        if not is_cross and amount >= limit and rates[2] and rates[3]:
            # Якщо сума оптова, пропонуємо вибір через callback
            await state.update_data(temp_amount=amount) 
            kb = types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(text="✅ Так, оптовий (від 50$)", callback_data="use_opt")],
                [types.InlineKeyboardButton(text="❌ Ні, роздрібний (дрібні)", callback_data="use_retail")]
            ])
            await message.answer(
                f"📈 **Виявлено оптову суму!**\n\n"
                f"Для суми `{amount} {pair}` доступний вигідніший курс.\n"
                f"Застосувати ОПТ? (Діє для купюр номіналом 50 та 100)",
                reply_markup=kb,
                parse_mode="Markdown"
            )
            return 

        # --- 3. Розрахунок та вивід результату ---
        result = amount * rate
        await state.update_data(current_rate=rate, amount=amount)

        # Формуємо зрозумілі назви дій
        if op_type == "buy":
            action_name = "Ваша купівля (отримуєте)"
        else:
            action_name = "Ваша здача (віддаєте)"

        text = (
            f"✅ **Розрахунок завершено!**\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💵 Валюта: **{pair}**\n"
            f"➡️ Операція: {action_name}\n"
            f"📊 Курс обміну: `{rate:.4f}`\n"
            f"💰 Кількість: `{amount} {pair.split('/')[0]}`\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🟰 **Разом: {result:.2f} {target_symbol}**\n\n"
            f"💡 _Курс актуальний на даний момент. Бажаєте забронювати суму?_"
        )
        
        await message.answer(
            text, 
            reply_markup=handlers.calculation_choice_buttons(), 
            parse_mode="Markdown"
        )

    except ValueError:
        await message.answer("🔢 **Помилка введення!**\nБудь ласка, введіть тільки число (наприклад: `1000`).", parse_mode="Markdown")
    except Exception as e:
        logging.error(f"convert_handler error: {e}")
        await message.answer("❌ Сталася помилка при розрахунку. Спробуйте ще раз.")
        
# --- ВИБІР ОПТ / РОЗДРІБ --- 

async def opt_choice_callback(callback: types.CallbackQuery, state: FSMContext):
    """Фінальний розрахунок після вибору ОПТ/Роздріб"""
    try:
        data = await state.get_data()
        amount = data.get("temp_amount")
        currency = data.get("chosen_currency")
        op_type = data.get("op_type")
        
        rates = await database.get_rate(currency)
        buy_r, sell_r, buy_o, sell_o = rates
        
        if callback.data == "use_opt":
            rate = buy_o if op_type == "buy" else sell_o
            text_type = "ОПТОВИЙ 💎"
        else:
            rate = buy_r if op_type == "buy" else sell_r
            text_type = "роздрібний 🏢"

        await state.update_data(current_rate=rate, amount=amount)
        result = amount * rate
        action_name = "Купівля" if op_type == "buy" else "Продаж"
        
        await callback.message.edit_text(
            f"✅ **Результат розраховано!**\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👉 {action_name}: `{amount} {currency}`\n"
            f"📊 Курс: `{rate:.4f}` ({text_type})\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 **Разом до виплати: {result:.2f} UAH**\n\n"
            f"Натисніть кнопку нижче, щоб забронювати цю суму.",
            reply_markup=handlers.calculation_choice_buttons(),
            parse_mode="Markdown"
        )
        await callback.answer()
    except Exception as e:
        logging.error(f"opt_choice_callback error: {e}")

# --- ЗАЯВКИ / КОНТАКТИ --- 

async def request_callback_handler(callback: types.CallbackQuery, state: FSMContext):
    """Початок збору контактів"""
    data = await state.get_data()
    amount = data.get("amount") or data.get("temp_amount")
    
    if not amount:
        await callback.answer("⚠️ Спочатку проведіть розрахунок суми!", show_alert=True)
        return

    await state.set_state(BotStates.waiting_for_contact)
    kb = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="📱 Надіслати номер", request_contact=True)],
            [types.KeyboardButton(text="🏠 Скасувати")]
        ],
        resize_keyboard=True, one_time_keyboard=True
    )
    
    await callback.message.answer(
        "📝 **Оформлення бронювання**\n\nДля завершення заявки нам потрібен ваш номер телефону. Натисніть кнопку нижче або введіть номер вручну:",
        reply_markup=kb, parse_mode="Markdown"
    )
    await callback.answer()

async def contact_input_handler(message: types.Message, state: FSMContext):
    """Фінальне збереження з генерацією коду"""
    try:
        if message.text == "🏠 Скасувати":
            await state.clear()
            await message.answer("🏠 Дія скасована. Повертаємось у меню.", reply_markup=handlers.main_menu)
            return

        data = await state.get_data()
        contact = message.contact.phone_number if message.contact else message.text
        order_code = str(random.randint(100000, 999999))
        
        currency = data.get("chosen_currency", "Невідомо")
        op_type = "Купівля" if data.get("op_type") == "buy" else "Продаж"
        amount = data.get("amount") or data.get("temp_amount", 0)
        rate = data.get("current_rate", 0)
        total_uah = amount * rate

        # Зберігаємо в БД
        await database.save_exchange_request(
            user_id=message.from_user.id,
            username=message.from_user.username or "Приховано",
            contact=contact,
            currency=f"{op_type} {amount} {currency}",
            order_code=order_code
        )
        
        # Сповіщення адміна
        admin_text = (
            f"🔔 **НОВА ЗАЯВКА #{order_code}**\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 Клієнт: @{message.from_user.username or 'немає'}\n"
            f"📞 Контакт: `{contact}`\n"
            f"👉 {op_type} {amount} {currency}\n"
            f"📈 Курс: {rate:.4f}\n"
            f"💰 Сума: {total_uah:.2f} UAH"
        )
        await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")

        # Відповідь користувачу
        await message.answer(
            f"🎉 **Заявку успішно створено!**\n\n"
            f"🔢 Ваш номер бронювання: **{order_code}**\n"
            f"💵 Сума до виплати: **{total_uah:.2f} UAH**\n\n"
            f"📍 Повідомте цей номер менеджеру у відділенні для отримання валюти за вказаним курсом.\n"
            f"Дякуємо, що обрали нас!",
            reply_markup=handlers.main_menu, 
            parse_mode="Markdown"
        )
        await state.clear()
    except Exception as e:
        logging.error(f"contact_input_handler error: {e}")
        await message.answer("❌ Сталася внутрішня помилка. Будь ласка, спробуйте пізніше або зателефонуйте нам.")