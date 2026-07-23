import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from config import TG_BOT_TOKEN, ADMIN_ID, MONITOR_INTERVAL_MINUTES
from database import init_db, get_or_create_user, check_subscription, activate_trial, close_db, get_all_active_users, log_signal, get_signals_today
from scanner import get_market_multi, add_indicators, find_best_signal, FALLBACK_SYMBOLS
from config import SCAN_INTERVAL_MINUTES
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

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
    
    if sub_status['status'] == 'trial_available':
        await activate_trial(user_id)
        await message.answer(
            "🎉 <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
            "Вам активирован бесплатный триал на 3 дня.\n"
            "Вы будете получать до 3 сигналов в день.",
            parse_mode='HTML'
        )
    elif sub_status['status'] == 'trial':
        await message.answer(
            f"👋 С возвращением!\n\n"
            f"⏳ До конца триала: {sub_status['hours_left']} ч.\n"
            f"📊 Сигналов сегодня: {sub_status['signals_today']}/3",
            parse_mode='HTML'
        )
    elif sub_status['status'] == 'premium':
        await message.answer(
            f"✅ <b>Подписка активна!</b>\n\n"
            f"📆 Осталось дней: {sub_status['days_left']}",
            parse_mode='HTML'
        )
    else:
        await message.answer(
            "⚠️ У вас нет активной подписки.\n\n"
            "💳 Тарифы:\n"
            "• 1 месяц — 20 USDT\n"
            "• 6 месяцев — 90 USDT\n"
            "• 12 месяцев — 200 USDT"
        )

async def scanner_loop():
    """Фоновая задача сканирования рынка"""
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
            logger.info(f"📊 Сканирую {len(symbols)} монет...")
            
            monthly_directions = {}
            logger.info("📅 Сканирую Месяц...")
            
            signals_sent_count = 0
            symbols_filtered_no_data = 0
            symbols_filtered_no_signal = 0
            
            for symbol in symbols:
                logger.info(f"  🔎 {symbol}...")
                
                df, source = get_market_multi(symbol, "1M")
                if df is None:
                    logger.info(f"    ⚠️ Отфильтровано: нет данных с биржи")
                    symbols_filtered_no_data += 1
                    continue
                
                df = add_indicators(df)
                if len(df) == 0:
                    logger.info(f"    ⚠️ Отфильтровано: нет данных после индикаторов")
                    symbols_filtered_no_data += 1
                    continue
                
                sig = find_best_signal(df, symbol, "1M", source)
                if sig is None:
                    logger.info(f"    ❌ Отфильтровано: сигнал не найден (далеко от уровней)")
                    symbols_filtered_no_signal += 1
                    continue
                
                monthly_directions[symbol] = sig['direction']
                logger.info(f"    ✅ НАЙДЕН: {sig['direction']}")
                
                for user_id in active_users:
                    try:
                        signals_today = await get_signals_today(user_id)
                        sub_status = await check_subscription(user_id)
                        
                        if sub_status['status'] == 'trial' and signals_today >= 3:
                            logger.info(f"      ⏭️ Пропущен пользователь {user_id} (лимит 3 сигнала)")
                            continue
                        
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        logger.info(f"      📤 Отправлено пользователю {user_id}")
                        
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e:
                        logger.error(f"      ❌ Ошибка отправки {user_id}: {e}")
                
                await asyncio.sleep(1.5)
                await asyncio.sleep(0.3)
            
            logger.info("📆 Сканирую Неделю...")
            
            for symbol in symbols:
                logger.info(f"  🔎 {symbol}...")
                
                df, source = get_market_multi(symbol, "1W")
                if df is None:
                    logger.info(f"    ⚠️ Отфильтровано: нет данных с биржи")
                    continue
                
                df = add_indicators(df)
                if len(df) == 0:
                    logger.info(f"    ⚠️ Отфильтровано: нет данных после индикаторов")
                    continue
                
                sig = find_best_signal(df, symbol, "1W", source)
                if sig is None:
                    logger.info(f"    ❌ Отфильтровано: сигнал не найден")
                    continue
                
                if symbol in monthly_directions and sig['direction'] != monthly_directions[symbol]:
                    logger.info(f"    ⚠️ Отфильтровано: конфликт с месячным трендом ({monthly_directions[symbol]})")
                    continue
                
                logger.info(f"    ✅ НАЙДЕН: {sig['direction']}")
                
                for user_id in active_users:
                    try:
                        signals_today = await get_signals_today(user_id)
                        sub_status = await check_subscription(user_id)
                        
                        if sub_status['status'] == 'trial' and signals_today >= 3:
                            logger.info(f"      ⏭️ Пропущен пользователь {user_id} (лимит 3 сигнала)")
                            continue
                        
                        await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                        logger.info(f"      📤 Отправлено пользователю {user_id}")
                        
                        await log_signal(user_id)
                        signals_sent_count += 1
                    except Exception as e:
                        logger.error(f"      ❌ Ошибка отправки {user_id}: {e}")
                
                await asyncio.sleep(1.5)
                await asyncio.sleep(0.3)
            
            logger.info(f"\n📊 ИТОГИ ЦИКЛА:")
            logger.info(f"  ✅ Отправлено сигналов: {signals_sent_count}")
            logger.info(f"  ⚠️ Отфильтровано (нет данных): {symbols_filtered_no_data}")
            logger.info(f"  ❌ Отфильтровано (нет сигнала): {symbols_filtered_no_signal}")
            logger.info(f"\n⏳ Следующий цикл через {SCAN_INTERVAL_MINUTES} мин\n")
            await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
            
        except Exception as e:
            logger.error(f"❌ Ошибка сканера: {e}")
            await asyncio.sleep(60)

# ================= НОВАЯ ФУНКЦИЯ: МОНИТОРИНГ ТЕЙК/СТОП =================
async def monitor_trades():
    """Фоновая задача мониторинга сделок"""
    logger.info("🔍 Мониторинг сделок запущен (проверка каждые 2 минуты)")
    
    while True:
        try:
            # Получаем все активные сделки из базы данных
            async with pool.acquire() as conn:
                active_trades = await conn.fetch('''
                    SELECT * FROM active_trades 
                    WHERE status = 'active'
                ''')
            
            for trade in active_trades:
                try:
                    user_id = trade['user_id']
                    symbol = trade['symbol']
                    direction = trade['direction']
                    entry_price = trade['entry']
                    sl = trade['sl']
                    tp = trade['tp']
                    
                    # Получаем текущую цену с биржи
                    current_price = None
                    _, source = get_market_multi(symbol, "1W")
                    if source == "BingX":
                        try:
                            url = f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?symbol={symbol}-USDT"
                            data = requests.get(url, timeout=5).json()
                            if data.get("code") == 0 and data.get("data"):
                                current_price = float(data["data"]["lastPrice"])
                        except:
                            pass
                    
                    # Если не удалось получить цену с BingX, пробуем OKX
                    if current_price is None:
                        try:
                            url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
                            data = requests.get(url, timeout=5).json()
                            if data.get("code") == "0" and data.get("data"):
                                current_price = float(data["data"][0]["last"])
                        except:
                            pass
                    
                    # Если не удалось получить цену, пропускаем
                    if current_price is None:
                        logger.info(f"  ⚠️ Не удалось получить цену для {symbol}")
                        continue
                    
                    # Проверяем условия срабатывания
                    hit_tp = False
                    hit_sl = False
                    
                    if direction == 'LONG':
                        if current_price >= tp:
                            hit_tp = True
                        elif current_price <= sl:
                            hit_sl = True
                    else:  # SHORT
                        if current_price <= tp:
                            hit_tp = True
                        elif current_price >= sl:
                            hit_sl = True
                    
                    # Обрабатываем срабатывание
                    if hit_tp or hit_sl:
                        # Обновляем статус сделки в базе
                        status = 'hit_tp' if hit_tp else 'hit_sl'
                        result = 'win' if hit_tp else 'loss'
                        pnl = (abs(tp - entry_price) / entry_price * 100) if hit_tp else (-abs(sl - entry_price) / entry_price * 100)
                        
                        async with pool.acquire() as conn:
                            await conn.execute('''
                                UPDATE active_trades
                                SET status = $1, result = $2, pnl_percent = $3, closed_at = NOW()
                                WHERE id = $4
                            ''', status, result, pnl, trade['id'])
                        
                        # Отправляем уведомление пользователю
                        message = (
                            f"{'🏆' if hit_tp else '🛑'} <b>Сработал {'Тейк' if hit_tp else 'Стоп'}: {symbol}</b>\n"
                            f"💰 PnL: {'+' if hit_tp else ''}{pnl:.1f}%\n"
                            f"📍 Вход: ${entry_price:.8f}\n"
                            f"🛡️ Стоп: ${sl:.8f}\n"
                            f"🎯 Тейк: ${tp:.8f}"
                        )
                        
                        try:
                            await bot.send_message(user_id, message, parse_mode='HTML')
                            logger.info(f"  ✅ Уведомление отправлено пользователю {user_id} для {symbol}")
                        except Exception as e:
                            logger.error(f"  ❌ Ошибка отправки уведомления {user_id}: {e}")
                    
                except Exception as e:
                    logger.error(f"  ❌ Ошибка мониторинга сделки {trade['id']}: {e}")
            
            logger.info(f"⏰ Следующая проверка через {MONITOR_INTERVAL_MINUTES} мин")
            await asyncio.sleep(MONITOR_INTERVAL_MINUTES * 60)
            
        except Exception as e:
            logger.error(f"❌ Ошибка мониторинга: {e}")
            await asyncio.sleep(60)

async def main():
    # Инициализируем БД
    await init_db()
    
    # Запускаем фоновые задачи
    asyncio.create_task(scanner_loop())
    asyncio.create_task(monitor_trades())
    
    # Запускаем бота
    logger.info("🤖 Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен")
    finally:
        asyncio.run(close_db())
