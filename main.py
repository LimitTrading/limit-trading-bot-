import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from config import TG_BOT_TOKEN, ADMIN_ID
from database import init_db, get_or_create_user, check_subscription, activate_trial, close_db, get_all_active_users
from scanner import get_market_multi, add_indicators, find_best_signal, FALLBACK_SYMBOLS
from config import SCAN_INTERVAL_MINUTES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Проверяем, есть ли реферальный код в ссылке
    args = message.text.split()
    referred_by = None
    if len(args) > 1:
        try:
            referred_by = int(args[1])
        except:
            pass
    
    # Создаем или получаем пользователя
    user = await get_or_create_user(user_id, username, referred_by)
    
    # Проверяем статус подписки
    sub_status = await check_subscription(user_id)
    
    if sub_status['status'] == 'trial_available':
        # Активируем триал
        await activate_trial(user_id)
        await message.answer(
            "🎉 <b>Добро пожаловать в Limit Trading Bot!</b>\n\n"
            "Вам активирован бесплатный триал на 3 дня.\n"
            "Вы будете получать до 3 сигналов в день.\n\n"
            "Первый сигнал придет в течение 15 минут."
        )
    elif sub_status['status'] == 'trial':
        hours_left = sub_status['hours_left']
        signals_left = sub_status['signals_limit'] - sub_status['signals_today']
        await message.answer(
            f"👋 С возвращением!\n\n"
            f"⏳ До конца триала: {hours_left} ч.\n"
            f"📊 Сигналов сегодня: {sub_status['signals_today']}/3\n\n"
            f"Следующий сигнал придет в течение 15 минут."
        )
    elif sub_status['status'] == 'premium':
        days_left = sub_status['days_left']
        await message.answer(
            f"✅ <b>Подписка активна!</b>\n\n"
            f"📆 Осталось дней: {days_left}\n\n"
            f"Следующий сигнал придет в течение 15 минут."
        )
    else:
        await message.answer(
            "⚠️ У вас нет активной подписки.\n\n"
            "💳 Тарифы:\n"
            "• 1 месяц — 20 USDT\n"
            "• 6 месяцев — 90 USDT\n"
            "• 12 месяцев — 200 USDT\n\n"
            "Оплата скоро будет доступна."
        )

async def scanner_loop():
    """Фоновая задача сканирования рынка"""
    await asyncio.sleep(10)  # Ждем запуска бота
    logger.info("🚀 Сканер запущен")
    
    while True:
        try:
            # Получаем всех активных пользователей
            active_users = await get_all_active_users()
            logger.info(f"📊 Активных пользователей: {len(active_users)}")
            
            if len(active_users) == 0:
                logger.info("⏳ Нет активных пользователей, ждем...")
                await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
                continue
            
            # Сканируем рынок
            for symbol in FALLBACK_SYMBOLS[:10]:  # Пока только первые 10 для теста
                df, source = get_market_multi(symbol, "1W")
                if df is not None:
                    df = add_indicators(df)
                    if len(df) > 0:
                        sig = find_best_signal(df, symbol, "1W", source)
                        if sig:
                            # Отправляем сигнал всем активным пользователям
                            for user_id in active_users:
                                try:
                                    await bot.send_message(user_id, sig['message'], parse_mode='HTML')
                                    logger.info(f"✅ Сигнал отправлен пользователю {user_id}")
                                except Exception as e:
                                    logger.error(f"❌ Ошибка отправки {user_id}: {e}")
                            
                            await asyncio.sleep(1)
                
                await asyncio.sleep(0.5)
            
            logger.info(f"⏳ Следующий цикл через {SCAN_INTERVAL_MINUTES} мин")
            await asyncio.sleep(SCAN_INTERVAL_MINUTES * 60)
            
        except Exception as e:
            logger.error(f"❌ Ошибка сканера: {e}")
            await asyncio.sleep(60)

async def main():
    # Инициализируем БД
    await init_db()
    
    # Запускаем сканер в фоне
    asyncio.create_task(scanner_loop())
    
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
