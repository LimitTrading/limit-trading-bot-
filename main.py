import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from config import (
    TG_BOT_TOKEN, ADMIN_ID, SCAN_INTERVAL_MINUTES, MONITOR_INTERVAL_MINUTES,
    NOWPAYMENTS_API_KEY, IPN_SECRET_KEY
)
from database import (
    init_db, get_or_create_user, check_subscription, activate_trial, close_db,
    get_all_active_users, log_signal, get_signals_today,
    save_trade, get_active_trades, close_trade, 
    get_bot_stats, add_subscription_manual, get_all_users_for_broadcast, get_top_referrers
)
from scanner import get_market_multi, add_indicators, find_best_signal, FALLBACK_SYMBOLS
from keyboards import (
    get_main_menu, get_tariff_buttons, get_payment_method_buttons, get_back_to_tariffs, get_payment_url_buttons
)
from payment import create_invoice, check_payment_status, DAYS, NAMES
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}

# ================= ОБРАБОТЧИКИ МЕНЮ =================

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    args = message.text.split()
    referred_by = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
    
    await get_or_create_user(user_id, username, referred_by)
    sub_status = await check_subscription(user_id)
    
    text = " <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
    if sub_status['status'] == 'trial_available':
        await activate_trial(user_id)
        text += "Вам активирован бесплатный триал на 3 дня.\nВы будете получать до 3 сигналов в день."
    elif sub_status['status'] == 'trial':
        text += f" С возвращением!\n⏳ До конца триала: {sub_status['hours_left']} ч.\n📊 Сигналов сегодня: {sub_status['signals_today']}/3"
    elif sub_status['status'] == 'premium':
        text += f"✅ Подписка активна!\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text += "️ У вас нет активной подписки."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"📊 Мой статус", "Мой статус", "Статус"}))
async def cmd_status(message: Message):
    sub_status = await check_subscription(message.from_user.id)
    if sub_status['status'] == 'trial_available':
        text = "📊 <b>Ваш статус</b>\n\nТриал не активирован. Нажмите /start для активации."
    elif sub_status['status'] == 'trial':
        text = (f"📊 <b>Ваш статус: ТРИАЛ</b>\n\n"
                f"⏳ Осталось времени: {sub_status['hours_left']} ч.\n"
                f"📊 Сигналов сегодня: {sub_status['signals_today']} из 3\n"
                f"📅 Триал закончится: {sub_status['end_date'].strftime('%d.%m.%Y в %H:%M')}")
    elif sub_status['status'] == 'premium':
        text = (f"📊 <b>Ваш статус: PREMIUM</b>\n\n"
                f"✅ Подписка активна\n"
                f"📆 Осталось дней: {sub_status['days_left']}\n"
                f"📅 Закончится: {sub_status['end_date'].strftime('%d.%m.%Y в %H:%M')}")
    else:
        text = "📊 <b>Ваш статус</b>\n\n⚠️ Подписка истекла. Продлите доступ в разделе 'Тарифы'."
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"👥 Рефералы", "Рефералы"}))
async def cmd_referral(message: Message):
    user_id = message.from_user.id
    ref_link = f"https://t.me/limit_trading_signals_bot?start={user_id}"
    text = (
        f"👥 <b>Реферальная система</b>\n\n"
        f"Приглашайте друзей и получайте бонусы!\n\n"
        f"🔗 <b>Ваша ссылка:</b>\n<code>{ref_link}</code>\n\n"
        f"💎 <b>Ваши условия:</b>\n"
        f"Если друг оплатит подписку в течение 7 дней, вы получите +50% к сроку его подписки бесплатно!\n\n"
        f"🏆 <b>Ежемесячный конкурс:</b>\n"
        f"Топ-1 реферер месяца получает 50 USDT на счет биржи (запускается администратором при достижении призового фонда)."
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({" Топ рефереров", "Топ рефереров"}))
async def cmd_leaderboard(message: Message):
    top_users = await get_top_referrers(5)
    if not top_users:
        text = "🏆 <b>Топ рефереров этого месяца</b>\n\n Пока никто не занял призовое место. Стань первым и забери 50 USDT!"
    else:
        text = " <b>Топ рефереров этого месяца</b>\n\n"
        medals = ["", "🥈", "🥉", "4️⃣", "5️"]
        for i, user in enumerate(top_users):
            name = user['username'] or f"User{user['user_id']}"
            count = user['count']
            text += f"{medals[i]} <b>{name}</b> — {count} оплат\n"
        text += "\n💰 Победитель получит 50 USDT в конце месяца!"
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"💳 Тарифы", "Тарифы", "💳 Тарифы и оплата"}))
async def cmd_tariffs(message: Message):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>1 месяц</b> — 20$\n\n"
        f" <b>6 месяцев</b> — 90$\n   <i>(Выгода 30$)</i>\n\n"
        f"🔹 <b>12 месяцев</b> — 200$\n   <i>(Максимальная выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔒 <b>Безопасная оплата через NOWPayments</b>\n\n"
        f"Мы используем официальный и проверенный платежный шлюз <b>NOWPayments</b>.\n\n"
        f"✅ Криптовалюта (USDT TRC-20)\n"
        f"✅ Банковская карта (рубли через P2P)\n"
        f"✅ Подписка активируется автоматически!\n\n"
        f"📞 <b>Есть вопросы?</b>\n"
        f"Напишите администратору нашего канала: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_tariff_buttons(), disable_web_page_preview=True)

# ================= ОБРАБОТЧИКИ INLINE-КНОПОК =================

@dp.callback_query(F.data.startswith("tariff_"))
async def cb_select_tariff(callback: CallbackQuery):
    plan = callback.data.replace("tariff_", "")
    
    text = (
        f"💳 <b>Вы выбрали: {NAMES[plan]}</b>\n"
        f"💰 Стоимость: {payment.PRICES[plan]}$\n\n"
        f"Выберите удобный способ оплаты:\n\n"
        f"💳 <b>Картой (рубли)</b> — быстро и удобно\n"
        f"₿ <b>Криптовалютой</b> — USDT TRC-20"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_method_buttons(plan))
    await callback.answer()

@dp.callback_query(F.data == "back_to_tariffs")
async def cb_back_to_tariffs(callback: CallbackQuery):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>1 месяц</b> — 20$\n\n"
        f"🔹 <b>6 месяцев</b> — 90$\n   <i>(Выгода 30$)</i>\n\n"
        f"🔹 <b>12 месяцев</b> — 200$\n   <i>(Максимальная выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_tariff_buttons())
    await callback.answer()

@dp.callback_query(F.data.startswith("pay_card_"))
async def cb_pay_card(callback: CallbackQuery):
    plan = callback.data.replace("pay_card_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text(
        "⏳ <b>Создаю счёт для оплаты картой...</b>\n\n"
        "Подождите несколько секунд.",
        parse_mode='HTML'
    )
    await callback.answer()
    
    result = await create_invoice(user_id, plan, "card")
    
    if "error" in result:
        await callback.message.edit_text(
            f"❌ <b>Ошибка создания счёта</b>\n\n"
            f"{result['error']}\n\n"
            f"Попробуйте позже или напишите админу: "
            f"<a href='https://t.me/LimitTrading'>Limit Trading</a>",
            parse_mode='HTML',
            disable_web_page_preview=True
        )
        return
    
    text = (
        f"💳 <b>Оплата картой</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {result['pay_amount']} RUB\n\n"
        f"⚠️ <b>Важно:</b>\n"
        f"При нажатии на кнопку откроется защищённое окно "
        f"платёжной системы <b>NOWPayments</b>.\n\n"
        f"Это нормально и безопасно! Просто следуйте инструкциям на экране.\n\n"
        f"После успешной оплаты подписка активируется автоматически! ✅"
    )
    
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_url_buttons(result['invoice_url']))

@dp.callback_query(F.data.startswith("pay_crypto_"))
async def cb_pay_crypto(callback: CallbackQuery):
    plan = callback.data.replace("pay_crypto_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text(
        "⏳ <b>Создаю крипто-счёт...</b>\n\n"
        "Подождите несколько секунд.",
        parse_mode='HTML'
    )
    await callback.answer()
    
    result = await create_invoice(user_id, plan, "crypto")
    
    if "error" in result:
        await callback.message.edit_text(
            f"❌ <b>Ошибка создания счёта</b>\n\n"
            f"{result['error']}\n\n"
            f"Попробуйте позже или напишите админу: "
            f"<a href='https://t.me/LimitTrading'>Limit Trading</a>",
            parse_mode='HTML',
            disable_web_page_preview=True
        )
        return
    
    text = (
        f"₿ <b>Оплата криптовалютой</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {result['pay_amount']} USDT (TRC-20)\n\n"
        f"⚠️ <b>Важно:</b>\n"
        f"При нажатии на кнопку откроется защищённое окно "
        f"платёжной системы <b>NOWPayments</b>.\n\n"
        f"После подтверждения транзакции в блокчейне "
        f"подписка активируется автоматически! ✅"
    )
    
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_url_buttons(result['invoice_url']))

# ================= WEBHOOK ДЛЯ NOWPAYMENTS =================

async def webhook_handler(request):
    """Обработка уведомлений от NOWPayments"""
    try:
        # Проверяем секретный ключ
        ipn_secret = request.headers.get('x-nowpayments-sig')
        if ipn_secret and IPN_SECRET_KEY:
            # Здесь можно добавить проверку подписи для безопасности
            pass
        
        data = await request.json()
        payment_status = data.get("payment_status")
        order_id = data.get("order_id")
        payment_id = data.get("payment_id")
        
        logger.info(f" Webhook от NOWPayments: status={payment_status}, order={order_id}")
        
        # Проверяем, что оплата завершена
        if payment_status in ["finished", "confirmed"]:
            # Парсим order_id: user_123456_plan_6m
            parts = order_id.split("_")
            if len(parts) >= 4 and parts[0] == "user" and parts[2] == "plan":
                user_id = int(parts[1])
                plan = parts[3]
                days = DAYS.get(plan, 30)
                
                # Выдаём подписку
                new_end = await add_subscription_manual(user_id, days)
                logger.info(f"✅ Подписка выдана: user={user_id}, plan={plan}, days={days}")
                
                # Уведомляем пользователя
                try:
                    await bot.send_message(
                        user_id,
                        f"✅ <b>Оплата подтверждена!</b>\n\n"
                        f"Вам активирована подписка на <b>{NAMES.get(plan, plan)}</b> ({days} дней).\n"
                        f"📅 Действует до: {new_end.strftime('%d.%m.%Y')}\n\n"
                        f"Спасибо за покупку! 🚀\n\n"
                        f"Если у вас есть вопросы, напишите нам: "
                        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>",
                        parse_mode='HTML',
                        disable_web_page_preview=True
                    )
                except Exception as e:
                    logger.error(f"❌ Ошибка уведомления пользователя {user_id}: {e}")
        
        return web.Response(text="ok")
    
    except Exception as e:
        logger.error(f"❌ Ошибка обработки webhook: {e}")
        return web.Response(text="error", status=500)

# ================= АДМИН ПАНЕЛЬ =================

@dp.message(Command("admin_stats"))
async def cmd_admin_stats(message: Message):
    if message.from_user.id != ADMIN_ID: return
    stats = await get_bot_stats()
    text = (f"📊 <b>Статистика бота Limit Trading</b>\n\n"
            f" Всего пользователей: <b>{stats['total']}</b>\n"
            f" Активных триалов: <b>{stats['trial']}</b>\n"
            f"💎 Активных подписок (Premium): <b>{stats['premium']}</b>\n\n"
            f"💰 Призовой фонд для конкурса формируется из оплат.")
    await message.answer(text, parse_mode='HTML')

@dp.message(Command("admin_add"))
async def cmd_admin_add(message: Message):
    if message.from_user.id != ADMIN_ID: return
    args = message.text.split()
    if len(args) != 3:
        await message.answer("Использование: <code>/admin_add user_id дни</code>\nПример: <code>/admin_add 123456789 30</code>", parse_mode='HTML')
        return
    try:
        user_id = int(args[1].replace('@', ''))
        days = int(args[2])
    except ValueError:
        await message.answer("Пожалуйста, используйте числовой ID пользователя и число дней.", parse_mode='HTML')
        return

    new_end = await add_subscription_manual(user_id, days)
    await message.answer(f"✅ Пользователю <code>{user_id}</code> добавлено <b>{days}</b> дней.\nНовая дата окончания: {new_end.strftime('%d.%m.%Y')}", parse_mode='HTML')

@dp.message(Command("admin_start_contest"))
async def cmd_admin_start_contest(message: Message):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("🚀 Начинаю рассылку о начале конкурса всем пользователям...")
    users = await get_all_users_for_broadcast()
    success_count = 0
    contest_text = (
        f"🏆 <b>КОНКУРС МЕСЯЦА НАЧАЛСЯ!</b>\n\n"
        f"У вас есть шанс получить <b>50 USDT</b> на свой счет биржи!\n\n"
        f"📌 
