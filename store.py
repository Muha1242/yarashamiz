"""Yarashamiz v3.1 (Vercel/webhook) — ma'lumotlar qatlami: Upstash Redis.

v3.1 qo'shimchalari:
- "kq" (Kunlik savol) o'yini
- admin uchun statistika (admin_stats)
- juftlik/premium hisoblagichlari
"""
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import time
from contextlib import contextmanager

import redis

# REDIS_URL muhitda yo'q bo'lsa ham import vaqtida KeyError chiqmasin —
# aks holda Vercel build/render butunlay to'xtaydi. Yo'qligi /api/check
# orqali aniq ko'rsatiladi.
REDIS_URL = os.environ.get("REDIS_URL", "")
r = redis.from_url(
    REDIS_URL or "redis://127.0.0.1:6379/0", decode_responses=True,
    socket_timeout=5, socket_connect_timeout=5,
    retry_on_timeout=True, health_check_interval=30)

# Server (Vercel) UTC'da ishlaydi, foydalanuvchilar esa O'zbekistonda (UTC+5).
# Kunlik savol / seriya / eslatmalar mahalliy vaqt bo'yicha hisoblanishi kerak.
TZ_OFFSET = int(os.environ.get("TZ_OFFSET", "5"))


def now():
    """Mahalliy (Toshkent) vaqt."""
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=TZ_OFFSET)


def today():
    """Mahalliy sana (YYYY-MM-DD)."""
    return now().date().isoformat()


def day_start_ts():
    """Mahalliy yarim tun (epoch soniyada) — kunlik limit uchun."""
    local_midnight = now().replace(hour=0, minute=0, second=0, microsecond=0)
    return int((local_midnight - dt.timedelta(hours=TZ_OFFSET)).timestamp())

GAMES = {
    # --- bepul ---
    "ab": {"name": "A yoki B", "n": 5, "mode": "guess"},
    "wh": {"name": "Kim ko'proq?", "n": 5, "mode": "match"},
    "ms": {"name": "Kunlik missiya", "n": 1, "mode": "mission"},
    "kq": {"name": "💬 Kunlik savol", "n": 1, "mode": "talk"},
    "nhi": {"name": "🙈 Men hech qachon...", "n": 5, "mode": "match"},
    "fin": {"name": "✍️ Gapni tugat", "n": 1, "mode": "talk"},
    # yangi bepul o'yinlar
    "tl": {"name": "🕵️ Ikki haqiqat, bitta yolg'on", "n": 5, "mode": "match"},
    "f5": {"name": "⏱ 5 soniya qoidasi", "n": 1, "mode": "mission"},
    "hs": {"name": "🎨 Ichki dunyo", "n": 5, "mode": "match"},
    # --- premium 💎 ---
    "qz": {"name": "Sevgi kvizi", "n": 6, "mode": "match", "prem": True},
    "wyr": {"name": "🤔 Nima bo'lardi?", "n": 5, "mode": "match", "prem": True},
    "td": {"name": "🎭 Haqiqat yoki jasorat", "n": 1, "mode": "mission",
           "prem": True},
    "deep": {"name": "💞 Chuqur savollar", "n": 1, "mode": "talk", "prem": True},
    "comp": {"name": "🧩 Moslik testi", "n": 6, "mode": "match", "prem": True},
    # yangi premium o'yinlar
    "hot": {"name": "🔥 Qiziqarli fikrlar", "n": 6, "mode": "match", "prem": True},
    "date": {"name": "🗓 Keyingi sana", "n": 1, "mode": "talk", "prem": True},
    "goal": {"name": "🎯 Orzumiz", "n": 1, "mode": "talk", "prem": True},
    "pf": {"name": "💫 Kelajak farqi", "n": 6, "mode": "match", "prem": True},
}


def _pid(a, b):
    return f"{min(a, b)}:{max(a, b)}"


# ------------------------------- JUFTLIK --------------------------------
def pair_of(u):
    """(pid, a, b) yoki None."""
    m = r.get(f"mate:{u}")
    if not m:
        return None
    try:
        o = int(m)
    except (TypeError, ValueError):
        return None
    return (_pid(u, o), u, o)


def set_name(u, name):
    """Profil ismi (juftlikka ko'rsatish uchun)."""
    name = (name or "").strip()[:40]
    if name:
        r.set(f"name:{u}", name)


def other(p, u):
    return p[2] if p[1] == u else p[1]


def add_pair(a, b):
    r.set(f"mate:{a}", b)
    r.set(f"mate:{b}", a)
    r.set(f"mets:{_pid(a, b)}", int(time.time()))
    if r.set(f"pairdone:{_pid(a, b)}", 1, nx=True):   # har juftlik bir marta
        r.incr("cnt:pairs")
        r.incr(f"cnt:pairs:{today()}")


def pair_ts(a, b):
    return int(r.get(f"mets:{_pid(a, b)}") or 0)


def add_pts(pid, pts):
    r.incrby(f"pts:{pid}", pts)


def get_pts(pid):
    return int(r.get(f"pts:{pid}") or 0)


# -------------------------------- XATLAR --------------------------------
MAX_MEMORY_PHOTOS = 5          # «Bizning xotira» uchun eng ko'p rasm
MEMORY_TEXT_MAX = 600


def add_letter(sender, text, offers, theme, anon=False, media="", media_title="",
               stamp="", seal="", memory="", photos=""):
    """Xat yaratadi.

    anon=True — yashirin xat (yuboruvchi nomi ko'rinmaydi, premium).
    media/media_title — premium "video xat" havolasi.
    stamp/seal — bezak: emoji pechat va muhr rangi (ixtiyoriy).
    memory/photos — «Bizning xotira»: voqea matni va Telegram rasm file_id'lari.
    """
    lid = r.incr("seq:letters")
    if isinstance(photos, str):
        try:
            photos = json.loads(photos or "[]")
        except Exception:  # noqa: BLE001
            photos = []
    photos = [str(x) for x in (photos or []) if x][:MAX_MEMORY_PHOTOS]
    r.hset(f"letter:{lid}", mapping={
        "sender": sender, "text": text, "offers": json.dumps(offers),
        "theme": theme, "ts": int(time.time()), "receiver": "", "thn": 0,
        "anon": 1 if anon else 0,
        "media": str(media or "")[:500], "media_title": str(media_title or "")[:60],
        "stamp": str(stamp or "")[:8], "seal": str(seal or "")[:12],
        "memory": str(memory or "")[:600], "photos": json.dumps(photos)})
    r.sadd(f"mine:{sender}", lid)
    r.incr(f"cnt:letters:{today()}")
    try:                                 # cooldown uchun oxirgi xat vaqti
        r.set(f"lts:{sender}", int(time.time()), ex=7 * 86400)
    except Exception:  # noqa: BLE001
        pass
    return lid


def letter(lid):
    if lid is None or lid == "":
        return None
    d = r.hgetall(f"letter:{lid}")
    if not d or "sender" not in d:
        return None
    try:
        offers = json.loads(d.get("offers") or "[]")
    except Exception:  # noqa: BLE001
        offers = []
    try:
        photos = json.loads(d.get("photos") or "[]")
    except Exception:  # noqa: BLE001
        photos = []
    return {"id": int(lid), "sender": int(d["sender"]), "text": d.get("text", ""),
            "offers": offers, "theme": d.get("theme") or "classic",
            "ts": int(d.get("ts") or 0), "receiver": int(d.get("receiver") or 0),
            "thn": int(d.get("thn") or 0), "anon": int(d.get("anon") or 0),
            "media": d.get("media") or "", "media_title": d.get("media_title") or "",
            "stamp": d.get("stamp") or "", "seal": d.get("seal") or "",
            "memory": d.get("memory") or "", "photos": photos}


def set_receiver(lid, u):
    r.hset(f"letter:{lid}", "receiver", u)
    r.sadd(f"got:{u}", lid)


THEME_LIMIT = 3

# Xotiralar arxivi limiti (premium cheklovi)
LIBRARY_FREE = 10         # bepul foydalanuvchi uchun saqlanadigan xatlar
LIBRARY_PREMIUM = 100     # premium — deyarli cheksiz


def set_theme(lid, theme):
    """Xat mavzusini o'zgartiradi.

    Qaytaradi: yangi thn (1..3), 0 = limit tugagan, -1 = xat topilmadi.
    """
    h = f"letter:{lid}"
    if not r.exists(h):
        return -1
    n = int(r.hget(h, "thn") or 0)
    if n >= THEME_LIMIT:
        return 0
    r.hset(h, mapping={"theme": theme, "thn": n + 1})
    return n + 1


def last_mine(u):
    """Foydalanuvchi yozgan eng oxirgi xat."""
    ids = [int(x) for x in r.smembers(f"mine:{u}")]
    rows = [letter(i) for i in ids]
    rows = [x for x in rows if x]
    if not rows:
        return None
    rows.sort(key=lambda x: x["ts"], reverse=True)
    return rows[0]


def count_today_letters(u, since_ts):
    ids = [int(x) for x in r.smembers(f"mine:{u}")]
    if not ids:
        return 0
    pipe = r.pipeline()
    for i in ids:
        pipe.hget(f"letter:{i}", "ts")
    return sum(1 for ts in pipe.execute() if ts and int(ts) > since_ts)


def count_letters(u):
    return r.scard(f"mine:{u}")


def week_pair_stats(u, days=7):
    """Juftlik bo'yicha haftalik statistika (premium hisobot).

    Qaytaradi: None (juftlik yo'q) yoki dict.
    """
    p = pair_of(u)
    if not p:
        return None
    pid, a, b = p
    base = now().date()
    since_day = (base - dt.timedelta(days=days - 1)).isoformat()
    # mahalliy sana -> epoch (day_start_ts() bilan bir xil mantiq)
    local_midnight = (dt.datetime.combine(base - dt.timedelta(days=days),
                                         dt.time.min, tzinfo=dt.timezone.utc)
                     + dt.timedelta(hours=TZ_OFFSET))
    since_ts = int(local_midnight.timestamp())
    letters = 0
    try:
        got = set(r.smembers(f"mine:{a}")) | set(r.smembers(f"mine:{b}"))
    except Exception:  # noqa: BLE001
        got = set()
    for x in list(got)[:300]:
        try:
            L = letter(int(x))
        except (TypeError, ValueError):
            continue
        if L and L["ts"] >= since_ts:
            letters += 1
    games = {}
    try:
        for key in r.scan_iter(f"ans:{pid}:*", count=600):
            parts = str(key).split(":")
            if len(parts) >= 4 and parts[1] >= since_day:
                games[parts[2]] = games.get(parts[2], 0) + 1
    except Exception:  # noqa: BLE001
        pass
    names = {g: GAMES[g]["name"] for g in games if g in GAMES}
    return {"days": days, "letters": letters, "games": games,
            "gamesTotal": sum(games.values()), "gameNames": names,
            "pts": get_pts(pid), "streak": streak(a),
            "since": pair_ts(a, b)}


def library_limit(u, cap=LIBRARY_PREMIUM):
    """Xotiralar (xatlar arxivi) limiti — premium cheksiz, bepul 10 ta."""
    return cap if is_prem(u) else LIBRARY_FREE


def my_library(u, limit=20):
    ids = [int(x) for x in r.sunion(f"mine:{u}", f"got:{u}")]
    rows = [x for x in (letter(i) for i in ids) if x]
    rows.sort(key=lambda x: x["ts"], reverse=True)
    return rows[:limit]


# -------------------------------- BLOK ----------------------------------
def is_blocked(u, sender):
    return r.exists(f"blocked:{u}:{sender}") == 1


def block(u, sender):
    r.set(f"blocked:{u}:{sender}", 1)


# ------------------------------ O'YINLAR --------------------------------
def get(pid, g, u):
    d = r.get(f"ans:{pid}:{today()}:{g}:{u}")
    return json.loads(d) if d else None


def put(pid, g, u, d):
    r.set(f"ans:{pid}:{today()}:{g}:{u}", json.dumps(d))


def done(pid, g, u):
    d, gg = get(pid, g, u), GAMES[g]
    if d is None:
        return False
    return len(d) >= gg["n"] if gg["mode"] != "mission" else bool(d.get("ok"))


# ------------------------------- QULF -----------------------------------
@contextmanager
def lock(key, ttl=15):
    """Qisqa muddatli Redis qulfi (ikki marta ball qo'shilmasligi uchun).

    `with lock("nom") as ok:` — ok True bo'lsagina amal bajariladi.
    """
    token = secrets.token_hex(8)
    full = f"lock:{key}"
    got = bool(r.set(full, token, nx=True, ex=ttl))
    try:
        yield got
    finally:
        if got:
            try:
                if r.get(full) == token:
                    r.delete(full)
            except Exception:  # noqa: BLE001
                pass


# ------------------------------- SERIYA ---------------------------------
def touch(u):
    t, cur = today(), r.hgetall(f"streak:{u}")
    if not cur:
        n = 1
        r.hset(f"streak:{u}", mapping={"last": t, "n": 1})
        r.sadd("users", u)          # faqat yangi foydalanuvchida
        r.sadd(f"new:{t}", u)
    elif cur["last"] == t:
        n = int(cur["n"])
    else:
        y = (now().date() - dt.timedelta(1)).isoformat()
        n = int(cur["n"]) + 1 if cur["last"] == y else 1
        r.hset(f"streak:{u}", mapping={"last": t, "n": n})
    r.sadd(f"active:{t}", u)        # bugungi faol foydalanuvchilar
    r.expire(f"active:{t}", 400 * 86400)
    if not cur:
        r.expire(f"new:{t}", 400 * 86400)
    return n


def streak(u):
    cur = r.hgetall(f"streak:{u}")
    return int(cur.get("n", 0)) if cur else 0


def streak_row(u):
    return r.hgetall(f"streak:{u}") or {"last": "", "n": 0}


def users():
    return [int(x) for x in r.smembers("users")]


# --------------------------- PROFIL (bitta pipeline) ---------------------
def profile_stats(u):
    """Profil uchun barcha malumot - 1 ta Redis round trip."""
    p = pair_of(u)
    pipe = r.pipeline()
    pipe.hgetall(f"streak:{u}")
    pipe.get(f"prem:{u}")
    if p:
        pipe.get(f"pts:{p[0]}")
        pipe.get(f"mets:{_pid(u, other(p, u))}")
        pipe.scard(f"mine:{u}")
    rows = pipe.execute()
    st_row = rows[0] or {}
    prem_until = int(rows[1] or 0)
    now = int(dt.datetime.now().timestamp())
    return {
        "pair": p,
        "streak": int(st_row.get("n", 0)) if st_row else 0,
        "prem": bool(prem_until and prem_until >= now),
        "prem_days": max(0, round((prem_until - now) / 86400)) if prem_until > now else 0,
        "pts": int(rows[2] or 0) if p else 0,
        "since": int(rows[3] or 0) if p else 0,
        "letters": int(rows[4] or 0) if p else 0,
    }


# ------------------------------- PREMIUM --------------------------------
def is_prem(u):
    v = r.get(f"prem:{u}")
    return bool(v and int(v) >= int(dt.datetime.now().timestamp()))


def prem_days(u):
    v = r.get(f"prem:{u}")
    if not v:
        return 0
    return max(0, round((int(v) - int(dt.datetime.now().timestamp())) / 86400))


def add_prem(u, days):
    base = dt.datetime.now().timestamp()
    v = r.get(f"prem:{u}")
    if v and int(v) > base:
        base = int(v)
    r.set(f"prem:{u}", int(base + days * 86400))
    r.sadd("prems", u)


# -------------------------------- SOVG'A --------------------------------
def make_gift(days):
    token = secrets.token_urlsafe(8)
    r.hset(f"gift:{token}", mapping={"days": days, "used": 0})
    return token


def use_gift(token, u):
    d = r.hgetall(f"gift:{token}")
    if not d or int(d.get("used", 0)):
        return 0
    r.hset(f"gift:{token}", "used", 1)
    add_prem(u, int(d["days"]))
    return int(d["days"])


# ---------------------------- TO'LOV HIMOYASI ---------------------------
def claim_charge(charge_id):
    """Telegram `telegram_payment_charge_id` — bir marta hisobga olinadi.

    Webhook takror yuborilsa premium ikki marta berilmaydi (replay himoyasi).
    """
    cid = str(charge_id or "").strip()[:120]
    if not cid:
        return False
    return bool(r.set(f"charge:{cid}", 1, nx=True, ex=400 * 86400))


# ------------------- SINOV MUDDATI (trial, bir marta) --------------------
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", "3"))


def grant_trial(u, days=None):
    """Yangi juftlikka bir marta bepul sinov premium. Qaytaradi: kunlar (0 — yo'q)."""
    try:
        days = int(days if days is not None else TRIAL_DAYS)
    except (TypeError, ValueError):
        return 0
    if days <= 0 or days > 30:
        return 0
    if not r.set(f"trial:{u}", 1, nx=True):
        return 0
    r.expire(f"trial:{u}", 400 * 86400)
    add_prem(u, days)
    return days


# ----------------------------- PROMO KODLAR -----------------------------
PROMO_MAX_USES = 500
PROMO_MAX_DAYS = 365


def _promo_code(code):
    """Kodni tozalash: faqat A-Z, 0-9, - va _ (24 belgigacha, katta harf)."""
    return "".join(ch for ch in str(code or "").upper().strip()
                   if ch.isalnum() or ch in "-_")[:24]


def promo_info(code):
    c = _promo_code(code)
    if not c:
        return None
    d = r.hgetall(f"promo:{c}") or {}
    if not d:
        return None
    try:
        days, left = int(d.get("days") or 0), int(d.get("left") or 0)
    except (TypeError, ValueError):
        return None
    return {"code": c, "days": days, "left": left,
            "ts": int(d.get("ts") or 0)}


def promo_new(code, days, uses=50):
    """Yangi promo-kod. Band kod yoki noto'g'ri qiymatda None."""
    c = _promo_code(code)
    if not c:
        return None
    try:
        days, uses = int(days), int(uses)
    except (TypeError, ValueError):
        return None
    if not 1 <= days <= PROMO_MAX_DAYS or not 1 <= uses <= PROMO_MAX_USES:
        return None
    key = f"promo:{c}"
    if not r.hsetnx(key, "days", days):
        return None                       # kod allaqachon bor
    r.hset(key, mapping={"left": uses, "ts": int(time.time())})
    return promo_info(c)


def promo_list(limit=20):
    """Oxirgi promo-kodlar (kod, kun, qoldiq)."""
    out = []
    for k in r.scan_iter("promo:*", count=200):
        code = str(k).split(":", 1)[-1]
        if code in ("used",) or str(k).startswith("promo:used:"):
            continue
        info = promo_info(code)
        if info:
            out.append(info)
    out.sort(key=lambda x: x["ts"], reverse=True)
    return out[:limit]


def promo_use(code, u):
    """Promo-kodni faollashtirish. (kunlar, sabab).

    sabab: ok / used (bu odam ishlatgan) / empty (limiti tugagan) /
           none (kod yo'q) / busy (qulf) / bad (kod bo'sh)
    """
    c = _promo_code(code)
    if not c:
        return 0, "bad"
    seen = f"promo:used:{c}"
    if not r.hsetnx(seen, u, int(time.time())):
        return 0, "used"                 # bir odam bir marta
    with lock(f"promo:{c}") as ok:
        if not ok:
            r.hdel(seen, u)
            return 0, "busy"
        info = promo_info(c)
        if not info:
            r.hdel(seen, u)
            return 0, "none"
        if info["left"] <= 0:
            r.hdel(seen, u)
            return 0, "empty"
        r.hset(f"promo:{c}", "left", info["left"] - 1)
    add_prem(u, info["days"])
    return info["days"], "ok"


# -------------------------------- FEEDBACK ------------------------------
def recent_feedback(limit=10):
    """Oxirgi feedback'lar (yangi -> eski): [{u, t, ts}]."""
    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 10
    out = []
    for raw in r.lrange("feedback", -limit, -1):
        try:
            d = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("t"):
            out.append(d)
    out.reverse()
    return out


# ---------------- XAT: COOLDOWN (2 soat) va JAVOBSIZ ESLATMA -------------
COOLDOWN_HOURS = int(os.environ.get("LETTER_COOLDOWN_H", "2"))


def last_letter_ts(u):
    """Foydalanuvchi oxirgi xat yozgan vaqt (epoch)."""
    try:
        return int(r.get(f"lts:{u}") or 0)
    except (TypeError, ValueError):
        return 0


def cooldown_left(u):
    """Qayta xat yozish uchun qolgan sekund (0 — ruxsat berilgan)."""
    if COOLDOWN_HOURS <= 0:
        return 0
    left = last_letter_ts(u) + COOLDOWN_HOURS * 3600 - int(time.time())
    return max(0, left)


def queue_unanswered(lid, u):
    """Xat ochildi, lekin javob yo'q — cron orqali bir marta eslatma."""
    try:
        r.rpush("seen_wait", json.dumps({"l": int(lid), "u": int(u),
                                         "ts": int(time.time())}))
        r.ltrim("seen_wait", -500, -1)
    except Exception:  # noqa: BLE001
        pass


def pending_unanswered(limit=200):
    out = []
    for raw in r.lrange("seen_wait", 0, limit - 1):
        try:
            d = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("l") and d.get("u"):
            out.append(d)
    return out


def drop_unanswered(lid, u):
    """Ro'yxatdan olib tashlash (xato yoki eslatma yuborilgandan keyin)."""
    for raw in r.lrange("seen_wait", 0, -1):
        try:
            d = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        if str(d.get("l")) == str(lid) and str(d.get("u")) == str(u):
            r.lrem("seen_wait", 1, raw)
            break


def claim_reminded(lid, u):
    """Eslatma bir marta yuborilishini ta'minlaydi."""
    return bool(r.set(f"remind_seen:{lid}:{u}", 1, nx=True, ex=90 * 86400))


# ------------------------------ ESLATMALAR ------------------------------
def sent(u, kind):
    return r.get(f"sent:{u}:{kind}") == today()


def mark(u, kind):
    r.set(f"sent:{u}:{kind}", today())


def reminders_on(u):
    """Foydalanuvchi eslatmalarni o'chirib qo'yganmi (standart — yoqilgan)."""
    return r.get(f"remind:{u}") != "0"


def set_reminders(u, on):
    """on: True/1/"1"/"true"/"on" -> yoqilgan, qolganlari -> o'chirilgan."""
    val = 1 if (on is True or on == 1 or
                (isinstance(on, str) and on.strip().lower() in ("1", "true", "on", "yes"))) else 0
    r.set(f"remind:{u}", val)


# ------------------------------ REFERRAL --------------------------------
REF_BALL = 10                  # har bir taklif uchun juftlikka ball
REF_PREM = {3: 7, 10: 30}      # takliflar soni -> premium kunlari


def set_ref(new, referrer):
    """Yangi foydalanuvchi uchun referrerni bir marta yozadi.

    Faqat botni hali ishlatmagan (streak/xat yo'q) odam "yangi" hisoblanadi —
    eski akkauntlar bilan referral ferma qilib bo'lmaydi.
    """
    try:
        new, referrer = int(new), int(referrer)
    except (TypeError, ValueError):
        return False
    if new == referrer:
        return False
    # faqat hali xat yozmagan odam "yangi" hisoblanadi: botni ochib ko'rgan
    # do'st ham taklif qilina oladi (konversiya uchun), ferma esa yopiq qoladi
    if r.scard(f"mine:{new}") or r.exists(f"ref_done:{new}"):
        return False
    if not r.set(f"ref:{new}", referrer, nx=True):
        return False
    r.incr(f"refs:{referrer}")
    r.incr("cnt:refs")
    r.incr(f"cnt:refs:{today()}")
    return True


def refs(u):
    """Havolani bosganlar (ro'yxatdan o'tganlar)."""
    return int(r.get(f"refs:{u}") or 0)


def refs_ok(u):
    """Birinchi xat yozib, taklifni tasdiqlaganlar."""
    return int(r.get(f"refs_ok:{u}") or 0)


def claim_reward(u):
    """Referral mukofotini atomar qo'llaydi (claim + ball/premium birga).

    Qaytaradi: (referrer, tasdiqlangan_takliflar_soni) yoki None.
    Agar mukofot qo'llanmasa — holat qaytariladi va keyingi xatda qayta uriniladi.
    """
    ref = r.get(f"ref:{u}")
    if not ref:
        return None
    try:
        ref = int(ref)
    except ValueError:
        return None
    if not r.set(f"ref_done:{u}", 1, nx=True):
        return None
    n = int(r.incr(f"refs_ok:{ref}"))
    try:
        apply_ref_reward(ref, n)
    except Exception:  # noqa: BLE001
        try:
            r.delete(f"ref_done:{u}")
            r.decr(f"refs_ok:{ref}")
        except Exception:  # noqa: BLE001
            pass
        return None
    return ref, n


def apply_ref_reward(ref, n):
    """Referrer mukofoti: juftlikka ball + har bosqich uchun bir marta premium."""
    p = pair_of(ref)
    if p:
        add_pts(p[0], REF_BALL)
    if n in REF_PREM and r.set(f"ref_prem:{ref}:{n}", 1, nx=True):
        add_prem(ref, REF_PREM[n])


# -------------------------------- SHIKOYAT -------------------------------
def seen(lid, u):
    """Foydalanuvchi xatni ochganini belgilaydi (shikoyat uchun)."""
    r.sadd(f"seen:{lid}", u)
    r.expire(f"seen:{lid}", 90 * 86400)


def has_seen(lid, u):
    return bool(r.sismember(f"seen:{lid}", u))


# ---------------------- XAT HAVOLASI: HMAC imzo -------------------------
# Havola: t.me/<bot>?start=l_<id>_<imzo>. Imzo bo'lmasa yoki buzilgan bo'lsa
# begona xatni ID taxmin qilib ochib bo'lmaydi (maxfiylik).
_LINK_KEY = (os.environ.get("LINK_SECRET")
             or os.environ.get("BOT_TOKEN", "") + "|letter-links")


def link_sig(lid):
    """Xat ID uchun qisqa imzo (16 belgi)."""
    try:
        lid = int(lid)
    except (TypeError, ValueError):
        return ""
    return hmac.new(_LINK_KEY.encode(), f"l:{lid}".encode(),
                    hashlib.sha256).hexdigest()[:16]


def link_ok(lid, sig):
    """Imzo to'g'rimi (vaqt-ga bog'liq bo'lmagan, timing-safe)."""
    got = str(sig or "").strip()
    if not got:
        return False
    return hmac.compare_digest(link_sig(lid), got)


def letter_link(lid, username):
    """Imzolangan xat havolasi."""
    if not username:
        return ""
    return f"https://t.me/{username}?start=l_{int(lid)}_{link_sig(lid)}"


def add_report(lid, by, sender, text=""):
    """Bir foydalanuvchi bir xatni faqat bir marta shikoyat qiladi."""
    if not r.set(f"rep:{by}:{lid}", 1, nx=True):
        return False
    r.expire(f"rep:{by}:{lid}", 90 * 86400)
    r.rpush("reports", json.dumps({
        "l": lid, "by": by, "to": sender, "t": str(text)[:200],
        "ts": int(time.time())}))
    r.ltrim("reports", -300, -1)
    return True


def reports(n=10):
    return [json.loads(x) for x in r.lrange("reports", -n, -1)][::-1]


def count_reports():
    return r.llen("reports")


# --------------------------- VAQT KAPSULASI -----------------------------
CAPSULE_MAX_TEXT = 500
CAPSULE_EXPIRE = 3 * 365 * 86400       # havola 3 yil amal qiladi


def add_capsule(sender, text, days, theme="classic"):
    """Kelajakdagi sanaga qulflangan xat. (cid, token, open_at)."""
    cid = r.incr("seq:capsules")
    token = secrets.token_urlsafe(9)
    open_at = int(time.time()) + max(1, int(days)) * 86400
    r.hset(f"capsule:{cid}", mapping={
        "sender": sender, "text": str(text)[:CAPSULE_MAX_TEXT], "theme": theme,
        "open_at": open_at, "ts": int(time.time()), "receiver": "",
        "opened": 0, "notified": 0, "token": token})
    r.set(f"capsule:t:{token}", cid, ex=CAPSULE_EXPIRE)
    r.sadd(f"caps:{sender}", cid)
    r.zadd("caps:due", {str(cid): open_at})
    r.incr(f"cnt:capsules:{today()}")
    return cid, token, open_at


def capsule(cid):
    d = r.hgetall(f"capsule:{cid}")
    if not d or "sender" not in d:
        return None
    return {"id": int(cid), "sender": int(d["sender"]),
            "text": d.get("text", ""), "theme": d.get("theme") or "classic",
            "open_at": int(d.get("open_at") or 0), "ts": int(d.get("ts") or 0),
            "receiver": int(d.get("receiver") or 0),
            "opened": int(d.get("opened") or 0),
            "notified": int(d.get("notified") or 0),
            "token": d.get("token") or ""}


def capsule_by_token(token):
    if not token:
        return None, None
    cid = r.get(f"capsule:t:{token}")
    if not cid:
        return None, None
    return int(cid), capsule(int(cid))


def capsules_of(u):
    rows = []
    for x in r.smembers(f"caps:{u}"):
        c = capsule(int(x))
        if c:
            rows.append(c)
    rows.sort(key=lambda c: c["open_at"])
    return rows


def capsules_today(u):
    start = day_start_ts()
    return sum(1 for c in capsules_of(u) if c["ts"] >= start)


def due_capsules(now_ts=None, limit=200):
    """Vaqti kelgan, hali xabar qilinmagan kapsulalar."""
    now_ts = int(now_ts or time.time())
    out = []
    for cid in r.zrangebyscore("caps:due", "-inf", now_ts, start=0, num=limit):
        c = capsule(int(cid))
        if c:
            out.append(c)
    return out


def open_capsule(cid, u):
    """Kapsulani ochish. Qaytaradi: (capsule | None, sabab).

    sabab: ok / early / none / not_yours
    """
    c = capsule(cid)
    if not c:
        return None, "none"
    if int(time.time()) < c["open_at"]:
        return c, "early"
    if c["receiver"] and u not in (c["receiver"], c["sender"]):
        return None, "not_yours"
    # yuboruvchi o'z xatini ko'radi, lekin qabul qiluvchi o'rnini band qilmaydi
    if u == c["sender"] and c["receiver"] != u:
        return c, "ok"
    r.hset(f"capsule:{cid}", mapping={"receiver": u, "opened": 1})
    r.zrem("caps:due", str(cid))
    c["receiver"], c["opened"] = u, 1
    return c, "ok"


def capsule_notified(cid, u=None):
    """Kapsula xabarnomasini belgilash.

    u berilsa — faqat shu foydalanuvchi uchun (qisman yetkazish uchun);
    sender va receiver ikkalasi ham belgilangach `caps:due` dan olinadi.
    """
    if u is None:
        r.hset(f"capsule:{cid}", "notified", 1)
        r.zrem("caps:due", str(cid))
        return
    key = f"cap:notified:{cid}"
    r.sadd(key, u)
    r.expire(key, 400 * 86400)
    c = capsule(cid)
    if not c:
        return
    need = {c["sender"]} | ({c["receiver"]} if c["receiver"] else set())
    have = set()
    for x in r.smembers(key):
        try:
            have.add(int(x))
        except (TypeError, ValueError):
            continue
    if need <= have:
        r.zrem("caps:due", str(cid))


def capsule_is_notified(cid, u):
    return bool(r.sismember(f"cap:notified:{cid}", u))


# ---------------------------- SEVGI BILETLARI ---------------------------
def add_coupon(sender, receiver, title, note=""):
    cid = r.incr("seq:coupons")
    r.hset(f"coupon:{cid}", mapping={
        "from": sender, "to": receiver, "title": str(title)[:60],
        "note": str(note)[:120], "status": "active",
        "ts": int(time.time()), "used_ts": 0})
    r.sadd(f"coupon:from:{sender}", cid)
    r.sadd(f"coupon:to:{receiver}", cid)
    r.incr(f"cnt:coupons:{today()}")
    return cid


def coupon(cid):
    d = r.hgetall(f"coupon:{cid}")
    if not d or "from" not in d:
        return None
    return {"id": int(cid), "from": int(d["from"]), "to": int(d["to"]),
            "title": d.get("title", ""), "note": d.get("note", ""),
            "status": d.get("status") or "active", "ts": int(d.get("ts") or 0),
            "used_ts": int(d.get("used_ts") or 0)}


def coupons_of(u):
    ids = {int(x) for x in r.sunion(f"coupon:from:{u}", f"coupon:to:{u}")}
    rows = [x for x in (coupon(i) for i in ids) if x]
    rows.sort(key=lambda x: x["ts"], reverse=True)
    return rows


def coupons_sent_today(u):
    return sum(1 for x in coupons_of(u)
               if x["from"] == u and x["ts"] >= day_start_ts())


def use_coupon(cid, u):
    """Biletni ishlatish (faqat qabul qiluvchi, bir marta)."""
    with lock(f"coupon:{cid}") as ok:
        if not ok:
            return None, "busy"
        c = coupon(cid)
        if not c:
            return None, "none"
        if c["to"] != u:
            return None, "not_yours"
        if c["status"] != "active":
            return c, "already"
        r.hset(f"coupon:{cid}", mapping={"status": "used",
                                         "used_ts": int(time.time())})
        c["status"], c["used_ts"] = "used", int(time.time())
        return c, "ok"


# --------------------------- KAYFIYAT -----------------------------------
MOOD_ICONS = {1: "😢", 2: "😕", 3: "😐", 4: "🙂", 5: "😍"}


def set_mood(u, m):
    """Kunlik kayfiyat (1..5)."""
    try:
        m = int(m)
    except (TypeError, ValueError):
        return 0
    if m not in MOOD_ICONS:
        return 0
    r.hset(f"mood:{u}", today(), m)
    r.expire(f"mood:{u}", 400 * 86400)
    return m


def mood_today(u):
    try:
        return int(r.hget(f"mood:{u}", today()) or 0)
    except (TypeError, ValueError):
        return 0


def mood_history(u, days=7):
    d = r.hgetall(f"mood:{u}")
    base = now().date()
    out = []
    for i in range(days - 1, -1, -1):
        day = (base - dt.timedelta(i)).isoformat()
        try:
            out.append(int(d.get(day) or 0))
        except (TypeError, ValueError):
            out.append(0)
    return out


# --------------------------- OVOZLI XAT (premium) -----------------------
def add_voice(sender, receiver, file_id, duration=0):
    vid = r.incr("seq:voices")
    r.hset(f"voice:{vid}", mapping={
        "from": sender, "to": receiver, "file": file_id,
        "dur": int(duration or 0), "ts": int(time.time())})
    r.lpush(f"voices:{sender}", vid)
    r.lpush(f"voices:{receiver}", vid)
    r.ltrim(f"voices:{sender}", 0, 49)
    r.ltrim(f"voices:{receiver}", 0, 49)
    r.incr(f"cnt:voices:{today()}")
    return vid


def voices_today(u):
    ids = [int(x) for x in r.lrange(f"voices:{u}", 0, 49)]
    start = day_start_ts()
    n = 0
    for i in ids:
        v = r.hgetall(f"voice:{i}") or {}
        try:
            if int(v.get("from") or 0) == u and int(v.get("ts") or 0) >= start:
                n += 1
        except (TypeError, ValueError):
            continue
    return n


# --------------------------- AI MASLAHATCHI -----------------------------
def coach_used(u):
    try:
        return int(r.get(f"coach:{u}:{today()}") or 0)
    except (TypeError, ValueError):
        return 0


def coach_incr(u):
    key = f"coach:{u}:{today()}"
    n = r.incr(key)
    r.expire(key, 2 * 86400)
    return n


def coach_history(u, limit=8):
    """Oxirgi suhbat (role/text)."""
    out = []
    for x in r.lrange(f"coach:h:{u}", -limit, -1):
        try:
            d = json.loads(x)
            if isinstance(d, dict) and d.get("t"):
                out.append(d)
        except Exception:  # noqa: BLE001
            continue
    return out


def coach_push(u, role, text):
    r.rpush(f"coach:h:{u}", json.dumps({"r": role, "t": str(text)[:600]}))
    r.ltrim(f"coach:h:{u}", -12, -1)
    r.expire(f"coach:h:{u}", 2 * 86400)


def coach_clear(u):
    r.delete(f"coach:h:{u}")


# ------------------------------- ADMIN ----------------------------------
def week_stats(days=7):
    """Oxirgi N kunlik yig'ma statistika + umumiy ko'rsatkichlar."""
    base = now().date()
    dates = [(base - dt.timedelta(days=i)).isoformat() for i in range(days)]
    pipe = r.pipeline()
    for d in dates:
        pipe.get(f"cnt:letters:{d}")
        pipe.get(f"cnt:pairs:{d}")
        pipe.get(f"cnt:coupons:{d}")
        pipe.get(f"cnt:capsules:{d}")
        pipe.get(f"cnt:voices:{d}")
        pipe.get(f"cnt:refs:{d}")
    vals = pipe.execute()

    def total(offset):
        out = 0
        for i in range(days):
            try:
                out += int(vals[i * 6 + offset] or 0)
            except (TypeError, ValueError):
                continue
        return out

    def union(prefix):
        try:
            return len(r.sunion(*[f"{prefix}:{d}" for d in dates]) or [])
        except Exception:  # noqa: BLE001
            return 0

    return {"from": dates[-1], "to": dates[0],
            "week": {"new": union("new"), "active": union("active"),
                     "letters": total(0), "pairs": total(1),
                     "coupons": total(2), "capsules": total(3),
                     "voices": total(4), "refs": total(5)},
            "totals": admin_stats()}


def growth_stats(days=30):
    """Foydalanuvchi o'sishi: jami, yangi (7/30 kun), faol (7/30 kun).

    Ommaga chiqarishdan keyin foydalanuvchi bazasining kengayishini
    kuzatish uchun (diagnostika: /api/check?stats=1).
    """
    try:
        days = max(1, min(int(days), 365))
    except (TypeError, ValueError):
        days = 30
    base = now().date()
    pipe = r.pipeline()
    for i in range(days):
        d = (base - dt.timedelta(i)).isoformat()
        pipe.scard(f"new:{d}")
        pipe.scard(f"active:{d}")
    rows = pipe.execute()
    new_7 = sum(int(rows[i * 2] or 0) for i in range(min(7, days)))
    act_7 = sum(int(rows[i * 2 + 1] or 0) for i in range(min(7, days)))
    new_30 = sum(int(rows[i * 2] or 0) for i in range(days))
    act_30 = sum(int(rows[i * 2 + 1] or 0) for i in range(days))
    return {"users": r.scard("users"), "days": days,
            "new7": new_7, "new30": new_30,
            "active7": act_7, "active30": act_30,
            "pairs": int(r.get("cnt:pairs") or 0),
            "letters": int(r.get("seq:letters") or 0),
            "prem_active": admin_stats()["prem_active"]}


def admin_stats():
    t = today()
    prem_all = []
    for x in r.smembers("prems"):
        try:
            prem_all.append(int(x))
        except (TypeError, ValueError):
            continue
    prem_active = 0
    if prem_all:
        nowts = int(dt.datetime.now().timestamp())
        pipe = r.pipeline()
        for u in prem_all:
            pipe.get(f"prem:{u}")
        for v in pipe.execute():
            try:
                if v and int(v) >= nowts:
                    prem_active += 1
            except (TypeError, ValueError):
                continue
    return {"users": r.scard("users"),
            "pairs": int(r.get("cnt:pairs") or 0),
            "letters": int(r.get("seq:letters") or 0),
            "prem": len(prem_all),
            "prem_active": prem_active,
            "active_today": r.scard(f"active:{t}"),
            "new_today": r.scard(f"new:{t}"),
            "letters_today": int(r.get(f"cnt:letters:{t}") or 0),
            "pairs_today": int(r.get(f"cnt:pairs:{t}") or 0),
            "refs": int(r.get("cnt:refs") or 0),
            "capsules": int(r.get("seq:capsules") or 0),
            "coupons": int(r.get("seq:coupons") or 0),
            "voices": int(r.get("seq:voices") or 0),
            "reports": r.llen("reports"),
            "feedback": r.llen("feedback")}


# ---------------- «BIZNING XOTIRA» VA KURASH O'YINI ----------------
def memory_decision(lid, user, choice):
    """Qabul qiluvchining tanlovi bir marta yoziladi (yes/no/later/stop)."""
    return bool(r.set(f"memdec:{lid}:{user}", str(choice)[:16], nx=True, ex=90 * 86400))


def memory_get_decision(lid, user):
    return r.get(f"memdec:{lid}:{user}") or ""


def save_game_stats(lid, user, moves, obstacles, secs, falls, won):
    """O'yin natijasi idempotent saqlanadi (bir marta yoziladi)."""
    key = f"gstat:{lid}:{user}"
    raw = r.get(key)
    if raw:
        try:
            return json.loads(raw)
        except Exception:  # noqa: BLE001
            pass
    d = {"moves": max(0, min(999, int(moves or 0))),
         "obstacles": max(0, min(99, int(obstacles or 0))),
         "secs": max(0, min(3600, int(secs or 0))),
         "falls": max(0, min(99, int(falls or 0))),
         "won": 1 if won else 0}
    r.set(key, json.dumps(d), ex=90 * 86400)
    return d


def game_stats(lid, user):
    raw = r.get(f"gstat:{lid}:{user}")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        return None


def set_reconciled(lid):
    return bool(r.set(f"reconciled:{lid}", 1, nx=True, ex=90 * 86400))


def is_reconciled(lid):
    return bool(r.get(f"reconciled:{lid}"))


# ---------------- MUZEY (foydalanuvchi xos xotira arxivi) ----------------
MUSEUM_MAX_ITEMS = 300


def museum_add(u, text, photo_file_id, room, letter_id=None, ts=None):
    """Foydalanuvchi muzeyiga xotira qo'shadi. Faqat egasi ko'ra oladi."""
    mid = r.incr("seq:museum")
    item = {
        "id": mid, "uid": int(u),
        "text": str(text or "")[:300],
        "photo": str(photo_file_id or "")[:128],
        "room": str(room or "Bosh xona")[:40],
        "letter_id": int(letter_id) if letter_id else 0,
        "ts": int(ts or time.time()),
    }
    r.rpush(f"mus:{u}", json.dumps(item))
    r.ltrim(f"mus:{u}", -MUSEUM_MAX_ITEMS, -1)
    return item


def museum_list(u):
    """Foydalanuvchi muzeyidagi barcha xotiralar (yangi -> eski). Faqat egasi."""
    out = []
    for raw in r.lrange(f"mus:{u}", 0, -1):
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("uid") == int(u):
            out.append(d)
    out.sort(key=lambda x: x.get("ts", 0), reverse=True)
    return out


def museum_get(u, mid):
    """Bitta xotirani olish (faqat egasi, else None)."""
    for raw in r.lrange(f"mus:{u}", 0, -1):
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if isinstance(d, dict) and int(d.get("id", -1)) == int(mid) and d.get("uid") == int(u):
            return d
    return None


def museum_remove(u, mid):
    """Foydalanuvchi o'zinga xos xotirani o'chiradi."""
    for i, raw in enumerate(r.lrange(f"mus:{u}", 0, -1)):
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if isinstance(d, dict) and int(d.get("id", -1)) == int(mid) and d.get("uid") == int(u):
            r.lrem(f"mus:{u}", 1, raw)
            return True
    return False
