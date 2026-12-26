"""Diagnostika: qaysi muhit o'zgaruvchilari o'rnatilgani.

Ochish:  https://<loyiha>.vercel.app/api/check
Hech qanday maxfiy qiymat ko'rsatilmaydi - faqat bor/yo'q.
"""
import html as _html
import json
import os
import datetime as _dt
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler


def _html_escape(s):
    return _html.escape(str(s))


def _now_str():
    return _dt.datetime.now().strftime("%d.%m.%Y %H:%M")


def _key_ok(path: str) -> bool:
    """SETUP_KEY o'rnatilgan bo'lsa, ?s=KEY talab qilinadi."""
    expected = os.environ.get("SETUP_KEY", "")
    if not expected:
        return True
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(path or "").query)
    return (q.get("s") or [""])[0] == expected


def send_channel_telegram(text: str):
    """Texnik xabarni kanalga yuborish (CHANNEL_ID bo'lsa). Sinxron."""
    token = os.environ.get("BOT_TOKEN", "")
    channel = os.environ.get("CHANNEL_ID", "")
    if not token or not channel:
        return
    try:
        url = "https://api.telegram.org/bot" + token + "/sendMessage"
        data = urllib.parse.urlencode(
            {"chat_id": channel, "text": text, "parse_mode": "HTML"}
        ).encode()
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=8) as resp:
            resp.read()
    except Exception:  # noqa: BLE001
        pass


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path or ""
        if ("bot=1" in path or "ping=1" in path or "err" in path
                or "clear=1" in path or "stats" in path) and not _key_ok(path):
            body = json.dumps({"ok": False, "err": "unauthorized",
                               "hint": "?s=SETUP_KEY qo'shing"}).encode()
            self.send_response(401)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        redis_url = os.environ.get("REDIS_URL") or ""
        scheme = redis_url.split("://")[0] + "://" if "://" in redis_url else None

        info = {
            "BOT_TOKEN": bool(os.environ.get("BOT_TOKEN")),
            "REDIS_URL": bool(redis_url),
            "REDIS_URL_scheme": scheme,
            "WEBAPP_URL": os.environ.get("WEBAPP_URL") or None,
            "APP_URL": os.environ.get("APP_URL") or None,
            "VERCEL_PROJECT_PRODUCTION_URL": os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or None,
            "GEMINI_API_KEY": bool(os.environ.get("GEMINI_API_KEY")),
            "ADMIN_ID": bool(os.environ.get("ADMIN_ID")),
            "SETUP_KEY": bool(os.environ.get("SETUP_KEY")),
            "CRON_SECRET": bool(os.environ.get("CRON_SECRET")),
            "CHANNEL_ID": bool(os.environ.get("CHANNEL_ID")),
            "LINK_SECRET": bool(os.environ.get("LINK_SECRET")),
            "WEBHOOK_SECRET": bool(os.environ.get("WEBHOOK_SECRET")),
            "TRIAL_DAYS": os.environ.get("TRIAL_DAYS") or "3 (standart)",
            "LETTER_COOLDOWN_H": os.environ.get("LETTER_COOLDOWN_H") or "2 (standart)",
            "LETTER_DAILY_LIMIT": os.environ.get("LETTER_DAILY_LIMIT") or "3 (standart)",
            "PRICE_MONTH": os.environ.get("PRICE_MONTH") or "50 (standart)",
            "PRICE_YEAR": os.environ.get("PRICE_YEAR") or "500 (standart)",
            "PRICE_GIFT": os.environ.get("PRICE_GIFT") or "80 (standart)",
            "request_host": self.headers.get("host"),
        }
        # Maxfiyroq maydonlar (ADMIN_ID qiymati, token tafsiloti) faqat
        # ?s=SETUP_KEY bilan ko'rinadi — ochiq endpoint'da oshkor bo'lmaydi.
        if os.environ.get("SETUP_KEY") and _key_ok(self.path or ""):
            admin = os.environ.get("ADMIN_ID") or ""
            if admin:
                info["admin_id"] = admin
            token = os.environ.get("BOT_TOKEN") or ""
            info["token_bot_id"] = token.split(":", 1)[0] if ":" in token else None
            info["token_len"] = len(token)

        # Muammolarni aniqlash
        warn = []
        if not info["BOT_TOKEN"]:
            warn.append("BOT_TOKEN yo'q - bot ishlamaydi")
        if not info["REDIS_URL"]:
            warn.append("REDIS_URL yo'q - ma'lumotlar saqlanmaydi va bot yiqiladi")
        elif scheme not in ("redis://", "rediss://"):
            warn.append(f"REDIS_URL '{scheme}' bilan boshlanadi - 'rediss://' kerak "
                        "(REST manzil EMAS!)")
        elif scheme == "redis://" and ".upstash.io" in redis_url:
            warn.append("REDIS_URL 'redis://' (bitta 's'), lekin Upstash TLS talab "
                        "qiladi -> 'rediss://' qiling ('s' qo'shing)")
        if not info["WEBAPP_URL"] and not info["VERCEL_PROJECT_PRODUCTION_URL"]:
            warn.append("WEBAPP_URL yo'q - Mini App manzili aniqlanmaydi")
        if not info["SETUP_KEY"]:
            warn.append("SETUP_KEY yo'q - /api/setup va /api/check himoyalanmagan")
        info["warnings"] = warn
        info["ok"] = not warn

        # Foydalanuvchi o'sishi (ommaga chiqarishdan keyin kuzatish uchun)
        if "stats" in (self.path or ""):
            try:
                import store as _st
                info["growth"] = _st.growth_stats(30)
            except Exception as e:  # noqa: BLE001
                info["growth"] = {"error": repr(e)}

        # Oxirgi webhook xatosi (?err=1)
        if "err" in (self.path or ""):
            try:
                import redis as _r2
                rc2 = _r2.from_url(os.environ.get("REDIS_URL") or "",
                                   socket_timeout=5, decode_responses=True)
                info["last_error"] = rc2.get("ybot:lasterror")
                info["last_update"] = rc2.get("ybot:lastupdate")
                info["err_count"] = int(rc2.get("ybot:errcount") or 0)
                try:
                    at = int(rc2.get("ybot:lasterror_at") or 0)
                    if at:
                        import time as _tt
                        info["last_error_age_sec"] = int(_tt.time()) - at
                except Exception:  # noqa: BLE001
                    pass
            except Exception as e:  # noqa: BLE001
                info["last_error"] = repr(e)

        # Bot va webhook tirikligini tekshirish (?bot=1)
        # Bu Mini App "auth" xatosining sababini darhol ko'rsatadi:
        # token haqiqiy emas / webhook boshqa domenga ketgan / xato bor.
        if "bot=1" in (self.path or ""):
            try:
                base = "https://api.telegram.org/bot" + token
                with urllib.request.urlopen(base + "/getMe", timeout=8) as r:
                    me = json.loads(r.read())
                res = me.get("result") or {}
                info["getMe"] = {"ok": bool(me.get("ok")),
                                 "id": res.get("id"),
                                 "username": res.get("username"),
                                 "error": None if me.get("ok") else me.get("description")}
                with urllib.request.urlopen(base + "/getWebhookInfo", timeout=8) as r:
                    wh = json.loads(r.read()).get("result") or {}
                info["webhook"] = {k: wh.get(k) for k in (
                    "url", "pending_update_count", "last_error_message",
                    "last_error_date", "max_connections")}
                err = wh.get("last_error_message") or ""
                hint = None
                if not wh.get("url"):
                    hint = ("Webhook o'rnatilmagan — /api/setup?s=SETUP_KEY ni "
                            "bir marta oching")
                elif "Conflict" in err or "terminated by other getUpdates" in err:
                    hint = ("Boshqa joyda polling ishlayapti (lokal `python bot.py` "
                            "yoki eski server) — uni to'xtatib, /api/setup ni qayta "
                            "chaqiring")
                elif "401" in err or "Unauthorized" in err:
                    hint = "BOT_TOKEN noto'g'ri yoki revoke qilingan — yangilang"
                elif int(wh.get("pending_update_count") or 0) > 50:
                    hint = "Update'lar yig'ilib qolgan — webhook ishlamayapti, loglarni ko'ring"
                info["hint"] = hint
                info["webhook_ok"] = bool(wh.get("url")) and not err
            except Exception as e:  # noqa: BLE001
                info["getMe"] = {"ok": False, "error": repr(e)}
                info["webhook_ok"] = False

        # Monitoring: xatolar qayerdan keladi va ularni ko'rish mumkinmi
        info["monitoring"] = {
            "err_count": 0,
            "telegram_admin_alerts": bool(os.environ.get("ADMIN_ID")),
            "where": "/api/check?err=1&s=SETUP_KEY — xato matni, sanasi va soni",
            "note": ("ADMIN_ID yo'q bo'lsa Telegram xabari yuborilmaydi, "
                     "lekin xatolar shu sahifada ko'rinadi"),
        }
        try:
            import redis as _r4
            rc4 = _r4.from_url(os.environ.get("REDIS_URL") or "",
                               socket_timeout=3, decode_responses=True)
            err_count = int(rc4.get("ybot:errcount") or 0)
            info["monitoring"]["err_count"] = err_count
            last_err = rc4.get("ybot:lasterror") or ""
            # Texnik xatolik yuz berganida kanalga xabar (spammaslik: 1 soatda 1 marta)
            if err_count > 0 and last_err:
                notified = rc4.get("ybot:channel_notified")
                if notified != str(err_count):
                    send_channel_telegram(
                        "⚠️ <b>Yarashamiz botda texnik xatolik!</b>\n"
                        f"Xatolar soni: <b>{err_count}</b>\n"
                        f"Oxirgi xato: <code>{html_escape(last_err)[:300]}</code>\n"
                        f"Vaqti: <i>{_now_str()}</i>"
                    )
                    rc4.set("ybot:channel_notified", str(err_count), ex=3600)
        except Exception:  # noqa: BLE001
            pass

        # Oxirgi xatoni tozalash (?clear=1) — test qilish uchun
        if "clear=1" in (self.path or ""):
            try:
                import redis as _r3
                rc3 = _r3.from_url(os.environ.get("REDIS_URL") or "",
                                   socket_timeout=5, decode_responses=True)
                rc3.delete("ybot:lasterror")
                rc3.delete("ybot:lasterror_at")
                rc3.delete("ybot:errcount")
                info["cleared"] = True
            except Exception as e:  # noqa: BLE001
                info["cleared"] = False
                info["clear_error"] = repr(e)

        # Redis kechikishini olchash (?ping=1)
        if "ping" in (self.path or ""):
            try:
                import time as _t
                import redis as _r
                url = os.environ.get("REDIS_URL") or ""
                t0 = _t.time()
                rc = _r.from_url(url, socket_timeout=10, decode_responses=True)
                rc.ping()
                first = round((_t.time() - t0) * 1000)
                times = []
                for _ in range(3):
                    t1 = _t.time()
                    rc.ping()
                    times.append(round((_t.time() - t1) * 1000))
                info["redis_ms"] = {"connect_first": first, "ping": times}
            except Exception as e:  # noqa: BLE001
                info["redis_ms"] = {"error": repr(e)}

        body = json.dumps(info, ensure_ascii=False, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.do_GET()

    def log_message(self, *args) -> None:
        pass
