import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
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
    get_main_menu, get_tariff_buttons, get_payment_choice_buttons, get_back_to_tariffs
)
from payment import create_payment, create_invoice, DAYS, NAMES, PRICES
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
    
    if user_id == ADMIN_ID:
        await get_or_create_user(user_id, username, referred_by)
        text = (
            f" <b>Панель администратора</b>\n\n"
            f"Вы владелец бота Limit Trading.\n\n"
            f"📋 Используйте команды:\n"
            f"/admin_stats — статистика бота\n"
            f"/admin_add — добавить подписку вручную\n"
            f"/admin_start_contest — запустить конкурс\n\n"
            f"Для обычного использования нажмите на кнопки меню."
        )
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        return
    
    await get_or_create_user(user_id, username, referred_by)
    sub_status = await check_subscription(user_id)
    
    text = " <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
    if sub_status['status'] == 'trial_available':
        await activate_trial(user_id)
        text += "Вам активирован бесплатный триал на 3 дня.\nВы будете получать до 3 сигналов в день."
    elif sub_status['status'] == 'trial':
        text += f"👋 С возвращением!\n⏳ До конца триала: {sub_status['hours_left']} ч.\n📊 Сигналов сегодня: {sub_status['signals_today']}/3"
    elif sub_status['status'] == 'premium':
        text += f"✅ Подписка активна!\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text += "⚠️ У вас нет активной подписки."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"📊 Мой статус", "Мой статус", "Статус"}))
async def cmd_status(message: Message):
    user_id = message.from_user.id
    
    if user_id == ADMIN_ID:
        await message.answer(" Вы администратор бота.", reply_markup=get_main_menu())
        return
    
    sub_status = await check_subscription(user_id)
    if sub_status['status'] == 'trial_available':
        text = " <b>Ваш статус</b>\n\nТриал не активирован. Нажмите /start для активации."
    elif sub_status['status'] == 'trial':
        text = (f" <b>Ваш статус: ТРИАЛ</b>\n\n"
                f" Осталось времени: {sub_status['hours_left']} ч.\n"
                f" Сигналов сегодня: {sub_status['signals_today']} из 3\n"
                f" Триал закончится: {sub_status['end_date'].strftime('%d.%m.%Y в %H:%M')}")
    elif sub_status['status'] == 'premium':
        text = (f" <b>Ваш статус: PREMIUM</b>\n\n"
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
        f" <b>Ежемесячный конкурс:</b>\n"
        f"Топ-1 реферер месяца получает 50 USDT на счет биржи (запускается администратором при достижении призового фонда)."
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"🏆 Топ рефереров", "Топ рефереров"}))
async def cmd_leaderboard(message: Message):
    top_users = await get_top_referrers(5)
    if not top_users:
        text = "🏆 <b>Топ рефереров этого месяца</b>\n\n🚀 Пока никто не занял призовое место. Стань первым и забери 50 USDT!"
    else:
        text = " <b>Топ рефереров этого месяца</b>\n\n"
        medals = ["", "🥈", "🥉", "4️⃣", "5️"]
        for i, user in enumerate(top_users):
            name = user['username'] or f"User{user['user_id']}"
            count = user['count']
            text += f"{medals[i]} <b>{name}</b> — {count} оплат\n"
        text += "\n Победитель получит 50 USDT в конце месяца!"
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"💳 Тарифы", "Тарифы", "💳 Тарифы и оплата"}))
async def cmd_tariffs(message: Message):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$\n   <i>(Выгода 30$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 200$\n   <i>(Максимальная выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔒 <b>Безопасная оплата через NOWPayments</b>\n\n"
        f"Мы используем официальный и проверенный платежный шлюз <b>NOWPayments</b>.\n\n"
        f"✅ Криптовалюта (USDT TRC-20)\n"
        f"✅ Подписка активируется автоматически!\n\n"
        f"💳 <b>Хотите оплатить картой в рублях?</b>\n"
        f"Напишите администратору нашего канала: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>\n\n"
        f"📞 <b>Есть вопросы?</b>\n"
        f"Также пишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_tariff_buttons(), disable_web_page_preview=True)

# ================= ОБРАБОТЧИКИ INLINE-КНОПОК =================

@dp.callback_query(F.data.startswith("tariff_"))
async def cb_select_tariff(callback: CallbackQuery):
    plan = callback.data.replace("tariff_", "")
    
    text = (
        f"💳 <b>Вы выбрали: {NAMES[plan]}</b>\n"
        f" Стоимость: {PRICES[plan]}$\n\n"
        f"Выберите удобный способ оплаты:"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_choice_buttons(plan))
    await callback.answer()

@dp.callback_query(F.data == "back_to_tariffs")
async def cb_back_to_tariffs(callback: CallbackQuery):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$\n   <i>(Выгода 30$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 200$\n   <i>(Максимальная выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_tariff_buttons())
    await callback.answer()

@dp.callback_query(F.data.startswith("pay_direct_"))
async def cb_pay_direct(callback: CallbackQuery):
    """Прямой перевод на адрес"""
    plan = callback.data.replace("pay_direct_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text(
        "⏳ <b>Создаю адрес для перевода...</b>\n\nПодождите несколько секунд.",
        parse_mode='HTML'
    )
    await callback.answer()
    
    result = await create_payment(user_id, plan)
    
    if "error" in result:
        await callback.message.edit_text(
            f"❌ <b>Ошибка создания адреса</b>\n\n"
            f"{result['error']}\n\n"
            f"Попробуйте позже или напишите админу: "
            f"<a href='https://t.me/LimitTrading'>Limit Trading</a>",
            parse_mode='HTML',
            disable_web_page_preview=True
        )
        return
    
    text = (
        f"💳 <b>Оплата USDT (TRC-20)</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма к оплате: <b>{result['pay_amount']} USDT</b>\n\n"
        f"📍 <b>Адрес для перевода:</b>\n"
        f"<code>{result['pay_address']}</code>\n\n"
        f"⚠️ <b>Важно:</b>\n"
        f"• Отправляйте ТОЧНУЮ сумму: {result['pay_amount']} USDT\n"
        f"• Используйте сеть TRC-20 (TRON)\n"
        f"• Подписка активируется автоматически после подтверждения\n\n"
        f"✅ Нажмите на адрес выше, чтобы скопировать его."
    )
    
    await callback.message.edit_text(
        text, 
        parse_mode='HTML', 
        reply_markup=get_back_to_tariffs(),
        disable_web_page_preview=True
    )

@dp.callback_query(F.data.startswith("pay_invoice_"))
async def cb_pay_invoice(callback: CallbackQuery):
    """Переход на страницу оплаты"""
    plan = callback.data.replace("pay_invoice_", "")
    user_id = callback.from_user.id
    
    await callback.message.edit_text(
        " <b>Создаю ссылку для оплаты...</b>\n\nПодождите несколько секунд.",
        parse_mode='HTML'
    )
    await callback.answer()
    
    result = await create_invoice(user_id, plan)
    
    if "error" in result:
        await callback.message.edit_text(
            f"❌ <b>Ошибка создания ссылки</b>\n\n"
            f"{result['error']}\n\n"
            f"Попробуйте позже или напишите админу: "
            f"<a href='https://t.me/LimitTrading'>Limit Trading</a>",
            parse_mode='HTML',
            disable_web_page_preview=True
        )
        return
    
    text = (
        f" <b>Оплата через NOWPayments</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {PRICES[plan]}$\n\n"
        f"Нажмите кнопку ниже для перехода к защищённой странице оплаты.\n\n"
        f"Там вы сможете оплатить криптовалютой:\n"
        f"• ₿ USDT, BTC, TON и другие\n\n"
        f"Подписка активируется автоматически после оплаты! ✅\n\n"
        f" <b>Хотите оплатить картой в рублях?</b>\n"
        f"Напишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Перейти к оплате", url=result['invoice_url'])],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_tariffs")]
    ])
    
    await callback.message.edit_text(
        text, 
        parse_mode='HTML', 
        reply_markup=keyboard,
        disable_web_page_preview=True
    )

# ================= WEBHOOK ДЛЯ NOWPAYMENTS =================

async def webhook_handler(request):
    """Обработка уведомлений от NOWPayments"""
    try:
        data = await request.json()
        payment_status = data.get("payment_status")
        order_id = data.get("order_id")
        
        logger.info(f"📩 Webhook от NOWPayments: status={payment_status}, order={order_id}")
        
        if payment_status in ["finished", "confirmed"]:
            parts = order_id.split("_")
            if len(parts) >= 4 and parts[0] == "user" and parts[2] == "plan":
                user_id = int(parts[1])
                plan = parts[3]
                days = DAYS.get(plan, 30)
                
                new_end = await add_subscription_manual(user_id, days)
                logger.info(f"✅ Подписка выдана: user={user_id}, plan={plan}, days={days}")
                
                try:
                    await bot.send_message(
                        user_id,
                        f"✅ <b>Оплата подтверждена!</b>\n\n"
                        f"Вам активирована подписка на <b>{NAMES.get(plan, plan)}</b> ({days} дней).\n"
                        f"📅 Действует до: {new_end.strftime('%d.%m.%Y')}\n\n"
                        f"Спасибо за покупку! \n\n"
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
            f"👥 Всего пользователей: <b>{stats['total']}</b>\n"
            f"🔥 Активных триалов: <b>{stats['trial']}</b>\n"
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
        f"📌 <b>Условия:</b>\n"
        f"Пригласите как можно больше друзей по своей реферальной ссылке. Если они оплатят подписку, вы попадете в таблицу лидеров.\n"
        f"В конце месяца участник с наибольшим количеством ОПЛАЧЕННЫХ рефералов получит денежный приз!\n\n"
        f" Переходите в раздел <b>«Рефералы»</b>, берите свою ссылку и начинайте зарабатывать!"
    )
    for user_id in users:
        try:
            await bot.send_message(user_id, contest_text, parse_mode='HTML')
            success_count += 1
            await asyncio.sleep(0.1)
        except Exception:
            pass
    await message.answer(f"✅ Рассылка завершена. Сообщение получило {success_count} из {len(users)} пользователей.")

# ================= СКРИПТЫ (Сканер и Мониторинг) =================

def get_current_price(symbol):
    try:
        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?symbol={symbol}-USDT"
        data = requests.get(url, headers=HEADERS, timeout=5).json()
        if data.get("code") == 0 and data.get("data"): return float(data["data"]["lastPrice"])
    except: pass
    try:
        url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
        data = requests.get(url, headers=HEADERS, timeout=5).json()
        if data.get("code") == "0" and data.get("data"): return float(data["data"][0]["last"])
    except: pass
    return None

async def scanner_loop():
    await asyncio.sleep(10)
    logger.info(" Сканер запущен")
    while True:
        try:
            active_users = await get_all_active_users()
            logger.info(f" Активных пользователей: {len(active_users)}")
            if len(active_users) == 0:
                await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
                continue
            logger.info(f"\n⏰ [{datetime.now().strftime('%H:%M')}] Цикл...")
            symbols = FALLBACK_SYMBOLS[:25]
            monthly_directions = {}
            signals_sent_count = 0
            
            logger.info("📅 Сканирую Месяц...")
            for symbol in symbols:
                df, source = get_market_multi(symbol, "1M")
                if df is None: continue
                df = add_indicators(df)
                if len(df) == 0: continue
                sig = find_best_signal(df, symbol, "1M", source)
                if sig is None: continue
                monthly_directions[symbol] = sig['direction']
                logger.info(f"    ✅ НАЙДЕН: {sig['direction']}")
                for user_id in active_users:
                    try:
                        if (await check_subscription(user_id))['status'] == 'trial' and (await get_signals_today(user_id)) >= 3: continue
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        await save_trade(user_id, sig['symbol'], sig['direction'], sig['entry'], sig['sl'], sig['tp'])
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e: logger.error(f"❌ Ошибка отправки {user_id}: {e}")
                await asyncio.sleep(1.5)
            
            logger.info("📆 Сканирую Неделю...")
            for symbol in symbols:
                df, source = get_market_multi(symbol, "1W")
                if df is None: continue
                df = add_indicators(df)
                if len(df) == 0: continue
                sig = find_best_signal(df, symbol, "1W", source)
                if sig is None: continue
                if symbol in monthly_directions and sig['direction'] != monthly_directions[symbol]: continue
                logger.info(f"    ✅ НАЙДЕН: {sig['direction']}")
                for user_id in active_users:
                    try:
                        if (await check_subscription(user_id))['status'] == 'trial' and (await get_signals_today(user_id)) >= 3: continue
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        await save_trade(user_id, sig['symbol'], sig['direction'], sig['entry'], sig['sl'], sig['tp'])
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e: logger.error(f"❌ Ошибка отправки {user_id}: {e}")
                await asyncio.sleep(1.5)
            logger.info(f"✅ Отправлено сигналов: {signals_sent_count}")
            await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
        except Exception as e:
            logger.error(f"❌ Ошибка сканера: {e}")
            await asyncio.sleep(60)

async def monitor_trades():
    await asyncio.sleep(15)
    logger.info("🔍 Мониторинг сделок запущен")
    while True:
        try:
            active_trades = await get_active_trades()
            for trade in active_trades:
                try:
                    current_price = get_current_price(trade['symbol'])
                    if current_price is None: continue
                    hit_tp = hit_sl = False
                    direction, tp, sl, entry = trade['direction'], float(trade['tp']), float(trade['sl']), float(trade['entry'])
                    if direction == 'LONG':
                        if current_price >= tp: hit_tp = True
                        elif current_price <= sl: hit_sl = True
                    else:
                        if current_price <= tp: hit_tp = True
                        elif current_price >= sl: hit_sl = True
                    if hit_tp or hit_sl:
                        pnl = abs((tp - entry) / entry * 100) if hit_tp else -abs((sl - entry) / entry * 100)
                        status, result = ('hit_tp', 'win') if hit_tp else ('hit_sl', 'loss')
                        await close_trade(trade['id'], status, result, pnl)
                        emoji = "🏆" if hit_tp else "🛑"
                        title = "Сработал Тейк" if hit_tp else "Сработал Стоп"
                        msg = f"{emoji} <b>{title}: {trade['symbol']}</b>\n💰 PnL: {'+' if hit_tp else ''}{pnl:.2f}%"
                        await bot.send_message(trade['user_id'], msg, parse_mode='HTML')
                except Exception as e: logger.error(f"❌ Ошибка мониторинга: {e}")
            await asyncio.sleep(MONITOR_INTERVAL_MINUTES * 60)
        except Exception as e:
            logger.error(f"❌ Ошибка мониторинга: {e}")
            await asyncio.sleep(60)

async def main():
    await init_db()
    asyncio.create_task(scanner_loop())
    asyncio.create_task(monitor_trades())
    logger.info("🤖 Бот запущен")
    
    app = web.Application()
    app.router.add_post("/webhook", webhook_handler)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    logger.info("🌐 Webhook сервер запущен на порту 8080")
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info(" Бот остановлен")
    finally:
        asyncio.run(close_db())
