import asyncio
import logging
import threading
import time
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from datetime import datetime

from config import (
    TG_BOT_TOKEN, ADMIN_ID,
    PRICES, DAYS, NAMES
)
from database import (
    init_db, get_or_create_user, check_subscription, activate_trial,
    add_subscription, remove_subscription, get_all_subscribers,
    get_bot_stats, get_top_referrers
)
from payment import create_payment, create_invoice
from keyboards import (
    get_main_menu, get_tariff_buttons, get_payment_choice_buttons,
    get_payment_url_buttons, get_back_to_tariffs
)
from scanner import scanner_loop, monitor_trades_loop

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

# ================= ОТПРАВКА ПОДПИСЧИКАМ =================
async def send_to_subscribers(message: str):
    """Отправляет сообщение всем активным подписчикам"""
    subscribers = get_all_subscribers()
    if not subscribers:
        logger.info("⚠️ Нет активных подписчиков")
        return
    
    for user_id in subscribers:
        try:
            await bot.send_message(user_id, message, parse_mode='HTML', disable_web_page_preview=True)
        except Exception as e:
            logger.error(f"❌ Ошибка отправки {user_id}: {e}")

# ================= ОБРАБОТЧИКИ =================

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
            f"📋 Команды:\n"
            f"/admin_stats — статистика\n"
            f"/admin_add user_id days — добавить подписку\n"
            f"/admin_remove user_id — удалить подписку"
        )
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        return
    
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] == 'none':
        activate_trial(user_id)
        text = "👋 <b>Добро пожаловать!</b>\n\nВам активирован триал на 3 дня."
    elif sub_status['status'] == 'trial':
        text = f"👋 С возвращением!\n⏳ До конца триала: {int(sub_status['hours_left'])} ч."
    elif sub_status['status'] == 'premium':
        text = f"✅ Подписка активна!\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text = "⚠️ Подписка истекла."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"📊 Мой статус", "Мой статус"}))
async def cmd_status(message: Message):
    user_id = message.from_user.id
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] == 'trial':
        text = f"📊 <b>Статус: ТРИАЛ</b>\n\n⏳ Осталось: {int(sub_status['hours_left'])} ч."
    elif sub_status['status'] == 'premium':
        text = f"📊 <b>Статус: PREMIUM</b>\n\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text = "📊 <b>Ваш статус</b>\n\n️ Подписка не активна."
        
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"👥 Рефералы", "Рефералы"}))
async def cmd_referral(message: Message):
    user_id = message.from_user.id
    ref_link = f"https://t.me/{bot.username}?start={user_id}"
    text = f"👥 <b>Реферальная система</b>\n\n🔗 <b>Ваша ссылка:</b>\n<code>{ref_link}</code>"
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"🏆 Топ рефереров", "Топ рефереров"}))
async def cmd_leaderboard(message: Message):
    top_users = get_top_referrers(5)
    if not top_users:
        text = "🏆 <b>Топ рефереров</b>\n\n🚀 Пока пусто."
    else:
        text = "🏆 <b>Топ рефереров</b>\n\n"
        medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
        for i, user in enumerate(top_users):
            text += f"{medals[i]} User {user['user_id']} — {user['count']} оплат\n"
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"💳 Тарифы", "Тарифы"}))
async def cmd_tariffs(message: Message):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$\n\n"
        f"💳 <b>12 месяцев</b> — 200$\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"💳 Оплата картой в рублях?\n"
        f"Пишите: <a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_tariff_buttons(), disable_web_page_preview=True)

# ================= INLINE КНОПКИ =================

@dp.callback_query(F.data.startswith("tariff_"))
async def cb_select_tariff(callback: CallbackQuery):
    plan = callback.data.replace("tariff_", "")
    text = f"💳 <b>Вы выбрали: {NAMES[plan]}</b>\n💰 Стоимость: {PRICES[plan]}$\n\nВыберите способ оплаты:"
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_choice_buttons(plan))
    await callback.answer()

@dp.callback_query(F.data == "back_to_tariffs")
async def cb_back_to_tariffs(callback: CallbackQuery):
    text = (
        f" <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$\n\n"
        f"💳 <b>12 месяцев</b> — 200$\n"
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
        await callback.message.edit_text(f" Ошибка: {result['error']}", parse_mode='HTML')
        return
    
    text = (
        f"💳 <b>Оплата USDT (TRC-20)</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: <b>{result['pay_amount']} USDT</b>\n\n"
        f"📍 <b>Адрес:</b>\n"
        f"<code>{result['pay_address']}</code>\n\n"
        f"⚠️ Отправляйте ТОЧНУЮ сумму в сети TRC-20."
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
        f"🌐 <b>Оплата через NOWPayments</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {PRICES[plan]}$\n\n"
        f"Нажмите кнопку ниже."
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_url_buttons(result['invoice_url']), disable_web_page_preview=True)

# ================= АДМИН =================

@dp.message(Command("admin_stats"))
async def cmd_admin_stats(message: Message):
    if message.from_user.id != ADMIN_ID: return
    stats = get_bot_stats()
    text = f"📊 <b>Статистика</b>\n\n👥 Всего: {stats['total']}\n Триалы: {stats['trial']}\n💎 Premium: {stats['premium']}"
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

# ================= ЗАПУСК =================

async def main():
    init_db()
    logger.info("✅ База данных готова")
    
    # Запуск сканера в фоне (в отдельном потоке, чтобы не блокировать бота)
    scanner_thread = threading.Thread(target=lambda: scanner_loop(send_to_subscribers), daemon=True)
    scanner_thread.start()
    
    monitor_thread = threading.Thread(target=lambda: monitor_trades_loop(send_to_subscribers), daemon=True)
    monitor_thread.start()
    
    logger.info("🚀 Сканер запущен")
    logger.info("🤖 Бот запущен")
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен")
