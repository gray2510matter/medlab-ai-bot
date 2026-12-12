"""Обработчик входящих команд Telegram-бота MedLab Health OS (DEV_BOT_TOKEN).

Поддерживает как лёгкий фоновый long-polling в lifespan FastAPI (без конфликтов и
лишнего потребления памяти на Render Free), так и входящий webhook `/api/telegram/webhook`.
Обрабатывает `/start` (включая deep-link `/start notify`), отправляет приветствие,
короткое пояснение отличий MedLab Health OS от старого чат-бота MedLab AI и кнопку
открытия Mini App.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import httpx
from sqlalchemy import or_, select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import User

log = logging.getLogger("health_os.bot")

BOT_START_MESSAGES: dict[str, dict[str, str]] = {
    "kk": {
        "welcome": (
            "MedLab Health OS жүйесіне қош келдіңіз.\n\n"
            "Бұрынғы MedLab AI чат-ботынан айырмашылығы — мұнда тек жеке бланкілерді талдау емес, "
            "күн күнделігі, 37 зертханалық көрсеткіштің динамикасы, тапшылық ықтималдығын бағалау, "
            "қайта тапсыру бақылауы және дербес ЖИ-Ассистент бір қосымшада біріктірілген.\n\n"
            "Қосымшаны ашу үшін төмендегі батырманы басыңыз."
        ),
        "notify_connected": (
            "\n\nTelegram хабарламалары белсендірілді — жеке еске салғыштар мен бақылау мерзімдері осы чатқа келеді."
        ),
        "open_btn": "MedLab Health OS ашу",
    },
    "ru": {
        "welcome": (
            "Добро пожаловать в MedLab Health OS.\n\n"
            "В отличие от прежнего чат-бота MedLab AI, который только расшифровывал отдельные бланки в переписке, "
            "MedLab Health OS — это полноценное приложение с дневником дня, динамикой 37 показателей анализов, "
            "оценкой рисков дефицитов, контролем пересдачи и персональным ИИ-Ассистентом.\n\n"
            "Нажмите кнопку ниже, чтобы открыть приложение."
        ),
        "notify_connected": (
            "\n\nУведомления в Telegram подключены — личные напоминания и сроки пересдачи будут приходить в этот чат."
        ),
        "open_btn": "Открыть MedLab Health OS",
    },
    "en": {
        "welcome": (
            "Welcome to MedLab Health OS.\n\n"
            "Unlike the previous MedLab AI chat bot that only decoded individual lab sheets in chat, "
            "MedLab Health OS is a full Mini App with a daily diary, 37-biomarker lab tracking, "
            "deficiency risk estimates, retest reminders, and a personalized AI Assistant.\n\n"
            "Tap the button below to open the app."
        ),
        "notify_connected": (
            "\n\nTelegram notifications are now enabled — your personal reminders and retest alerts will arrive in this chat."
        ),
        "open_btn": "Open MedLab Health OS",
    },
}


def resolve_mini_app_url() -> str:
    """Возвращает HTTPS URL для кнопки открытия Mini App (MINI_APP_URL или RENDER_EXTERNAL_URL)."""
    configured = (settings.mini_app_url or "").strip().rstrip("/")
    if configured.startswith("https://"):
        return configured

    render_url = (os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if render_url.startswith("https://"):
        return render_url

    return configured


def _resolve_lang_from_code(lang_code: str | None) -> str:
    low = (lang_code or "").strip().lower()
    if low.startswith("ru"):
        return "ru"
    if low.startswith("en"):
        return "en"
    if low.startswith("kk") or low.startswith("kz"):
        return "kk"
    return "ru"


async def _resolve_user_lang(telegram_id: int | None, tg_lang_code: str | None) -> str:
    """Если профиль пользователя уже есть в БД — берём его язык, иначе язык Telegram-клиента."""
    if telegram_id:
        try:
            async with AsyncSessionLocal() as db:
                user = await db.scalar(
                    select(User).where(or_(User.telegram_id == telegram_id, User.id == telegram_id))
                )
                if user and user.lang in BOT_START_MESSAGES:
                    return user.lang
        except Exception as exc:
            log.debug("Bot lang lookup skipped for tg_id=%s: %s", telegram_id, exc)
    return _resolve_lang_from_code(tg_lang_code)


def _build_start_payload(chat_id: int, lang: str, is_notify_link: bool = False) -> dict[str, Any]:
    lk = lang if lang in BOT_START_MESSAGES else "ru"
    texts = BOT_START_MESSAGES[lk]
    body_text = texts["welcome"] + (texts["notify_connected"] if is_notify_link else "")

    payload: dict[str, Any] = {
        "chat_id": int(chat_id),
        "text": body_text,
        "disable_web_page_preview": True,
    }

    app_url = resolve_mini_app_url()
    if app_url.startswith("https://"):
        payload["reply_markup"] = {
            "inline_keyboard": [
                [
                    {
                        "text": texts["open_btn"],
                        "web_app": {"url": app_url},
                    }
                ]
            ]
        }
    elif app_url.startswith("http://"):
        payload["text"] = f"{body_text}\n\n{app_url}"

    return payload


async def _send_bot_api(client: httpx.AsyncClient, token: str, method: str, json_body: dict[str, Any]) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    resp = await client.post(url, json=json_body)
    try:
        return resp.json()
    except Exception:
        return {"ok": False, "status_code": resp.status_code}


async def process_telegram_update(update: dict[str, Any], client: httpx.AsyncClient | None = None) -> bool:
    """Обрабатывает одно входящее обновление Telegram Bot API (команда /start и базовые сообщения)."""
    token = settings.effective_bot_token
    if not token or not isinstance(update, dict):
        return False

    message = update.get("message")
    if not isinstance(message, dict):
        return False

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id or chat.get("type") != "private":
        return False

    raw_text = str(message.get("text") or "").strip()
    if not raw_text:
        return False

    from_user = message.get("from") or {}
    tg_user_id = from_user.get("id")
    tg_lang_code = from_user.get("language_code")

    cmd_head = raw_text.split()[0].lower()
    is_start = cmd_head == "/start" or cmd_head.startswith("/start@")
    is_help = cmd_head == "/help" or cmd_head.startswith("/help@")

    # Реагируем на /start, /help и любые обычные сообщения в личке бота приглашением открыть Mini App
    if not (is_start or is_help or not raw_text.startswith("/")):
        return False

    arg = raw_text.split(maxsplit=1)[1].strip().lower() if len(raw_text.split(maxsplit=1)) > 1 else ""
    is_notify_link = is_start and arg.startswith("notify")
    lang = await _resolve_user_lang(int(tg_user_id) if tg_user_id else None, tg_lang_code)
    payload = _build_start_payload(int(chat_id), lang, is_notify_link=is_notify_link)

    own_client = client is None
    http_client = client or httpx.AsyncClient(timeout=10.0)
    try:
        res = await _send_bot_api(http_client, token, "sendMessage", payload)
        if not res.get("ok"):
            log.warning("Bot sendMessage error for chat_id=%s: %s", chat_id, res.get("description"))
            return False
        return True
    except Exception as exc:
        log.warning("Bot sendMessage failed for chat_id=%s: %s", chat_id, exc)
        return False
    finally:
        if own_client:
            await http_client.aclose()


async def telegram_bot_polling_loop() -> None:
    """Лёгкий фоновый long-polling Telegram Bot API для обработки /start в DEV-боте MedLab Health OS."""
    token = settings.effective_bot_token
    if not token:
        log.info("Telegram bot polling skipped: BOT_TOKEN / DEV_BOT_TOKEN is not configured.")
        return

    # Небольшая пауза при старте процесса, чтобы uvicorn успел поднять порт
    await asyncio.sleep(2.0)

    offset = 0
    conflict_logged = False
    base_url = f"https://api.telegram.org/bot{token}"

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            # Если на боте висит старый webhook (не наш) — снимаем его для корректного getUpdates
            try:
                wh_resp = await client.get(f"{base_url}/getWebhookInfo", timeout=8.0)
                if wh_resp.status_code == 200:
                    wh_info = (wh_resp.json() or {}).get("result") or {}
                    wh_url = str(wh_info.get("url") or "").strip()
                    if wh_url and "/api/telegram/webhook" in wh_url:
                        log.info("Telegram bot webhook is already configured (%s); skipping polling.", wh_url)
                        return
                    if wh_url:
                        await client.post(
                            f"{base_url}/deleteWebhook",
                            json={"drop_pending_updates": False},
                            timeout=8.0,
                        )
            except Exception as exc:
                log.debug("Telegram webhook check skipped (offline or restricted): %s", exc)

            # Регистрируем команду /start в меню команд бота (некритично при сбое сети)
            try:
                await client.post(
                    f"{base_url}/setMyCommands",
                    json={
                        "commands": [
                            {"command": "start", "description": "Открыть MedLab Health OS"},
                        ]
                    },
                    timeout=8.0,
                )
            except Exception:
                pass

            while True:
                try:
                    resp = await client.get(
                        f"{base_url}/getUpdates",
                        params={
                            "offset": offset,
                            "timeout": 25,
                            "allowed_updates": '["message"]',
                        },
                        timeout=32.0,
                    )
                    if resp.status_code == 409:
                        if not conflict_logged:
                            log.warning(
                                "Telegram polling 409 Conflict (another instance active); retrying in 10s."
                            )
                            conflict_logged = True
                        await asyncio.sleep(10.0)
                        continue

                    conflict_logged = False
                    if resp.status_code != 200:
                        await asyncio.sleep(5.0)
                        continue

                    data = resp.json()
                    updates = data.get("result") or []
                    for upd in updates:
                        upd_id = upd.get("update_id")
                        if isinstance(upd_id, int):
                            offset = max(offset, upd_id + 1)
                        try:
                            await process_telegram_update(upd, client=client)
                        except Exception as inner_exc:
                            log.warning("Failed to handle Telegram update %s: %s", upd_id, inner_exc)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    log.debug("Telegram polling loop retry after error: %s", exc)
                    await asyncio.sleep(10.0)
    except asyncio.CancelledError:
        log.info("Telegram bot polling stopped cleanly.")
        raise
