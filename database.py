import aiosqlite
import logging
from datetime import datetime

DB_PATH = "currency.db"

async def init_db():
    """Ініціалізація бази даних та створення всіх таблиць (Асинхронно)"""
    async with aiosqlite.connect(DB_PATH) as db:
        # 1. Таблиця курсів
        await db.execute("""
            CREATE TABLE IF NOT EXISTS rates (
                currency TEXT PRIMARY KEY,
                buy REAL,
                sell REAL,
                buy_opt REAL,
                sell_opt REAL
            )
        """)
        
        # 2. Таблиця користувачів
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                joined_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 3. Таблиця логів активності + Індекс
        await db.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT,
                currency TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_logs_timestamp ON logs(timestamp)")
        
        # 5. Архів заявок на обмін (Додано order_code)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS exchange_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                contact TEXT,
                currency TEXT,
                order_code TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 6. Таблиця крос-курсів
        await db.execute("""
            CREATE TABLE IF NOT EXISTS cross_rates (
                pair TEXT PRIMARY KEY, -- Наприклад, 'EUR/USD'
                buy REAL,
                sell REAL
            )
        """)
        
        # --- МІГРАЦІЇ (Додавання колонок у старі бази) ---
        
        # Перевірка для rates (ОПТ)
        async with db.execute("PRAGMA table_info(rates)") as cursor:
            columns = [row[1] for row in await cursor.fetchall()]
            if "buy_opt" not in columns:
                await db.execute("ALTER TABLE rates ADD COLUMN buy_opt REAL")
            if "sell_opt" not in columns:
                await db.execute("ALTER TABLE rates ADD COLUMN sell_opt REAL")
        
        # Перевірка для exchange_requests (Код замовлення)
        async with db.execute("PRAGMA table_info(exchange_requests)") as cursor:
            columns = [row[1] for row in await cursor.fetchall()]
            if "order_code" not in columns:
                await db.execute("ALTER TABLE exchange_requests ADD COLUMN order_code TEXT")
            
        await db.commit()

# --- КЕРУВАННЯ КУРСАМИ ---

async def set_rate(currency: str, buy: float, sell: float, buy_opt: float = None, sell_opt: float = None):
    """Оновлює або додає курс валюти"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO rates (currency, buy, sell, buy_opt, sell_opt) 
            VALUES (?, ?, ?, ?, ?)
        """, (currency.upper(), buy, sell, buy_opt, sell_opt))
        await db.commit()

async def get_rate(currency: str):
    """Повертає дані про курс валюти"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT buy, sell, buy_opt, sell_opt FROM rates WHERE currency = ?", 
            (currency.upper(),)
        ) as cursor:
            return await cursor.fetchone()

async def apply_markup(markup: float, currencies: list = None):
    """Додає або віднімає суму від вибраних курсів"""
    async with aiosqlite.connect(DB_PATH) as db:
        if currencies:
            for curr in currencies:
                await db.execute("""
                    UPDATE rates SET 
                    buy = buy + ?, sell = sell + ?, 
                    buy_opt = CASE WHEN buy_opt IS NOT NULL THEN buy_opt + ? ELSE NULL END,
                    sell_opt = CASE WHEN sell_opt IS NOT NULL THEN sell_opt + ? ELSE NULL END
                    WHERE currency = ?
                """, (markup, markup, markup, markup, curr.upper()))
        else:
            await db.execute("""
                UPDATE rates SET 
                buy = buy + ?, sell = sell + ?, 
                buy_opt = CASE WHEN buy_opt IS NOT NULL THEN buy_opt + ? ELSE NULL END,
                sell_opt = CASE WHEN sell_opt IS NOT NULL THEN sell_opt + ? ELSE NULL END
            """, (markup, markup, markup, markup))
        await db.commit()

# --- КРОС-КУРСИ (Оновлена версія з підтримкою років) ---

async def get_cross_rates():
    """Повертає всі доступні крос-курси (напр. EUR/USD (2009+))"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT pair, buy, sell FROM cross_rates") as cursor:
            # Повертає список кортежів [('EUR/USD (2009+)', 1.082, 1.092), ...]
            return await cursor.fetchall()

async def get_cross_rate_single(pair: str):
    """Повертає курс конкретної пари за точною назвою"""
    async with aiosqlite.connect(DB_PATH) as db:
        # Ми прибираємо .upper() для pair, щоб ви могли шукати саме "EUR/USD (2009+)"
        async with db.execute(
            "SELECT buy, sell FROM cross_rates WHERE pair = ?", 
            (pair,) 
        ) as cursor:
            return await cursor.fetchone()

async def set_cross_rate(pair, buy, sell):
    """
    Встановлює або оновлює крос-курс.
    Назва pair може містити рік, наприклад: 'EUR/USD (2001-2006)'
    """
    async with aiosqlite.connect(DB_PATH) as db:
        # INSERT OR REPLACE автоматично оновить курс, якщо назва пари вже існує
        await db.execute(
            "INSERT OR REPLACE INTO cross_rates (pair, buy, sell) VALUES (?, ?, ?)", 
            (pair, buy, sell)
        )
        await db.commit()
        
# --- БЛОКНОТ АДМІНА ---

async def get_note():
    """Отримує текст поточної нотатки"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT content FROM admin_notes WHERE id = 1") as cursor:
            result = await cursor.fetchone()
            return result[0] if result else "Порожньо"

async def update_note(text: str):
    """Оновлює текст нотатки"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE admin_notes SET content = ?, updated_at = ? WHERE id = 1", 
            (text, datetime.now())
        )
        await db.commit()

# --- ЗАЯВКИ ТА СТАТИСТИКА ---

async def save_exchange_request(user_id, username, contact, currency, order_code):
    """Зберігає контакт клієнта, вибір валюти та 6-значний код замовлення"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO exchange_requests (user_id, username, contact, currency, order_code)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, username, contact, currency, order_code))
        await db.commit()

async def get_recent_requests(limit=5):
    """Отримує список останніх заявок"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT username, contact, currency, timestamp, order_code 
            FROM exchange_requests 
            ORDER BY id DESC LIMIT ?
        """, (limit,)) as cursor:
            return await cursor.fetchall()

async def get_extended_stats():
    """Збирає глибоку аналітику для адміна"""
    async with aiosqlite.connect(DB_PATH) as db:
        # Всього користувачів
        async with db.execute("SELECT COUNT(*) FROM users") as c:
            total_users = (await c.fetchone())[0]
        
        # ТОП-3 популярні валюти за сьогодні
        async with db.execute("""
            SELECT currency, COUNT(*) as count FROM logs 
            WHERE action LIKE 'view_%' AND timestamp >= date('now')
            GROUP BY currency ORDER BY count DESC LIMIT 3
        """) as c:
            top_currencies = await c.fetchall()
        
        # Заявки за 24 години
        async with db.execute(
            "SELECT COUNT(*) FROM exchange_requests WHERE timestamp >= date('now')"
        ) as c:
            req_today = (await c.fetchone())[0]
        
        return total_users, top_currencies, req_today

# --- РОБОТА З КОРИСТУВАЧАМИ ---

async def log_action(user_id, action, currency=None, username=None):
    """Фіксує дію користувача асинхронно"""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO logs (user_id, action, currency) VALUES (?, ?, ?)", 
                (user_id, action, currency)
            )
            await db.execute(
                "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", 
                (user_id, username)
            )
            await db.commit()
    except Exception as e:
        logging.error(f"Помилка логування: {e}")

async def get_all_users():
    """Повертає список ID всіх користувачів для розсилки"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]