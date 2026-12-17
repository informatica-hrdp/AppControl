import httpx


async def send_telegram_message(bot_token: str, chat_id: str, text: str) -> tuple[bool, str]:
    """Send a plain/HTML-formatted alert message via Telegram Bot API."""
    if not bot_token or not chat_id:
        return False, "Falta bot_token o chat_id de Telegram"

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code == 200:
            return True, "Enviado OK"
        return False, f"Telegram HTTP {resp.status_code}: {resp.text[:200]}"
    except httpx.HTTPError as exc:
        return False, f"Error de red enviando a Telegram: {exc}"
