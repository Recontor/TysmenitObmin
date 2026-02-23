import asyncio
import logging
import sys
import os
from aiohttp import web

from loader import bot, dp, BotStates
import database

import handlers
import admin_panel
import calculate

from aiogram import F
from aiogram.filters import Command

from middlewares import AntiSpamMiddleware, LoggingMiddleware

# Налаштування Middleware
dp.message.outer_middleware(LoggingMiddleware())
dp.message.middleware(AntiSpamMiddleware(limit=1.0))

# --- Налаштування логування ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# --- Веб-сервер для моніторингу ---
async def handle(request):
    return web.Response(text="Бот працює асинхронно!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 5000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Моніторинг запущено на порту {port}")

async def main():
    # 1. Ініціалізація бази даних
    await database.init_db()

    # 2. Запуск веб-сервера
    await start_web_server()

    # --- 3. РЕЄСТРАЦІЯ ХЕНДЛЕРІВ ---

    # Користувацька частина (handlers.py)
    dp.message.register(handlers.start_handler, Command("start"))
    
    # ВИПРАВЛЕНО: Текст кнопок тепер точно збігається з handlers.py
    dp.message.register(handlers.menu_handler, F.text.in_([
        "💱 Курси валют", 
        "🔄 Крос-курси", 
        "ℹ️ Допомога", 
        "📞 Контакти", 
        "🛠 Тех. підтримка", 
        "🏠 Меню"
    ]))
    
    # Навігація та Callback
    dp.callback_query.register(handlers.show_cross_rates_handler, F.data == "show_cross")
    dp.callback_query.register(handlers.back_to_main_handler, F.data == "back_to_main")
    dp.callback_query.register(handlers.currency_callback, F.data.startswith("currency_"))
    
    # Адмін-панель (admin_panel.py)
    dp.message.register(admin_panel.login_handler, Command("login"))
    dp.message.register(admin_panel.logout_handler, Command("logout"))
    dp.message.register(admin_panel.get_rate_handler, Command("getrate"))
    dp.message.register(admin_panel.set_rate_handler, Command("setrate"))
    dp.message.register(admin_panel.set_cross_rate_handler, Command("setcross")) 
    
    dp.callback_query.register(admin_panel.admin_callback, F.data.startswith("admin_"))
    dp.callback_query.register(admin_panel.admin_markup_start, F.data == "admin_markup")
    dp.callback_query.register(admin_panel.admin_markup_toggle, F.data.startswith("toggle_"))
    dp.callback_query.register(admin_panel.admin_markup_enter_value, F.data.in_(["apply_markup_now", "select_all_markup"]))
    dp.message.register(admin_panel.admin_markup_apply_handler, BotStates.waiting_for_markup_value)
    
    # Калькулятор та Заявки (calculate.py)
    dp.callback_query.register(calculate.calc_choice_handler, F.data.in_(["confirm_calc", "cancel_calc"]))
    dp.callback_query.register(calculate.operation_type_handler, F.data.startswith("op_"))
    dp.callback_query.register(calculate.opt_choice_callback, F.data.in_(["use_opt", "use_retail"]))
    dp.message.register(calculate.convert_handler, BotStates.waiting_for_amount)
    
    dp.callback_query.register(calculate.request_callback_handler, F.data == "leave_request")
    dp.message.register(calculate.contact_input_handler, BotStates.waiting_for_contact)

    # --- 4. ЗАПУСК БОТА ---
    try:
        logger.info("Бот успішно стартував!")
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    except Exception as e:
        logger.critical(f"Помилка при роботі: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот зупинений.")