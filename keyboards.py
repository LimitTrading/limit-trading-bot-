from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

def get_main_menu():
    """Главное меню бота"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Мой статус"), KeyboardButton(text="👥 Рефералы")],
            [KeyboardButton(text="🏆 Топ рефереров"), KeyboardButton(text="💳 Тарифы")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие:"
    )
    return keyboard
