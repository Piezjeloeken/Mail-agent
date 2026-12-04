"""Berichten sturen via de Telegram Bot API (alleen standaardbibliotheek)."""

import json
import urllib.parse
import urllib.request

MAX_LENGTE = 4000  # Telegram staat 4096 tekens toe


def _api(token, methode, data=None):
    url = f"https://api.telegram.org/bot{token}/{methode}"
    body = urllib.parse.urlencode(data).encode() if data else None
    with urllib.request.urlopen(url, data=body, timeout=30) as r:
        antwoord = json.load(r)
    if not antwoord.get("ok"):
        raise RuntimeError(f"Telegram-fout bij {methode}: {antwoord}")
    return antwoord["result"]


def stuur(token, chat_id, tekst):
    """Stuurt platte tekst; lange tekst wordt in stukken gesplitst."""
    while tekst:
        stuk, tekst = tekst[:MAX_LENGTE], tekst[MAX_LENGTE:]
        _api(token, "sendMessage", {
            "chat_id": chat_id,
            "text": stuk,
            "disable_web_page_preview": "true",
        })


def chats(token):
    """Geeft de chats terug die de bot recent een bericht stuurden (voor het chat-id)."""
    gevonden = {}
    for update in _api(token, "getUpdates"):
        bericht = update.get("message") or update.get("edited_message") or {}
        chat = bericht.get("chat")
        if chat:
            naam = chat.get("first_name") or chat.get("title") or ""
            gevonden[chat["id"]] = f"{naam} (@{chat.get('username', '-')})"
    return gevonden
