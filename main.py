import asyncio
import logging
import threading
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
import requests
import json
import os

from config import (
    TG_BOT_TOKEN, ADMIN_ID,
    PRICES, DAYS, NAMES
)
from database import (
    init_db, get_or_create_user, check_subscription, activate_trial,
    add_subscription, remove_subscription, get_all_subscribers,
    get_bot_stats, get_top_referrers, get_all_users_for_notify,
    reset_referrals
)
from payment import create_payment, create_invoice
from keyboards import (
    get_main_menu, get_tariff_buttons, get_payment_choice_buttons,
    get_payment_url_buttons, get_back_to_tariffs, get_welcome_buttons
)
from stats import format_stats_message
from scanner import scanner_loop, monitor_trades_loop

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

BOT_USERNAME = "limit_trading_signals_bot"

# ================= 💾 ПАПКА ДЛЯ ДАННЫХ (VOLUME) =================
DATA_DIR = os.environ.get('DATA_DIR', '.')

def get_active_trades_summary():
    """Получить информацию об активных сделках для приветствия"""
    history_file = os.path.join(DATA_DIR, "trades_history.json")
    if not os.path.exists(history_file):
        return "⚡ Бот работает в режиме 24/7 и следит за рынком."
    
    try:
        with open(history_file, 'r', encoding='utf-8') as f:
            history = json.load(f)
        
        active_trades = [t for t in history if t.get('status') in ['active', 'pending']]
        
        if not active_trades:
            return "⚡ Бот работает в режиме 24/7 и следит за рынком."
        
        summary = f"⚡ <b>Сейчас в работе: {len(active_trades)} сделок</b>\n\n"
        summary += "<b>Некоторые активные позиции:</b>\n"
        
        for trade in active_trades[:5]:
            symbol = trade.get('symbol', '???')
            direction = trade.get('direction', '???')
            arrow = "🟢" if direction == "LONG" else "🔴"
            summary += f"{arrow} {direction}: {symbol}\n"
        
        summary += f"\n📊 Бот следит за каждой сделкой каждые 2 минуты.\n"
        summary += f"Как только цена дойдёт до тейка или стопа — получишь уведомление."
        
        return summary
    
    except Exception as e:
        logger.error(f"Error reading trades history: {e}")
        return "⚡ Бот работает в режиме 24/7 и следит за рынком."

def send_to_subscribers_sync(message: str):
    subscribers = get_all_subscribers()
    if not subscribers:
        logger.info("No active subscribers")
        return
    for user_id in subscribers:
        try:
            url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
            requests.post(url, json={
                'chat_id': user_id,
                'text': message,
                'parse_mode': 'HTML',
                'disable_web_page_preview': True
            }, timeout=10)
        except Exception as e:
            logger.error(f"Send error {user_id}: {e}")

async def send_to_subscribers(message: str):
    subscribers = get_all_subscribers()
    if not subscribers:
        logger.info("No active subscribers")
        return
    for user_id in subscribers:
        try:
            await bot.send_message(user_id, message, parse_mode='HTML', disable_web_page_preview=True)
        except Exception as e:
            logger.error(f"Send error {user_id}: {e}")

async def send_subscription_welcome(user_id: int):
    """Отправить приветственное сообщение после активации подписки/триала"""
    try:
        active_summary = get_active_trades_summary()
        
        text = (
            f"🎉 <b>Добро пожаловать в Limit Trading!</b>\n\n"
            f"{active_summary}\n\n"
            f"📊 <b>Как это работает:</b>\n"
            f"• Бот сканирует 97 монет каждые 10 минут\n"
            f"• Когда цена подходит к уровню EMA/MA — присылаю план сделки: "
            f"направление, цену лимитного ордера, стоп и тейк\n"
            f"• Рекомендую ставить лимитный ордер заранее по указанной цене\n"
            f"• Если цена не дошла и отошла от уровня — присылаю сообщение об отмене ордеров\n"
            f"• Когда лимитка исполняется — присылаю подтверждение входа\n"
            f"• Автоматически слежу за сделкой до тейка или стопа\n\n"
            f"⚠️ <b>Важно:</b>\n"
            f"Стратегия работает на старших таймфреймах — это не минутный скальпинг. "
            f"Сигналы приходят по мере приближения монет к уровням.\n\n"
            f"Ты в потоке! 🚀"
        )
        
        await bot.send_message(user_id, text, parse_mode='HTML', disable_web_page_preview=True)
    except Exception as e:
        logger.error(f"Error sending welcome message: {e}")

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    args = message.text.split()
    referred_by = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    
    get_or_create_user(user_id, username, referred_by)
    
    if user_id == ADMIN_ID:
        text = (
            f"👑 <b>Панель администратора</b>\n\n"
            f"Вы владелец бота Limit Trading.\n\n"
            f"📋 Команды:\n"
            f"/admin_stats — статистика\n"
            f"/admin_add user_id days — добавить подписку\n"
            f"/admin_remove user_id — удалить подписку\n"
            f"/admin_notify &lt;текст&gt; — рассылка всем\n"
            f"/start_contest — запустить конкурс\n"
            f"/announce_winner &lt;ник&gt; — объявить победителя\n\n"
            f"Используйте кнопки меню для навигации."
        )
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        return
    
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] in ['trial', 'premium']:
        if sub_status['status'] == 'trial':
            active_summary = get_active_trades_summary()
            text = (
                f"👋 <b>С возвращением!</b>\n\n"
                f"⏳ До конца триала: {int(sub_status['hours_left'])} ч.\n\n"
                f"{active_summary}\n\n"
                f"💎 <b>Реферальная программа</b>\n"
                f"Приглашайте друзей и получайте 50% от стоимости их подписки при первой оплате.\n\n"
                f"Используйте меню ниже для управления подпиской."
            )
        else:
            active_summary = get_active_trades_summary()
            text = (
                f"✅ <b>Подписка активна!</b>\n\n"
                f"📆 Осталось дней: {sub_status['days_left']}\n\n"
                f"{active_summary}\n\n"
                f"💎 <b>Реферальная программа</b>\n"
                f"Приглашайте друзей и получайте 50% от стоимости их подписки при первой оплате.\n\n"
                f"Используйте меню ниже для управления подпиской."
            )
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        return
    
    active_summary = get_active_trades_summary()
    text = (
        f"👋 <b>Привет! Я Limit Trading Bot</b>\n\n"
        f"Профессиональный инструмент для поиска точек входа по EMA/MA на старших таймфреймах от создателя канала <a href='https://t.me/LimitTrading'>Limit Trading</a>\n\n"
        f"{active_summary}\n\n"
        f"📊 <b>Как работает стратегия:</b>\n"
        f"• Сканирую 97 монет каждые 10 минут\n"
        f"• Когда цена подходит к уровню EMA/MA — присылаю раннее предупреждение с планом сделки\n"
        f"• Рекомендую ставить <b>лимитный ордер</b> заранее по указанной цене\n"
        f"• Если цена не дошла и отошла от уровня — присылаю сообщение <b>об отмене ордеров</b>\n"
        f"• Когда лимитка исполняется — присылаю подтверждение входа\n"
        f"• Автоматически слежу за сделкой до тейка или стопа\n\n"
        f"💎 <b>Реферальная программа</b>\n"
        f"Приглашай друзей — получай 50% от их подписки.\n\n"
        f"⚠️ <b>Дисклеймер:</b>\n"
        f"Сигналы бота не являются финансовой рекомендацией. Торговля криптовалютами сопряжена с высокими рисками. Вы несете полную ответственность за свои торговые решения.\n\n"
        f"Выбери, что хочешь сделать:"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_welcome_buttons(), disable_web_page_preview=True)

@dp.callback_query(F.data == "activate_trial")
async def cb_activate_trial(callback: CallbackQuery):
    user_id = callback.from_user.id
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] in ['trial', 'premium']:
        await callback.message.answer("⚠️ У вас уже активна подписка или триал.", reply_markup=get_main_menu())
        await callback.answer()
        return
    
    activate_trial(user_id)
    
    await callback.message.answer("✅ <b>Триал активирован!</b>", parse_mode='HTML')
    await callback.answer()
    
    await send_subscription_welcome(user_id)

@dp.callback_query(F.data == "show_tariffs")
async def cb_show_tariffs(callback: CallbackQuery):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 100$ <i>(Выгода 20$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 190$ <i>(Выгода 50$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔒 <b>Безопасная оплата через NOWPayments</b>\n"
        f"Официальный платёжный шлюз для криптовалют.\n"
        f"✅ Мгновенное подтверждение\n"
        f"✅ Поддержка всех популярных криптовалют\n"
        f"✅ Полная безопасность транзакций\n\n"
        f"💳 Хотите оплатить картой в рублях?\n"
        f"Напишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>\n\n"
        f"🎁 <b>Хочешь сначала протестировать?</b>\n"
        f"Активируй 3 дня бесплатного доступа прямо сейчас! 👇"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Активировать триал (3 дня)", callback_data="activate_trial")],
        [InlineKeyboardButton(text="🔙 Назад к приветствию", callback_data="back_to_menu")]
    ])
    
    await callback.message.answer(text, parse_mode='HTML', reply_markup=keyboard, disable_web_page_preview=True)
    await callback.answer()

@dp.callback_query(F.data == "how_it_works")
async def cb_how_it_works(callback: CallbackQuery):
    text = (
        f"📖 <b>Как работает Limit Trading Bot</b>\n\n"
        f"🔍 <b>Шаг 1: Сканирование рынка</b>\n"
        f"Каждые 10 минут бот проверяет 97 монет на биржах BingX, Weex, Gate и OKX. Ищет те, где цена приближается к ключевым уровням EMA/MA.\n\n"
        f"📡 <b>Шаг 2: Раннее предупреждение</b>\n"
        f"Когда цена входит в зону подхода к уровню, бот присылает план сделки: направление, цену лимитного ордера, стоп и тейк.\n\n"
        f"📥 <b>Шаг 3: Лимитный ордер</b>\n"
        f"Ты ставишь лимитный ордер заранее по указанной цене — на самом уровне EMA/MA. Это даёт лучшую цену входа.\n\n"
        f"🗑 <b>Шаг 4: Отмена, если не дошло</b>\n"
        f"Если цена отошла от уровня или не дошла за долгое время — бот присылает сообщение об отмене ордеров. Ты ничего не теряешь.\n\n"
        f"✅ <b>Шаг 5: Исполнение входа</b>\n"
        f"Когда цена касается лимитки — бот присылает подтверждение входа со стопом и тейком.\n\n"
        f"🔔 <b>Шаг 6: Автоматический мониторинг</b>\n"
        f"Бот следит за сделкой каждые 2 минуты и присылает уведомление, когда сработает тейк или стоп.\n\n"
        f"⚠️ <b>Важно:</b>\n"
        f"Сигналы бота не являются финансовой рекомендацией. Торговля криптовалютами сопряжена с высокими рисками. Всегда проводите собственный анализ и соблюдайте риск-менеджмент.\n\n"
        f"🎁 <b>Готов попробовать?</b>\n"
        f"Нажми кнопку ниже, чтобы активировать 3 дня бесплатного доступа! 👇"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Активировать триал (3 дня)", callback_data="activate_trial")],
        [InlineKeyboardButton(text="🔙 Назад к приветствию", callback_data="back_to_menu")]
    ])
    
    await callback.message.answer(text, parse_mode='HTML', reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "back_to_menu")
async def cb_back_to_menu(callback: CallbackQuery):
    user_id = callback.from_user.id
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] in ['trial', 'premium']:
        if sub_status['status'] == 'trial':
            active_summary = get_active_trades_summary()
            text = (
                f"👋 <b>С возвращением!</b>\n\n"
                f"⏳ До конца триала: {int(sub_status['hours_left'])} ч.\n\n"
                f"{active_summary}\n\n"
                f"💎 <b>Реферальная программа</b>\n"
                f"Приглашайте друзей и получайте 50% от стоимости их подписки при первой оплате.\n\n"
                f"Используйте меню ниже для управления подпиской."
            )
        else:
            active_summary = get_active_trades_summary()
            text = (
                f"✅ <b>Подписка активна!</b>\n\n"
                f"📆 Осталось дней: {sub_status['days_left']}\n\n"
                f"{active_summary}\n\n"
                f"💎 <b>Реферальная программа</b>\n"
                f"Приглашайте друзей и получайте 50% от стоимости их подписки при первой оплате.\n\n"
                f"Используйте меню ниже для управления подпиской."
            )
    else:
        active_summary = get_active_trades_summary()
        text = (
            f"👋 <b>Привет! Я Limit Trading Bot</b>\n\n"
            f"Профессиональный инструмент для поиска точек входа по EMA/MA на старших таймфреймах от создателя канала <a href='https://t.me/LimitTrading'>Limit Trading</a>\n\n"
            f"{active_summary}\n\n"
            f"📊 <b>Как работает стратегия:</b>\n"
            f"• Сканирую 97 монет каждые 10 минут\n"
            f"• Когда цена подходит к уровню EMA/MA — присылаю раннее предупреждение с планом сделки\n"
            f"• Рекомендую ставить <b>лимитный ордер</b> заранее по указанной цене\n"
            f"• Если цена не дошла и отошла от уровня — присылаю сообщение <b>об отмене ордеров</b>\n"
            f"• Когда лимитка исполняется — присылаю подтверждение входа\n"
            f"• Автоматически слежу за сделкой до тейка или стопа\n\n"
            f"💎 <b>Реферальная программа</b>\n"
            f"Приглашай друзей — получай 50% от их подписки.\n\n"
            f"⚠️ <b>Дисклеймер:</b>\n"
            f"Сигналы бота не являются финансовой рекомендацией. Торговля криптовалютами сопряжена с высокими рисками. Вы несете полную ответственность за свои торговые решения.\n\n"
            f"Выбери, что хочешь сделать:"
        )
    
    await callback.message.answer(text, parse_mode='HTML', reply_markup=get_welcome_buttons(), disable_web_page_preview=True)
    await callback.answer()

@dp.message(F.text == "📊 Мой статус")
async def cmd_status(message: Message):
    user_id = message.from_user.id
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] == 'none' or sub_status['status'] == 'expired':
        text = (
            f"📊 <b>Ваш статус</b>\n\n"
            f"⚠️ У вас нет активной подписки.\n\n"
            f"🎁 <b>Что делать?</b>\n"
            f"1️⃣ Активируй <b>3 дня бесплатного триала</b>\n"
            f"2️⃣ Или выбери платный тариф\n\n"
            f"Жми кнопку ниже, чтобы начать! 👇"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎁 Активировать триал (3 дня)", callback_data="activate_trial")],
            [InlineKeyboardButton(text="💳 Посмотреть тарифы", callback_data="show_tariffs")]
        ])
        
        await message.answer(text, parse_mode='HTML', reply_markup=keyboard)
        
    elif sub_status['status'] == 'trial':
        text = f"📊 <b>Статус: ТРИАЛ</b>\n\n⏳ Осталось: {int(sub_status['hours_left'])} ч.\n📅 До: {sub_status['end_date'].strftime('%d.%m.%Y %H:%M')}"
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        
    elif sub_status['status'] == 'premium':
        text = f"📊 <b>Статус: PREMIUM</b>\n\n📆 Осталось дней: {sub_status['days_left']}\n📅 До: {sub_status['end_date'].strftime('%d.%m.%Y')}"
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "📈 Статистика")
async def cmd_stats(message: Message):
    text = format_stats_message()
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "👥 Рефералы")
async def cmd_referral(message: Message):
    user_id = message.from_user.id
    ref_link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
    
    text = (
        f"👥 <b>Реферальная программа</b>\n\n"
        f"🔗 <b>Ваша персональная ссылка:</b>\n<code>{ref_link}</code>\n\n"
        f"💰 <b>Бонусная система</b>\n"
        f"При оплате подписки вашим рефералом вы получаете 50% от стоимости его тарифа.\n\n"
        f"🏆 <b>Ежемесячный конкурс</b>\n"
        f"Участник, который привел больше всего оплативших рефералов, получает 50$ на счет своей биржи.\n"
        f"Конкурс активируется при достижении призового фонда."
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "🏆 Топ рефереров")
async def cmd_leaderboard(message: Message):
    top_users = get_top_referrers(5)
    if not top_users:
        text = "🏆 <b>Топ рефереров</b>\n\n🚀 Пока пусто. Стань первым!"
    else:
        text = "🏆 <b>Топ рефереров</b>\n\n"
        medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
        for i, user in enumerate(top_users):
            text += f"{medals[i]} User {user['user_id']} — {user['count']} оплат\n"
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "💳 Тарифы")
async def cmd_tariffs(message: Message):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 100$ <i>(Выгода 20$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 190$ <i>(Выгода 50$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔒 <b>Безопасная оплата через NOWPayments</b>\n"
        f"Официальный платёжный шлюз для криптовалют.\n"
        f"✅ Мгновенное подтверждение\n"
        f"✅ Поддержка всех популярных криптовалют\n"
        f"✅ Полная безопасность транзакций\n\n"
        f"💳 Хотите оплатить картой в рублях?\n"
        f"Напишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_tariff_buttons(), disable_web_page_preview=True)

@dp.message(F.text == "📖 Как работает бот")
async def cmd_how_it_works(message: Message):
    text = (
        f"📖 <b>Как работает Limit Trading Bot</b>\n\n"
        f"🔍 <b>Шаг 1: Сканирование рынка</b>\n"
        f"Каждые 10 минут бот проверяет 97 монет на биржах BingX, Weex, Gate и OKX. Ищет те, где цена приближается к ключевым уровням EMA/MA.\n\n"
        f"📡 <b>Шаг 2: Раннее предупреждение</b>\n"
        f"Когда цена входит в зону подхода к уровню, бот присылает план сделки: направление, цену лимитного ордера, стоп и тейк.\n\n"
        f"📥 <b>Шаг 3: Лимитный ордер</b>\n"
        f"Ты ставишь лимитный ордер заранее по указанной цене — на самом уровне EMA/MA. Это даёт лучшую цену входа.\n\n"
        f"🗑 <b>Шаг 4: Отмена, если не дошло</b>\n"
        f"Если цена отошла от уровня или не дошла за долгое время — бот присылает сообщение об отмене ордеров. Ты ничего не теряешь.\n\n"
        f"✅ <b>Шаг 5: Исполнение входа</b>\n"
        f"Когда цена касается лимитки — бот присылает подтверждение входа со стопом и тейком.\n\n"
        f"🔔 <b>Шаг 6: Автоматический мониторинг</b>\n"
        f"Бот следит за сделкой каждые 2 минуты и присылает уведомление, когда сработает тейк или стоп.\n\n"
        f"⚠️ <b>Важно:</b>\n"
        f"Сигналы бота не являются финансовой рекомендацией. Торговля криптовалютами сопряжена с высокими рисками. Всегда проводите собственный анализ и соблюдайте риск-менеджмент.\n\n"
        f"🎁 <b>Готов попробовать?</b>\n"
        f"Нажми кнопку ниже, чтобы активировать 3 дня бесплатного доступа! 👇"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.callback_query(F.data.startswith("tariff_"))
async def cb_select_tariff(callback: CallbackQuery):
    plan = callback.data.replace("tariff_", "")
    text = f"💳 <b>Вы выбрали: {NAMES[plan]}</b>\n💰 Стоимость: {PRICES[plan]}$\n\nВыберите способ оплаты:"
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_choice_buttons(plan))
    await callback.answer()

@dp.callback_query(F.data == "back_to_tariffs")
async def cb_back_to_tariffs(callback: CallbackQuery):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 100$ <i>(Выгода 20$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 190$ <i>(Выгода 50$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_tariff_buttons())
    await callback.answer()

@dp.callback_query(F.data.startswith("pay_direct_"))
async def cb_pay_direct(callback: CallbackQuery):
    plan = callback.data.replace("pay_direct_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text("⏳ <b>Создаю адрес...</b>", parse_mode='HTML')
    await callback.answer()
    
    result = create_payment(user_id, plan)
    
    if "error" in result:
        await callback.message.edit_text(f"❌ Ошибка: {result['error']}", parse_mode='HTML')
        return
    
    text = (
        f"💳 <b>Оплата USDT (TRC-20)</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: <b>{result['pay_amount']} USDT</b>\n\n"
        f"📍 <b>Адрес:</b>\n"
        f"<code>{result['pay_address']}</code>\n\n"
        f"⚠️ Отправляйте ТОЧНУЮ сумму в сети TRC-20.\n"
        f"Подписка активируется автоматически."
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_back_to_tariffs(), disable_web_page_preview=True)

@dp.callback_query(F.data.startswith("pay_invoice_"))
async def cb_pay_invoice(callback: CallbackQuery):
    plan = callback.data.replace("pay_invoice_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text("⏳ <b>Создаю ссылку...</b>", parse_mode='HTML')
    await callback.answer()
    
    result = create_invoice(user_id, plan)
    
    if "error" in result:
        await callback.message.edit_text(f"❌ Ошибка: {result['error']}", parse_mode='HTML')
        return
    
    text = (
        f"🔒 <b>Безопасная оплата через NOWPayments</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {PRICES[plan]}$\n\n"
        f"NOWPayments — официальный платёжный шлюз для криптовалют.\n"
        f"✅ Мгновенное подтверждение\n"
        f"✅ Поддержка всех популярных криптовалют\n"
        f"✅ Полная безопасность транзакций\n\n"
        f"💳 Хотите оплатить картой в рублях?\n"
        f"Напишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_url_buttons(result['invoice_url']), disable_web_page_preview=True)

@dp.message(Command("admin_stats"))
async def cmd_admin_stats(message: Message):
    if message.from_user.id != ADMIN_ID: return
    stats = get_bot_stats()
    text = f"📊 <b>Статистика</b>\n\n👥 Всего: {stats['total']}\n🎁 Триалы: {stats['trial']}\n💎 Premium: {stats['premium']}"
    await message.answer(text, parse_mode='HTML')

@dp.message(Command("admin_add"))
async def cmd_admin_add(message: Message):
    if message.from_user.id != ADMIN_ID: return
    args = message.text.split()
    if len(args) != 3:
        await message.answer("Использование: /admin_add user_id days")
        return
    try:
        user_id = int(args[1])
        days = int(args[2])
        end_date = add_subscription(user_id, days)
        await message.answer(f"✅ Добавлено {days} дней. До: {end_date.strftime('%d.%m.%Y')}")
        
        await send_subscription_welcome(user_id)
    except ValueError:
        await message.answer("Ошибка: нужны числа.")

@dp.message(Command("admin_remove"))
async def cmd_admin_remove(message: Message):
    if message.from_user.id != ADMIN_ID: return
    args = message.text.split()
    if len(args) != 2:
        await message.answer("Использование: /admin_remove user_id")
        return
    try:
        user_id = int(args[1])
        remove_subscription(user_id)
        await message.answer(f"✅ Подписка пользователя {user_id} удалена.")
    except ValueError:
        await message.answer("Ошибка: нужен числовой ID.")

@dp.message(Command("admin_notify"))
async def cmd_admin_notify(message: Message):
    if message.from_user.id != ADMIN_ID: return
    
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /admin_notify <текст сообщения>")
        return
    
    notification_text = args[1]
    notification_text = notification_text.replace('<', '&lt;').replace('>', '&gt;').replace('&', '&amp;')
    
    all_users = get_all_users_for_notify()
    
    if not all_users:
        await message.answer("Нет пользователей для рассылки.")
        return
    
    sent_count = 0
    failed_count = 0
    
    for user_id in all_users:
        try:
            await bot.send_message(user_id, notification_text, parse_mode='HTML', disable_web_page_preview=True)
            sent_count += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            failed_count += 1
            logger.error(f"Send error {user_id}: {e}")
    
    await message.answer(f"✅ Рассылка завершена!\n\n📩 Отправлено: {sent_count}\n❌ Ошибок: {failed_count}")

@dp.message(Command("start_contest"))
async def cmd_start_contest(message: Message):
    if message.from_user.id != ADMIN_ID: return
    
    reset_referrals()
    logger.info("Contest started, referrals reset")
    
    contest_text = (
        f"🏆 <b>КОНКУРС НАЧАЛСЯ!</b>\n\n"
        f"Уважаемые участники!\n\n"
        f"Мы запускаем <b>ежемесячный конкурс рефералов</b> с призовым фондом <b>50$</b> на ваш торговый счет биржи!\n\n"
        f"📋 <b>Условия:</b>\n"
        f"• Приглашайте друзей по вашей персональной ссылке\n"
        f"• Друг должен <b>оплатить подписку</b> (триал не считается)\n"
        f"• Участник с наибольшим количеством оплат получает <b>50$ на счет биржи</b>\n\n"
        f"⏰ <b>Срок:</b> до конца текущего месяца\n\n"
        f"🔗 <b>Ваша ссылка:</b>\n"
        f"Нажмите кнопку <b>'👥 Рефералы'</b> в меню ниже\n\n"
        f"Удачи! 🚀"
    )
    
    all_users = get_all_users_for_notify()
    
    if not all_users:
        await message.answer("Нет пользователей для рассылки.")
        return
    
    sent_count = 0
    failed_count = 0
    
    for user_id in all_users:
        try:
            await bot.send_message(user_id, contest_text, parse_mode='HTML', disable_web_page_preview=True)
            sent_count += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            failed_count += 1
            logger.error(f"Send error {user_id}: {e}")
    
    await message.answer(
        f"🏆 <b>Конкурс запущен!</b>\n\n"
        f"✅ Рефералы обнулены\n"
        f"📩 Рассылка завершена:\n"
        f"Отправлено: {sent_count}\n"
        f"Ошибок: {failed_count}"
    )

@dp.message(Command("announce_winner"))
async def cmd_announce_winner(message: Message):
    if message.from_user.id != ADMIN_ID: return
    
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /announce_winner <никнейм>")
        return
    
    winner = args[1]
    
    winner_text = (
        f"🏆 <b>КОНКУРС ЗАВЕРШЁН!</b>\n\n"
        f"Поздравляем победителя!\n\n"
        f"🥇 <b>Победитель:</b> {winner}\n\n"
        f"Вы выиграли <b>50$ на счет биржи</b>!\n\n"
        f"📩 <b>Для получения выигрыша:</b>\n"
        f"Напишите администратору канала "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>\n\n"
        f"Спасибо всем участникам! Следите за новыми конкурсами! 🚀"
    )
    
    all_users = get_all_users_for_notify()
    
    if not all_users:
        await message.answer("Нет пользователей для рассылки.")
        return
    
    sent_count = 0
    failed_count = 0
    
    for user_id in all_users:
        try:
            await bot.send_message(user_id, winner_text, parse_mode='HTML', disable_web_page_preview=True)
            sent_count += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            failed_count += 1
            logger.error(f"Send error {user_id}: {e}")
    
    await message.answer(
        f"🏆 <b>Победитель объявлен!</b>\n\n"
        f"🥇 Победитель: {winner}\n"
        f"📩 Рассылка завершена:\n"
        f"Отправлено: {sent_count}\n"
        f"Ошибок: {failed_count}"
    )

async def main():
    init_db()
    logger.info("Database ready")
    
    scanner_thread = threading.Thread(target=lambda: scanner_loop(send_to_subscribers_sync), daemon=True)
    scanner_thread.start()
    
    monitor_thread = threading.Thread(target=lambda: monitor_trades_loop(send_to_subscribers_sync), daemon=True)
    monitor_thread.start()
    
    logger.info("Scanner started")
    logger.info("Bot started")
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped")
