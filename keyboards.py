from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def get_main_menu():
    """Главное меню бота (кнопки внизу экрана)"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=" Мой статус"), KeyboardButton(text="👥 Рефералы")],
            [KeyboardButton(text="🏆 Топ рефереров"), KeyboardButton(text="💳 Тарифы")],
            [KeyboardButton(text="📖 Как работает бот")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие:"
    )
    return keyboard


def get_welcome_buttons():
    """Кнопки для приветствия нового пользователя (inline)"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Активировать триал (3 дня)", callback_data="activate_trial")],
        [InlineKeyboardButton(text="💳 Посмотреть тарифы", callback_data="show_tariffs")],
        [InlineKeyboardButton(text="📖 Как работает бот", callback_data="how_it_works")]
    ])
    return keyboard


def get_tariff_buttons():
    """Кнопки выбора тарифа (inline)"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧪 1 день (тест) — $0.70", callback_data="tariff_1d")],
        [InlineKeyboardButton(text="💳 1 месяц — 20$", callback_data="tariff_1m")],
        [InlineKeyboardButton(text="💳 6 месяцев — 90$", callback_data="tariff_6m")],
        [InlineKeyboardButton(text="💳 12 месяцев — 200$", callback_data="tariff_12m")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
    ])
    return keyboard


def get_payment_choice_buttons(plan: str):
    """Кнопки выбора способа оплаты"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Получить адрес для перевода", callback_data=f"pay_direct_{plan}")],
        [InlineKeyboardButton(text="🌐 Перейти к оплате на сайте", callback_data=f"pay_invoice_{plan}")],
        [InlineKeyboardButton(text=" Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard


def get_payment_url_buttons(invoice_url: str):
    """Кнопка с ссылкой на оплату + назад"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Перейти к оплате", url=invoice_url)],
        [InlineKeyboardButton(text="🔙 Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard


def get_back_to_tariffs():
    """Просто кнопка назад к тарифам"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к тарифам", callback_data="back_to_tariffs")]
    ])
    return keyboard


def get_back_to_menu():
    """Кнопка назад к главному меню"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_menu")]
    ])
    return keyboard
