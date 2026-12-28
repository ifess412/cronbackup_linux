import logging
import requests

def send_tg_message(text, tg_bot_on, tg_bot_token, tg_chat_id):
    """Надсилання повідомлення в Telegram з ігноруванням системних проксі"""
    if str(tg_bot_on).strip() == 'True':
        # Виправлено URL: додано api. та /bot перед токеном
        # url = f"https://telegram.org{tg_bot_token}/sendMessage"
        url = f"https://api.telegram.org/bot{tg_bot_token}/sendMessage"
        payload = {
            "chat_id": tg_chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
        try:
            response = requests.post(url, json=payload, proxies={"http": None, "https": None}, timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logging.error(f"Не вдалося надіслати сповіщення в Telegram: {e}")
    else:
        logging.info(f"[{tg_bot_on}] Надсилання повідомлення в Telegram вимкнено")
