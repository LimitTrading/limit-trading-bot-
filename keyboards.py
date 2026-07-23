from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def get_main_menu():
    """Главное меню бота (кнопки внизу экрана)"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=" Мой статус"), KeyboardButton(text="👥 Рефералы")],
            [KeyboardButton(text="💳 Тарифы и оплата")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие:"
    )
    return keyboard

def get_back_menu():
    """Кнопка возврата в главное меню"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏠 В главное меню")]
        ],
        resize_keyboard=True
    )
    return keyboard

def get_tariff_buttons():
    """Кнопки тарифов (пока заглушки, потом добавим оплату)"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить 1 мес (20$)", callback_data="pay_1m")],
        [InlineKeyboardButton(text="💳 Оплатить 6 мес (90$)", callback_data="pay_6m")],
        [InlineKeyboardButton(text="💳 Оплатить 12 мес (200$)", callback_data="pay_12m")]
    ])
    return keyboard
