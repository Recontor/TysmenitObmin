import os
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from dotenv import load_dotenv
import config # Додаємо імпорт конфігу

# Завантажуємо змінні з .env
load_dotenv()

API_TOKEN = config.API_TOKEN
ADMIN_ID = config.ADMIN_ID

# --- СТАНИ БОТА (FSM) ---
class BotStates(StatesGroup):
    waiting_for_amount = State()       
    admin_active = State()             
    waiting_for_contact = State()      
    waiting_for_note = State()         
    waiting_for_broadcast = State()    
    waiting_for_markup_value = State() 
    selecting_markup_currencies = State() 

# Ініціалізація
bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())