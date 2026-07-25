import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiohttp import web
from datetime import datetime

from config import (
    TG_BOT_TOKEN, ADMIN_ID, WEBHOOK_URL,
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
        logger.info("⚠️ Нет активных подписчиков, сообщение не отправлено")
        return
    
    for user_id in subscribers:
        try:
            await bot.send_message(user_id, message, parse_mode='HTML', disable_web_page_preview=True)
        except Exception as e:
            logger.error(f" Ошибка отправки пользователю {user_id}: {e}")

# ================= ОБРАБОТЧИКИ КОМАНД И МЕНЮ =================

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
            f"/admin_stats — статистика бота\n"
            f"/admin_add user_id days — добавить подписку\n"
            f"/admin_remove user_id — удалить подписку\n\n"
            f"Используйте кнопки меню для навигации."
        )
        await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())
        return
    
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] == 'none':
        activate_trial(user_id)
        text = " <b>Добро пожаловать!</b>\n\nВам активирован бесплатный триал на 3 дня.\nВы будете получать сигналы в личку."
    elif sub_status['status'] == 'trial':
        text = f"👋 С возвращением!\n⏳ До конца триала: {int(sub_status['hours_left'])} ч."
    elif sub_status['status'] == 'premium':
        text = f"✅ Подписка активна!\n📆 Осталось дней: {sub_status['days_left']}"
    else:
        text = "⚠️ Подписка истекла. Продлите доступ в разделе 'Тарифы'."
    
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"📊 Мой статус", "Мой статус"}))
async def cmd_status(message: Message):
    user_id = message.from_user.id
    sub_status = check_subscription(user_id)
    
    if sub_status['status'] == 'none':
        text = "📊 <b>Ваш статус</b>\n\n⚠️ Подписка не активна."
    elif sub_status['status'] == 'trial':
        text = f"📊 <b>Статус: ТРИАЛ</b>\n\n⏳ Осталось: {int(sub_status['hours_left'])} ч.\n До: {sub_status['end_date'].strftime('%d.%m.%Y %H:%M')}"
    elif sub_status['status'] == 'premium':
        text = f"📊 <b>Статус: PREMIUM</b>\n\n📆 Осталось дней: {sub_status['days_left']}\n📅 До: {sub_status['end_date'].strftime('%d.%m.%Y')}"
    else:
        text = "📊 <b>Ваш статус</b>\n\n️ Подписка истекла."
        
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"👥 Рефералы", "Рефералы"}))
async def cmd_referral(message: Message):
    user_id = message.from_user.id
    ref_link = f"https://t.me/{bot.username}?start={user_id}"
    text = (
        f"👥 <b>Реферальная система</b>\n\n"
        f" <b>Ваша ссылка:</b>\n<code>{ref_link}</code>\n\n"
        f"💎 Если друг оплатит подписку, вы получите бонус!"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_main_menu())

@dp.message(F.text.in_({"🏆 Топ рефереров", "Топ рефереров"}))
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

@dp.message(F.text.in_({"💳 Тарифы", "Тарифы"}))
async def cmd_tariffs(message: Message):
    text = (
        f" <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$ <i>(Выгода 30$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 200$ <i>(Выгода 40$)</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"💳 Хотите оплатить картой в рублях?\n"
        f"Напишите администратору: "
        f"<a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await message.answer(text, parse_mode='HTML', reply_markup=get_tariff_buttons(), disable_web_page_preview=True)

# ================= INLINE КНОПКИ (ОПЛАТА) =================

@dp.callback_query(F.data.startswith("tariff_"))
async def cb_select_tariff(callback: CallbackQuery):
    plan = callback.data.replace("tariff_", "")
    text = (
        f"💳 <b>Вы выбрали: {NAMES[plan]}</b>\n"
        f"💰 Стоимость: {PRICES[plan]}$\n\n"
        f"Выберите способ оплаты:"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_choice_buttons(plan))
    await callback.answer()

@dp.callback_query(F.data == "back_to_tariffs")
async def cb_back_to_tariffs(callback: CallbackQuery):
    text = (
        f"💳 <b>Выберите тариф</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>1 месяц</b> — 20$\n\n"
        f"💳 <b>6 месяцев</b> — 90$ <i>(Выгода 30$)</i>\n\n"
        f"💳 <b>12 месяцев</b> — 200$ <i>(Выгода 40$)</i>\n"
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
    
    await callback.message.edit_text(" <b>Создаю ссылку...</b>", parse_mode='HTML')
    await callback.answer()
    
    result = create_invoice(user_id, plan)
    
    if "error" in result:
        await callback.message.edit_text(f"❌ Ошибка: {result['error']}", parse_mode='HTML')
        return
    
    text = (
        f" <b>Оплата через NOWPayments</b>\n\n"
        f"Тариф: {NAMES[plan]}\n"
        f"Сумма: {PRICES[plan]}$\n\n"
        f"Нажмите кнопку ниже. Там можно выбрать крипту или карту.\n\n"
        f"💳 Оплата картой в рублях?\n"
        f"Пишите админу: <a href='https://t.me/LimitTrading'>Limit Trading</a>"
    )
    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=get_payment_url_buttons(result['invoice_url']), disable_web_page_preview=True)

# ================= АДМИН ПАНЕЛЬ =================

@dp.message(Command("admin_stats"))
async def cmd_admin_stats(message: Message):
    if message.from_user.id != ADMIN_ID: return
    stats = get_bot_stats()
    text = (
        f"📊 <b>Статистика бота</b>\n\n"
        f" Всего юзеров: {stats['total']}\n"
        f"🔥 Триалов: {stats['trial']}\n"
        f"💎 Premium: {stats['premium']}"
    )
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

# ================= WEBHOOK NOWPAYMENTS =================

async def webhook_handler(request):
    try:
        data = await request.json()
        payment_status = data.get("payment_status")
        order_id = data.get("order_id")
        
        logger.info(f"📩 Webhook: status={payment_status}, order={order_id}")
        
        if payment_status in ["finished", "confirmed"]:
            parts = order_id.split("_")
            if len(parts) >= 4 and parts[0] == "user" and parts[2] == "plan":
                user_id = int(parts[1])
                plan = parts[3]
                days = DAYS.get(plan, 30)
                
                new_end = add_subscription(user_id, days)
                logger.info(f"✅ Подписка выдана: user={user_id}, plan={plan}")
                
                try:
                    await bot.send_message(
                        user_id,
                        f"✅ <b>Оплата подтверждена!</b>\n\n"
                        f"Активирована подписка: <b>{NAMES.get(plan, plan)}</b>\n"
                        f"📅 До: {new_end.strftime('%d.%m.%Y')}",
                        parse_mode='HTML'
                    )
                except Exception as e:
                    logger.error(f"Ошибка уведомления: {e}")
        
        return web.Response(text="ok")
    except Exception as e:
        logger.error(f"Ошибка webhook: {e}")
        return web.Response(text="error", status=500)

# ================= ЗАПУСК =================

async def main():
    init_db()  # ← УБРАН await, т.к. функция синхронная
    logger.info("✅ База данных готова")
    
    # Запуск фоновых задач (сканер и мониторинг)
    asyncio.create_task(scanner_loop(send_to_subscribers))
    asyncio.create_task(monitor_trades_loop(send_to_subscribers))
    
    # Запуск веб-сервера для webhook
    app = web.Application()
    app.router.add_post("/webhook", webhook_handler)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    logger.info(" Webhook сервер запущен на порту 8080")
    
    # Запуск бота
    logger.info("🤖 Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен")
