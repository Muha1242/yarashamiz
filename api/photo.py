"""Rasmlarni xavfsiz xizmat qiladi.

GET /api/photo?kind=let&id=<letter_id>&u=<user_id>&i=<index>&e=<exp>&sig=<hmac>
GET /api/photo?kind=mus&id=<museum_id>&u=<user_id>&i=0&e=<exp>&sig=<hmac>

Havola /api/app ichida BOT_TOKEN bilan imzolanadi; token mijozga chiqmaydi.
Faqat rasm egasi (uid) ochishi mumkin.
"""
import asyncio
import hashlib
import hmac
import os
import sys
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")


def sig_ok(kind, item_id, uid, idx, exp, sig):
    if not BOT_TOKEN or not sig or exp < int(time.time()):
        return False
    mac = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256)
    mac.update(f"{kind}:{int(item_id)}:{int(uid)}:{int(idx)}:{exp}".encode())
    return hmac.compare_digest(mac.hexdigest(), sig)


def photo_bytes(file_id):
    """Telegram file_id orqali rasm baytlarini olib keladi (token serverda)."""
    import bot as core

    async def go():
        f = await core.bot.get_file(file_id)
        url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{f.file_path}"

        def fetch():
            with urllib.request.urlopen(url, timeout=10) as resp:
                return resp.read()

        return await asyncio.to_thread(fetch)

    return asyncio.run(go())


class handler(BaseHTTPRequestHandler):
    def _send(self, code, body=b"", ctype="image/jpeg"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public,max-age=1800")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path or "").query)
        kind = (q.get("kind") or ["let"])[0]
        try:
            item_id = int((q.get("id") or ["0"])[0])
            uid = int((q.get("u") or ["0"])[0])
            idx = int((q.get("i") or ["-1"])[0])
            exp = int((q.get("e") or ["0"])[0])
        except (TypeError, ValueError):
            return self._send(400, b"bad", "text/plain")
        sig = (q.get("sig") or [""])[0]
        if not sig_ok(kind, item_id, uid, idx, exp, sig):
            return self._send(403, b"forbidden", "text/plain")
        try:
            import store as st
            file_id = None
            if kind == "mus":
                item = st.museum_get(uid, item_id)
                if not item:
                    return self._send(404, b"not found", "text/plain")
                file_id = item.get("photo", "")
            else:  # let — xatda saqlangan rasm
                L = st.letter(item_id)
                if not L or (L["sender"] != uid and L["receiver"] != uid):
                    return self._send(403, b"forbidden", "text/plain")
                photos = L.get("photos") or []
                if idx < 0 or idx >= len(photos):
                    return self._send(404, b"not found", "text/plain")
                file_id = photos[idx]
            if not file_id:
                return self._send(404, b"not found", "text/plain")
            data = photo_bytes(file_id)
        except Exception:  # noqa: BLE001
            return self._send(502, b"upstream", "text/plain")
        return self._send(200, data)
