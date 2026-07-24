from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def get_main_menu():
    """Главное меню бота"""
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
    """Кнопки выбора тарифа"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔹 1 месяц — 20$", callback_data="tariff_1m"),
            InlineKeyboardButton(text="🔹 6 месяцев — 90$", callback_data="tariff_6m"),
            InlineKeyboardButton(text="🔹 12 месяцев — 200$", callback_data="tariff_12m")
        ]
    ])
    return keyboard

def get_payment_method_buttons(plan: str):
    """Кнопки выбора способа оплаты"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить картой (рубли)", callback_data=f"pay_card_{plan}")],
        [InlineKeyboardButton(text="₿ Оплатить криптовалютой", callback_data=f"pay_crypto_{plan}")],
        [InlineKeyboardButton(text="🔙 Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard

def get_back_to_tariffs():
    """Кнопка возврата к тарифам"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard

def get_payment_url_buttons(invoice_url: str):
    """Кнопка с ссылкой на оплату"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Перейти к оплате", url=invoice_url)],
        [InlineKeyboardButton(text="🔙 Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard
