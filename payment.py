import requests
import logging
from config import NOWPAYMENTS_API_KEY, WEBHOOK_URL, PRICES, DAYS, NAMES

logger = logging.getLogger(__name__)

NOWPAYMENTS_BASE_URL = "https://api.nowpayments.io/v1"

HEADERS = {
    "x-api-key": NOWPAYMENTS_API_KEY,
    "Content-Type": "application/json"
}

def create_payment(user_id: int, plan: str) -> dict:
    """
    Создает прямой платеж (возвращает адрес кошелька для перевода)
    """
    price_usd = PRICES.get(plan)
    if not price_usd:
        return {"error": "Неизвестный тариф"}
    
    payload = {
        "price_amount": price_usd,
        "price_currency": "usd",
        "pay_currency": "usdttrc20",
        "order_id": f"user_{user_id}_plan_{plan}",
        "order_description": f"Подписка Limit Trading Bot - {NAMES[plan]}",
        "ipn_callback_url": WEBHOOK_URL,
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
                "pay_address": data.get("pay_address"),
                "pay_amount": data.get("pay_amount"),
            }
        else:
            error_msg = data.get("message", "Неизвестная ошибка API")
            logger.error(f"❌ Ошибка создания платежа: {error_msg}")
            return {"error": error_msg}
            
    except Exception as e:
        logger.error(f"❌ Исключение при создании платежа: {e}")
        return {"error": str(e)}


def create_invoice(user_id: int, plan: str) -> dict:
    """
    Создает Invoice (возвращает ссылку на страницу оплаты, где можно выбрать крипту или карту)
    """
    price_usd = PRICES.get(plan)
    if not price_usd:
        return {"error": "Неизвестный тариф"}
    
    payload = {
        "price_amount": price_usd,
        "price_currency": "usd",
        "order_id": f"user_{user_id}_plan_{plan}_invoice",
        "order_description": f"Подписка Limit Trading Bot - {NAMES[plan]}",
        "ipn_callback_url": WEBHOOK_URL,
        "success_url": "https://t.me/limit_trading_signals_bot",
        "cancel_url": "https://t.me/limit_trading_signals_bot",
        "partially_paid_url": "https://t.me/limit_trading_signals_bot"
    }
    
    try:
        response = requests.post(
            f"{NOWPAYMENTS_BASE_URL}/invoice",
            headers=HEADERS,
            json=payload,
            timeout=10
        )
        data = response.json()
        
        if response.status_code in [200, 201]:
            return {
                "invoice_id": data.get("id"),
                "invoice_url": data.get("invoice_url"),
            }
        else:
            error_msg = data.get("message", "Неизвестная ошибка API")
            logger.error(f"❌ Ошибка создания invoice: {error_msg}")
            return {"error": error_msg}
            
    except Exception as e:
        logger.error(f"❌ Исключение при создании invoice: {e}")
        return {"error": str(e)}
