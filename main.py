import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from config import TG_BOT_TOKEN, ADMIN_ID, SCAN_INTERVAL_MINUTES, MONITOR_INTERVAL_MINUTES
from database import (
    init_db, get_or_create_user, check_subscription, activate_trial, close_db,
    get_all_active_users, log_signal, get_signals_today,
    save_trade, get_active_trades, close_trade
)
from scanner import get_market_multi, add_indicators, find_best_signal, FALLBACK_SYMBOLS
from keyboards import get_main_menu, get_back_menu, get_tariff_buttons
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
}

# ================= ОБРАБОТЧИКИ МЕНЮ =================

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    
    args = message.text.split()
    referred_by = None
    if len(args) > 1:
        try:
            referred_by = int(args[1])
        except:
            pass
    
    user = await get_or_create_user(user_id, username, referred_by)
    sub_status = await check_subscription(user_id)
    
    text = " <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
    
    if sub_status['status'] == 'trial_available':
        await activate_trial(user_id)
        text += "Вам активирован бесплатный триал на 3 дня.\nВы будете получать до 3 сигналов в день."
    elif sub_status['status'] == 'trial':
        text += f" До конца триала: {sub_status['hours_left']} ч.\n📊 Сигналов сегодня: {sub_status['signals_today']}/3"
    elif sub_status['status'] == 'premium':
        text += f"✅ Подписка активна!\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text += "⚠️ У вас нет активной подписки."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "📊 Мой статус")
async def cmd_status(message: Message):
    user_id = message.from_user.id
    sub_status = await check_subscription(user_id)
    
    if sub_status['status'] == 'trial_available':
        text = "📊 <b>Ваш статус</b>\n\n Триал не активирован. Нажмите /start для активации."
    elif sub_status['status'] == 'trial':
        text = (
            f"📊 <b>Ваш статус: ТРИАЛ</b>\n\n"
            f"⏳ Осталось времени: {sub_status['hours_left']} ч.\n"
            f" Сигналов сегодня: {sub_status['signals_today']} из 3\n"
            f"📅 Триал закончится: {sub_status['end_date'].strftime('%d.%m.%Y в %H:%M')}"
        )
    elif sub_status['status'] == 'premium':
        text = (
            f"📊 <b>Ваш статус: PREMIUM</b>\n\n"
            f"✅ Подписка активна\n"
            f" Осталось дней: {sub_status['days_left']}\n"
            f" Закончится: {sub_status['end_date'].strftime('%d.%m.%Y в %H:%M')}"
        )
    else:
        text = "📊 <b>Ваш статус</b>\n\n⚠️ Подписка истекла. Продлите доступ в разделе 'Тарифы'."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "👥 Рефералы")
async def cmd_referral(message: Message):
    user_id = message.from_user.id
    # Генерируем ссылку (в будущем будем брать реф-код из БД, пока используем ID)
    ref_link = f"https://t.me/limit_trading_signals_bot?start={user_id}"
    
    text = (
        f" <b>Реферальная система</b>\n\n"
        f"Приглашайте друзей и получайте бонусы!\n\n"
        f"🔗 <b>Ваша ссылка:</b>\n{ref_link}\n\n"
        f" <b>Ваши условия:</b>\n"
        f"Если друг оплатит подписку в течение 7 дней, вы получите 50% от его подписки бесплатно!\n\n"
        f"🏆 <b>Ежемесячный конкурс:</b>\n"
        f"Топ-1 реферер месяца получает 50 USDT на счет биржи."
    )
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "💳 Тарифы и оплата")
async def cmd_tariffs(message: Message):
    text = (
        f" <b>Тарифы Limit Trading</b>\n\n"
        f" <b>1 месяц</b> — 20 USDT\n\n"
        f"🥈 <b>6 месяцев</b> — 90 USDT\n"
        f"   <i>(Экономия 30$ по сравнению с помесячной оплатой)</i>\n\n"
        f" <b>12 месяцев</b> — 200 USDT\n"
        f"   <i>(Самый выгодный! Экономия 40$)</i>\n\n"
        f"️ Оплата будет доступна в ближайшее время. Следите за обновлениями!"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text == "🏠 В главное меню")
async def cmd_back(message: Message):
    await message.answer("🏠 Главное меню:", reply_markup=get_main_menu())

# ================= СКРИПТЫ (Сканер и Мониторинг) =================

def get_current_price(symbol):
    try:
        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?symbol={symbol}-USDT"
        data = requests.get(url, headers=HEADERS, timeout=5).json()
        if data.get("code") == 0 and data.get("data"):
            return float(data["data"]["lastPrice"])
    except: pass
    
    try:
        url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
        data = requests.get(url, headers=HEADERS, timeout=5).json()
        if data.get("code") == "0" and data.get("data"):
            return float(data["data"][0]["last"])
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
                logger.info("⏳ Нет активных пользователей, ждем...")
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
                        signals_today = await get_signals_today(user_id)
                        sub_status = await check_subscription(user_id)
                        if sub_status['status'] == 'trial' and signals_today >= 3: continue
                        
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        await save_trade(user_id, sig['symbol'], sig['direction'], sig['entry'], sig['sl'], sig['tp'])
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e:
                        logger.error(f" Ошибка отправки {user_id}: {e}")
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
                        signals_today = await get_signals_today(user_id)
                        sub_status = await check_subscription(user_id)
                        if sub_status['status'] == 'trial' and signals_today >= 3: continue
                        
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        await save_trade(user_id, sig['symbol'], sig['direction'], sig['entry'], sig['sl'], sig['tp'])
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e:
                        logger.error(f"❌ Ошибка отправки {user_id}: {e}")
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
                    
                    hit_tp = False
                    hit_sl = False
                    direction = trade['direction']
                    tp = float(trade['tp'])
                    sl = float(trade['sl'])
                    entry = float(trade['entry'])
                    
                    if direction == 'LONG':
                        if current_price >= tp: hit_tp = True
                        elif current_price <= sl: hit_sl = True
                    else:
                        if current_price <= tp: hit_tp = True
                        elif current_price >= sl: hit_sl = True
                    
                    if hit_tp or hit_sl:
                        pnl = abs((tp - entry) / entry * 100) if hit_tp else -abs((sl - entry) / entry * 100)
                        status = 'hit_tp' if hit_tp else 'hit_sl'
                        result = 'win' if hit_tp else 'loss'
                        await close_trade(trade['id'], status, result, pnl)
                        
                        emoji = "🏆" if hit_tp else ""
                        title = "Сработал Тейк" if hit_tp else "Сработал Стоп"
                        msg = f"{emoji} <b>{title}: {trade['symbol']}</b>\n💰 PnL: {'+' if hit_tp else ''}{pnl:.2f}%"
                        await bot.send_message(trade['user_id'], msg, parse_mode='HTML')
                except Exception as e:
                    logger.error(f" Ошибка мониторинга: {e}")
            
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
