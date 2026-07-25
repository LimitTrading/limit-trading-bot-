import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message
from config import TG_BOT_TOKEN, ADMIN_ID
from database import init_db, get_or_create_user, check_subscription, activate_trial
from keyboards import get_main_menu

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username
    
    try:
        get_or_create_user(user_id, username)
        logger.info(f"✅ User {user_id} created/updated")
        
        sub_status = check_subscription(user_id)
        logger.info(f"📊 Subscription status: {sub_status['status']}")
        
        if sub_status['status'] == 'none':
            activate_trial(user_id)
            text = "👋 Привет! Триал активирован."
        else:
            text = f"👋 Привет! Статус: {sub_status['status']}"
        
        await message.answer(text, reply_markup=get_main_menu())
        logger.info(f"✅ Response sent to {user_id}")
        
    except Exception as e:
        logger.error(f"❌ Error in /start: {e}")
        await message.answer(f"Ошибка: {e}")

async def main():
    logger.info("🔧 Starting bot...")
    
    try:
        init_db()
        logger.info("✅ Database initialized")
    except Exception as e:
        logger.error(f" Database error: {e}")
        return
    
    logger.info("🤖 Bot polling started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info(" Bot stopped")
