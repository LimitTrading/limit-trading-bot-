import requests
import logging
from config import NOWPAYMENTS_API_KEY

logger = logging.getLogger(__name__)

NOWPAYMENTS_BASE_URL = "https://api.nowpayments.io/v1"

HEADERS = {
    "x-api-key": NOWPAYMENTS_API_KEY,
    "Content-Type": "application/json"
}

# Цены тарифов в USD
PRICES = {
    "1m": 20,
    "6m": 90,
    "12m": 200
}

# Количество дней для каждого тарифа
DAYS = {
    "1m": 30,
    "6m": 180,
    "12m": 365
}

# Названия тарифов
NAMES = {
    "1m": "1 месяц",
    "6m": "6 месяцев",
    "12m": "12 месяцев"
}

async def create_invoice(user_id: int, plan: str, payment_method: str) -> dict:
    """
    Создать инвойс в NOWPayments
    
    payment_method: 'card' (рубли) или 'crypto' (крипта)
    """
    price_usd = PRICES.get(plan)
    if not price_usd:
        return {"error": "Неизвестный тариф"}
    
    # Определяем валюту оплаты
    if payment_method == "card":
        # Для карт NOWPayments сам покажет рубли клиенту
        currency = "usd"
    else:
        # Для крипты используем USDT TRC-20
        currency = "usdttrc20"
    
    payload = {
        "price_amount": price_usd,
        "price_currency": "usd",
        "pay_currency": currency,
        "order_id": f"user_{user_id}_plan_{plan}",
        "order_description": f"Подписка Limit Trading Bot - {NAMES[plan]}",
        "ipn_callback_url": "https://limit-trading-bot-production.up.railway.app/webhook",
        "success_url": "https://t.me/limit_trading_signals_bot",
        "cancel_url": "https://t.me/limit_trading_signals_bot"
    }
    
    try:
        response = requests.post(
            f"{NOWPAYMENTS_BASE_URL}/payment",
            headers=HEADERS,
            json=payload,
            timeout=10
        )
        data = response.json()
        
        if response.status_code in [200, 201]:
            payment_id = data.get("payment_id")
            invoice_url = data.get("invoice_url")
            pay_amount = data.get("pay_amount")
            
            logger.info(f"✅ Инвойс создан: payment_id={payment_id}, user={user_id}, plan={plan}")
            return {
                "payment_id": payment_id, 
                "invoice_url": invoice_url,
                "pay_amount": pay_amount
            }
        else:
            error_msg = data.get("message", "Неизвестная ошибка")
            logger.error(f"❌ Ошибка создания инвойса: {error_msg}")
            return {"error": error_msg}
    
    except Exception as e:
        logger.error(f"❌ Исключение при создании инвойса: {e}")
        return {"error": str(e)}

async def check_payment_status(payment_id: str) -> dict:
    """Проверить статус платежа"""
    try:
        response = requests.get(
            f"{NOWPAYMENTS_BASE_URL}/payment/{payment_id}",
            headers=HEADERS,
            timeout=10
        )
        data = response.json()
        
        if response.status_code == 200:
            return {
                "status": data.get("payment_status"),
                "pay_amount": data.get("pay_amount"),
                "actually_paid": data.get("actually_paid"),
                "pay_currency": data.get("pay_currency")
            }
        return {"status": "unknown"}
    
    except Exception as e:
        logger.error(f"❌ Ошибка проверки статуса: {e}")
        return {"status": "error"}
