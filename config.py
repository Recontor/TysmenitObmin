import os
from dotenv import load_dotenv

# Завантажуємо змінні з файлу .env
load_dotenv()

# --- СЕКРЕТНІ КЛЮЧІ ---
# API Токен вашого бота (від @BotFather)
API_TOKEN = os.getenv("API_TOKEN")

# Пароль для входу в адмін-панель (/login ПАРОЛЬ)
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

# Ваш Telegram ID (можна дізнатися у @userinfobot)
# Перетворюємо на int для коректного порівняння в хендлерах
try:
    ADMIN_ID = int(os.getenv("ADMIN_ID", 0))
except ValueError:
    ADMIN_ID = 0

# --- НАЛАШТУВАННЯ БІЗНЕС-ЛОГІКИ ---
# Ліміти для автоматичного пропонування оптового курсу
LIMITS = {
    "DEFAULT": 1000,  # Для USD, EUR, GBP тощо
    "PLN": 4000      # Для польського злотого
}

# Шлях до файлу бази даних
DB_NAME = "currency.db"

# Налаштування веб-сервера (для моніторингу)
PORT = int(os.environ.get("PORT", 5000))