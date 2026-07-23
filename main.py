import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message
from config import TG_BOT_TOKEN, ADMIN_ID, SCAN_INTERVAL_MINUTES, MONITOR_INTERVAL_MINUTES
from database import (
    init_db, get_or_create_user, check_subscription, activate_trial, close_db,
    get_all_active_users, log_signal, get_signals_today,
    save_trade, get_active_trades, close_trade, 
    get_bot_stats, add_subscription_manual, get_all_users_for_broadcast
)
from scanner import get_market_multi, add_indicators, find_best_signal, FALLBACK_SYMBOLS
from keyboards import get_main_menu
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
    
    text = "🎉 <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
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

@dp.message(F.text.in_({"💳 Тарифы", "Тарифы", "💳 Тарифы и оплата"}))
async def cmd_tariffs(message: Message):
    text = (
        f"💳 <b>Тарифы Limit Trading</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>1 месяц</b>\n   Стоимость: 20 USDT\n\n"
        f"🔹 <b>6 месяцев</b>\n   Стоимость: 90 USDT\n   <i>(Выгода 30$)</i>\n\n"
        f"🔹 <b>12 месяцев</b>\n   Стоимость: 200 USDT\n   <i>(Максимальная выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"💳 <b>Как оплатить?</b>\n"
        f"Оплата проходит безопасно через официального бота <b>@CryptoBot</b>.\n\n"
        f"✅ Можно оплатить криптовалютой (USDT, TON, BTC)\n"
        f"✅ Можно оплатить банковской картой (P2P)\n\n"
        f"⚙️ Автоматическая оплата будет доступна в следующем обновлении. Следите за новостями!"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

# ================= АДМИН ПАНЕЛЬ =================

@dp.message(Command("admin_stats"))
async def cmd_admin_stats(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    stats = await get_bot_stats()
    text = (
        f"📊 <b>Статистика бота Limit Trading</b>\n\n"
        f"👥 Всего пользователей: <b>{stats['total']}</b>\n"
        f"🔥 Активных триалов: <b>{stats['trial']}</b>\n"
        f"💎 Активных подписок (Premium): <b>{stats['premium']}</b>\n\n"
        f"💰 Призовой фонд для конкурса формируется из оплат."
    )
    await message.answer(text, parse_mode='HTML')

@dp.message(Command("admin_add"))
async def cmd_admin_add(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    # Формат: /admin_add @username 30  или  /admin_add 123456789 30
    args = message.text.split()
    if len(args) != 3:
        await message.answer("Использование: <code>/admin_add @username дни</code>\nПример: <code>/admin_add @roman 30</code>", parse_mode='HTML')
        return
    
    target = args[1]
    try:
        days = int(args[2])
    except ValueError:
        await message.answer("Количество дней должно быть числом.", parse_mode='HTML')
        return

    # Пытаемся получить user_id по юзернейму (через бота это сложно без базы, поэтому просим ID или делаем заглушку)
    # Для простоты пока работаем по числовому ID, так как @username может не совпадать с тем, что в БД
    try:
        user_id = int(target.replace('@', ''))
    except ValueError:
        await message.answer("Пожалуйста, используйте числовой ID пользователя (его можно узнать через @userinfobot), а не @username.", parse_mode='HTML')
        return

    new_end = await add_subscription_manual(user_id, days)
    await message.answer(f"✅ Пользователю <code>{user_id}</code> добавлено <b>{days}</b> дней.\nНовая дата окончания: {new_end.strftime('%d.%m.%Y')}", parse_mode='HTML')

@dp.message(Command("admin_start_contest"))
async def cmd_admin_start_contest(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer("🚀 Начинаю рассылку о начале конкурса всем пользователям...")
    
    users = await get_all_users_for_broadcast()
    success_count = 0
    
    contest_text = (
        f"🏆 <b>КОНКУРС МЕСЯЦА НАЧАЛСЯ!</b>\n\n"
        f"У вас есть шанс получить <b>50 USDT</b> на свой счет биржи!\n\n"
        f"📌 <b>Условия:</b>\n"
        f"Пригласите как можно больше друзей по своей реферальной ссылке. Если они оплатят подписку, вы попадете в таблицу лидеров.\n"
        f"В конце месяца участник с наибольшим количеством ОПЛАЧЕННЫХ рефералов получит денежный приз!\n\n"
        f"👥 Переходите в раздел <b>«Рефералы</b>», берите свою ссылку и начинайте зарабатывать!"
    )
    
    for user_id in users:
        try:
            await bot.send_message(user_id, contest_text, parse_mode='HTML')
            success_count += 1
            await asyncio.sleep(0.1) # Небольшая задержка, чтобы не словить спам-блок от Telegram
        except Exception:
            pass # Игнорируем пользователей, которые заблокировали бота
            
    await message.answer(f"✅ Рассылка завершена. Сообщение получило {success_count} из {len(users)} пользователей.")

# ================= СКРИПТЫ (Сканер и Мониторинг) =================
# (Код сканера и мониторинга остается тем же, что и в предыдущем варианте)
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
    logger.info("🚀 Сканер запущен")
    while True:
        try:
            active_users = await get_all_active_users()
            logger.info(f"📊 Активных пользователей: {len(active_users)}")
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
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен")
    finally:
        asyncio.run(close_db())
