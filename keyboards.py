from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def get_main_menu():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Мой статус"), KeyboardButton(text="👥 Рефералы")],
            [KeyboardButton(text=" Топ рефереров"), KeyboardButton(text="💳 Тарифы")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие:"
    )
    return keyboard

def get_tariff_buttons():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💳 1 месяц — 20$", callback_data="tariff_1m"),
            InlineKeyboardButton(text="💳 6 месяцев — 90$", callback_data="tariff_6m"),
            InlineKeyboardButton(text="💳 12 месяцев — 200$", callback_data="tariff_12m")
        ]
    ])
    return keyboard

def get_payment_method_buttons(plan: str):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Оплатить USDT TRC-20", callback_data=f"pay_crypto_{plan}")],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_tariffs")]
    ])
    return keyboard

def get_back_to_tariffs():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard

def get_copy_address_buttons(address: str):
    """Кнопка для копирования адреса"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Скопировать адрес", url=f"https://t.me/share/url?url={address}")],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_tariffs")]
    ])
    return keyboard
