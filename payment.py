import requests
import logging
from config import NOWPAYMENTS_API_KEY

logger = logging.getLogger(__name__)

NOWPAYMENTS_BASE_URL = "https://api.nowpayments.io/v1"

HEADERS = {
    "x-api-key": NOWPAYMENTS_API_KEY,
    "Content-Type": "application/json"
}

PRICES = {
    "1m": 20,
    "6m": 90,
    "12m": 200
}

DAYS = {
    "1m": 30,
    "6m": 180,
    "12m": 365
}

NAMES = {
    "1m": "1 месяц",
    "6m": "6 месяцев",
    "12m": "12 месяцев"
}

async def create_invoice(user_id: int, plan: str) -> dict:
    """Создать инвойс в NOWPayments (только крипта)"""
    price_usd = PRICES.get(plan)
    if not price_usd:
        return {"error": "Неизвестный тариф"}
    
    payload = {
        "price_amount": price_usd,
        "price_currency": "usd",
        "pay_currency": "usdttrc20",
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
            return {
                "payment_id": data.get("payment_id"), 
                "invoice_url": data.get("invoice_url"),
                "pay_amount": data.get("pay_amount")
            }
        else:
            error_msg = data.get("message", "Неизвестная ошибка")
            logger.error(f"❌ Ошибка создания инвойса: {error_msg}")
            return {"error": error_msg}
    
    except Exception as e:
        logger.error(f"❌ Исключение при создании инвойса: {e}")
        return {"error": str(e)}
