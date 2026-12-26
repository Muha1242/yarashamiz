"""Yarashamiz — offline smoke test.

Tashqi xizmatsiz (fakeredis bilan) asosiy mantiqni tekshiradi:
xatlar, kunlik limit, o'yin savollari, juftlik, ball va eslatmalar.

Ishlatish:
    pip install -r requirements.txt fakeredis
    python tests/smoke.py
"""
import asyncio
import datetime as dt
import json
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import fakeredis  # noqa: E402
import redis  # noqa: E402
import redis.asyncio  # noqa: E402

SERVER = fakeredis.FakeServer()
redis.from_url = lambda *a, **k: fakeredis.FakeRedis(server=SERVER, decode_responses=True)
redis.asyncio.Redis.from_url = lambda *a, **k: fakeredis.aioredis.FakeRedis(
    server=SERVER, decode_responses=True)

os.environ.setdefault("REDIS_URL", "redis://fake:6379/0")
os.environ.setdefault("BOT_TOKEN", "123456:TESTTOKEN")
os.environ.setdefault("WEBAPP_URL", "https://example.com/mini_app")

import store as st  # noqa: E402
import bot as core  # noqa: E402
from api import app as api_app  # noqa: E402
from api import check as api_check  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if cond:
        print(f"✅ {name}")
    else:
        print(f"❌ {name} {extra}")
        FAILS.append(name)


SENT = []


async def fake_send(chat_id, text, **kw):
    SENT.append((chat_id, text))


core.bot.send_message = fake_send


# Test muhitida majburiy obuna tekshiruvini o'tkazish (haqiqiy kanalga
# a'zo bo'lmaslik uchun)
async def _fake_check_subscribed(u):
    return True


core.check_subscribed = _fake_check_subscribed


async def _fake_get_me():
    return types.SimpleNamespace(username="testbot")


core.bot.get_me = _fake_get_me      # tarmoqqa chiqmaslik uchun erta patch
api_app._notify = lambda *a, **k: None      # testda tarmoqqa chiqmaymiz
api_app._BOTNAME = "testbot"                # bot_username() kesh


class FakeMsg:
    def __init__(self, uid, data=None, text=None):
        self.from_user = types.SimpleNamespace(id=uid)
        self.web_app_data = (types.SimpleNamespace(data=json.dumps(data))
                             if data is not None else None)
        self.text = text
        self.answers = []

    async def answer(self, text, **kw):
        self.answers.append(text)


class FakeState:
    def __init__(self, cur=None):
        self.cur = cur

    async def get_state(self):
        return self.cur


# ------------------------------- 1. XATLAR -------------------------------
lid = st.add_letter(101, "Salom, kechir meni", ["Kofe ichamiz"], "classic")
check("xat yaratildi", st.letter(lid)["text"] == "Salom, kechir meni")
check("bo'sh id -> None", st.letter(None) is None and st.letter("") is None)
check("bugungi xatlar = 1", st.count_today_letters(101, 0) == 1)
lid2 = st.add_letter(101, "Yana bir xat", ["Sayr qilamiz"], "love")
check("bugungi xatlar = 2", st.count_today_letters(101, 0) == 2)
check("kelajakdagi chegara -> 0", st.count_today_letters(101, time.time() + 10) == 0)

# o'chib ketgan xat (setda id bor, hash yo'q) crash qilmasligi kerak
st.r.sadd("mine:101", 987654)
check("buzilgan yozuv library'ni yiqitmaydi", len(st.my_library(101)) == 2)
check("buzilgan yozuv limitni yiqitmaydi", st.count_today_letters(101, 0) == 2)
st.r.srem("mine:101", 987654)

# ------------------------------- 2. JUFTLIK ------------------------------
st.add_pair(101, 102)
p = st.pair_of(101)
check("juftlik topildi", p is not None and st.other(p, 101) == 102
      and st.other(p, 102) == 101)

# --------------------------- 3. O'YIN SAVOLLARI --------------------------
games = {g["id"]: g for g in api_app._games(101)["games"]}
check("ilova ab savollari bot bilan bir xil",
      games["ab"]["qs"] == [list(core.AB[core.qidx("ab", k)]) for k in range(5)])
check("ilova wh savollari bot bilan bir xil",
      games["wh"]["qs"] == [core.WHO[core.qidx("wh", k)] for k in range(5)])
check("ilova qz savollari bot bilan bir xil",
      games["qz"]["qs"] == [core.QZ[core.qidx("qz", k)] for k in range(6)])
check("ilova missiyasi bot bilan bir xil", games["ms"]["qs"] == [core.mission_of_day()])

# ------------------------------ 4. MAXFIYLIK -----------------------------
check("begona xatni o'qib bo'lmaydi",
      api_app._letter(103, {"l": lid}) == {"ok": False, "err": "not_yours"})
check("egasi xatni o'qiydi", api_app._letter(101, {"l": lid})["ok"])
check("mavjud bo'lmagan xat -> none",
      api_app._letter(999, {"l": 999999}) == {"ok": False, "err": "none"})

# --------------------------- 5. "YARASHAMIZ" -----------------------------
st.add_pair(202, 203)      # 202 allaqachon juftlikda
l1 = st.add_letter(201, "Kechir", ["Kino"], "classic")
m = FakeMsg(202, {"a": "yes", "l": l1, "o": "Kino"})
SENT.clear()
asyncio.run(core.reply(m))
check("juftlikda bo'lgan odam qayta juftlanmaydi",
      any("allaqachon" in x for x in m.answers), m.answers)
check("xat qabul qiluvchisi o'zgarmadi", st.letter(l1)["receiver"] == 0)
check("yuboruvchi ham juftlanmadi", st.pair_of(201) is None)

l2 = st.add_letter(301, "Yarashamizmi?", ["Sayr"], "love")
m2 = FakeMsg(302, {"a": "yes", "l": l2, "o": "Sayr"})
asyncio.run(core.reply(m2))
check("erkin foydalanuvchi juftlashdi", st.pair_of(302) is not None
      and st.pair_of(301) is not None)
check("xat qabul qiluvchisi yozildi", st.letter(l2)["receiver"] == 302)

m3 = FakeMsg(303, {"a": "yes", "l": l2, "o": "Sayr"})
asyncio.run(core.reply(m3))
check("qabul qilingan xatni boshqa odam olmaydi",
      any("allaqachon" in x for x in m3.answers), m3.answers)

# ------------------------------ 6. BALL ----------------------------------
st.add_pair(401, 402)
pid = st.pair_of(401)[0]
answers = [0, 1, 0, 1, 0]
st.put(pid, "wh", 401, answers)
st.put(pid, "wh", 402, answers)
asyncio.run(core.after(401, st.pair_of(401), "wh"))
first = st.get_pts(pid)
asyncio.run(core.after(402, st.pair_of(402), "wh"))
check("ball qo'shildi", first > 0, first)
check("ball ikki marta qo'shilmaydi", st.get_pts(pid) == first, st.get_pts(pid))

# ------------------------- 7. ESLATMALAR (VAQT) --------------------------
st.add_pair(501, 502)
st.touch(501)
st.touch(502)
st.now = lambda: dt.datetime(2026, 10, 23, 20, 0)      # 20:00 Toshkent
msgs = asyncio.run(core.run_reminders())
check("20:00 da missiya eslatmasi yuboriladi",
      any(u == 501 and "missiya" in txt for u, txt, _k in msgs),
      [(u, t[:30]) for u, t, _k in msgs])
check("20:00 da kunlik savol yuboriladi",
      any(u == 501 and "savol" in txt for u, txt, _k in msgs))
# cron kabi: yuborilgandan keyingina belgilaymiz
for u, _txt, k in msgs:
    if k:
        st.mark(u, k)
msgs2 = asyncio.run(core.run_reminders())
check("eslatma ikki marta yuborilmaydi",
      all(u != 501 or "missiya" not in txt for u, txt, _k in msgs2))

# --------------------------- 8. XATO HANDLERI ----------------------------
SENT.clear()
st.r.delete("ybot:lasterror")
ev = types.SimpleNamespace(
    exception=ValueError("secret-internal-detail"),
    update=types.SimpleNamespace(
        message=types.SimpleNamespace(from_user=types.SimpleNamespace(id=601)),
        callback_query=None))
asyncio.run(core.on_error(ev))
check("foydalanuvchiga ichki xato ko'rinmaydi",
      bool(SENT) and "secret-internal-detail" not in SENT[0][1], SENT)
check("xato Redis'ga yozildi", "ValueError" in (st.r.get("ybot:lasterror") or ""))

# ----------------------------- 9. ZAXIRA ---------------------------------
m4 = FakeMsg(701, text="assalomu alaykum")
asyncio.run(core.fallback(m4, FakeState()))
check("notanish matnga javob beriladi", bool(m4.answers), m4.answers)
m5 = FakeMsg(702, text="salom")
asyncio.run(core.fallback(m5, FakeState("WritingState:text")))
check("holatda bo'lsa yo'l ko'rsatiladi", bool(m5.answers) and "/cancel" in m5.answers[0])

# ----------------------------- 10. SOVG'A --------------------------------
token = st.make_gift(30)
check("sovg'a ishlatildi", st.use_gift(token, 801) == 30 and st.is_prem(801))
check("sovg'a qayta ishlatilmaydi", st.use_gift(token, 802) == 0 and not st.is_prem(802))

# --------------------------- 11. WEBAPP YO'Q -----------------------------
saved = core.URL
core.URL = ""
check("URL bo'lmasa tugma yasalmaydi", core.main_kb() is None)

# ---------------------- 12. XAT YOZISH OQIMI (FSM) -----------------------
from aiogram.fsm.context import FSMContext  # noqa: E402
from aiogram.fsm.storage.base import StorageKey  # noqa: E402


class FakeOut(FakeMsg):
    async def edit_text(self, text=None, **kw):
        self.answers.append(text)

    async def edit_reply_markup(self, **kw):
        pass


class FakeCb:
    def __init__(self, uid, data, msg):
        self.from_user = types.SimpleNamespace(id=uid)
        self.data = data
        self.message = msg
        self.alerts = []

    async def answer(self, text=None, show_alert=False):
        self.alerts.append(text)


async def _fake_get_me():
    return types.SimpleNamespace(username="testbot")


core.bot.get_me = _fake_get_me
core.URL = saved


async def flow():
    key = StorageKey(bot_id=123456, chat_id=9001, user_id=9001)
    ctx = FSMContext(storage=core.dp.storage, key=key)
    out = FakeOut(9001)
    out.from_user = types.SimpleNamespace(id=9001)
    await core.do_new(out, ctx)
    in_text = (await ctx.get_state() or "")
    assert in_text.endswith("text"), in_text
    out.text = "Kechir meni, xato qildim"
    await core.got_text(out, ctx)
    assert (await ctx.get_state() or "").endswith("offers")
    await core.toggle(FakeCb(9001, "o:0", out), ctx)
    await core.finish(FakeCb(9001, "done", out), ctx)
    assert (await ctx.get_state() or "").endswith("theme")
    bad = FakeCb(9001, "th:night", out)          # premium shablon
    await core.theme(bad, ctx)
    assert any("premium" in (a or "") for a in bad.alerts), bad.alerts
    await core.theme(FakeCb(9001, "th:classic", out), ctx)
    assert await ctx.get_state() is None
    letters = st.my_library(9001)
    assert letters and letters[0]["text"] == "Kechir meni, xato qildim"
    assert any("start=l_" in (s or "") for s in out.answers), out.answers[-2:]


asyncio.run(flow())
check("xat yozish oqimi (FSM) ishlaydi", True)

# kunlik limit
for i in range(core.DAILY_LIMIT):
    st.add_letter(9002, f"xat {i}", ["Kino"], "classic")
out2 = FakeOut(9002)
asyncio.run(core.do_new(out2, FSMContext(
    storage=core.dp.storage,
    key=StorageKey(bot_id=123456, chat_id=9002, user_id=9002))))
check("bepul limit ishlaydi", any("limit" in (a or "") for a in out2.answers),
      out2.answers)

# -------------------- 13. HAVOLA ORQALI XAT OCHISH -----------------------
l3 = st.add_letter(9101, "Seni sog'indim", ["Kofe"], "love")
from aiogram.filters import CommandObject  # noqa: E402

own = FakeOut(9101)
asyncio.run(core.start(own, CommandObject(prefix="/", command="start", args=f"l_{l3}"),
                       FSMContext(storage=core.dp.storage,
                                  key=StorageKey(bot_id=123456, chat_id=9101, user_id=9101))))
check("o'z havolasini ochsa ogohlantiriladi",
      any("sizning xatingiz" in (a or "") for a in own.answers), own.answers)


# --------------------- 14. MINI APP AUTENTIFIKATSIYASI --------------------
import hashlib  # noqa: E402
import hmac  # noqa: E402
import urllib.parse  # noqa: E402


def make_init(uid=555, ts=None, sig=None, include_sig=False):
    p = {"auth_date": str(ts or int(time.time())),
         "query_id": "AAE-test",
         "user": json.dumps({"id": uid, "first_name": "Test"}, separators=(",", ":"))}
    if sig:
        p["signature"] = sig
    fields = dict(p)
    if sig and not include_sig:
        fields.pop("signature")       # Bot API 8+: signature dcs ga kirmaydi
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", core.TOKEN.encode(), hashlib.sha256).digest()
    p["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(p)


init = make_init()
check("to'g'ri initData qabul qilinadi",
      (api_app.verify(init) or {}).get("id") == 555)
check("buzilgan initData rad etiladi", api_app.verify(init[:-4] + "0000") is None)
check("hash'siz initData rad etiladi", api_app.verify("user=%7B%7D") is None)
check("signature (yangi Bot API) qabul qilinadi",
      (api_app.verify(make_init(sig="AbC123")) or {}).get("id") == 555)
check("signature dcs ichida bo'lgan eski variant ham qabul qilinadi",
      (api_app.verify(make_init(sig="AbC123", include_sig=True)) or {}).get("id") == 555)
check("sabab: bo'sh init -> no_init", api_app.verify_ex("")[1] == "no_init")
check("sabab: buzuq hash", api_app.verify_ex("auth_date=1&hash=deadbeef")[1] == "bad_hash")
check("sabab: eskagan", api_app.verify_ex(
    make_init(ts=int(time.time()) - 10 * 86400))[1] == "expired")
check("eskirgan initData rad etiladi",
      api_app.verify(make_init(ts=int(time.time()) - 10 * 86400)) is None)



# ------------------ 15. SHERIK TEKSHIRUVI TOPGAN HOLATLAR -----------------
# (a) chala (maydonlari yo'q) xat crash qilmasligi
st.r.hset("letter:990001", mapping={"sender": 990002})
chala = st.letter(990001)
check("chala xat o'qiladi", bool(chala) and chala["text"] == ""
      and chala["receiver"] == 0 and chala["offers"] == [], chala)

# (b) kunlik limit — mahalliy yarim tun
saved_now = st.now
st.now = lambda: dt.datetime(2026, 10, 24, 0, 10)      # 00:10 Toshkent
start_ts = st.day_start_ts()
st.r.hset(f"letter:{lid2}", "ts", start_ts - 60)       # ikkalasi ham kechagi
st.r.hset(f"letter:{lid}", "ts", start_ts + 60)
check("yarim tundan keyingi xat sanaladi", st.count_today_letters(101, start_ts) == 1)
st.r.hset(f"letter:{lid}", "ts", start_ts - 60)
check("kechagi xat bugungi limitga kirmaydi",
      st.count_today_letters(101, start_ts) == 0)
st.now = saved_now

# (c) "Yarashamiz" ikki marta bosilsa — bitta xabar
st.add_pair(1001, 1002)
l4 = st.add_letter(1001, "Yarashamizmi?", ["Kino"], "classic")
SENT.clear()
first_yes = FakeMsg(1002, {"a": "yes", "l": l4, "o": "Kino"})
asyncio.run(core.reply(first_yes))
second_yes = FakeMsg(1002, {"a": "yes", "l": l4, "o": "Kino"})
asyncio.run(core.reply(second_yes))
sender_msgs = [t for cid, t in SENT if cid == 1001 and "yarashamiz" in t]
check("takroriy 'yes' yuboruvchiga bir marta xabar beradi", len(sender_msgs) == 1,
      sender_msgs)
check("takroriy 'yes' holatni buzmaydi", st.letter(l4)["receiver"] == 1002)
check("takroriy 'yes' qayta javob beradi",
      any("Allaqachon" in (a or "") for a in second_yes.answers), second_yes.answers)

# (d) kunlik savol javobi HTML-escape qilinadi
st.add_pair(1101, 1102)
pid2 = st.pair_of(1101)[0]
st.put(pid2, "kq", 1101, ["<b>salom</b>"])
st.put(pid2, "kq", 1102, ["<script>x</script>"])
SENT.clear()
asyncio.run(core.after(1101, st.pair_of(1101), "kq"))
kq_msgs = [t for cid, t in SENT if "javobi" in t]
check("kunlik savol javobi escape qilinadi",
      bool(kq_msgs) and all("<b>salom</b>" not in t and "<script>" not in t
                            for t in kq_msgs), kq_msgs)
check("escape qilingan matn ko'rinadi",
      any("&lt;b&gt;salom&lt;/b&gt;" in t for t in kq_msgs), kq_msgs)


# ------------------------- 16. REFERRAL TIZIMI ---------------------------
st.add_pair(1202, 1203)
pid_ref = st.pair_of(1202)[0]
pts_before = st.get_pts(pid_ref)
SENT.clear()
asyncio.run(core.start(
    FakeOut(1201),
    CommandObject(prefix="/", command="start", args="ref_1202"),
    FSMContext(storage=core.dp.storage,
               key=StorageKey(bot_id=123456, chat_id=1201, user_id=1201))))
check("referral yozildi", st.r.get("ref:1201") == "1202")
check("referral darhol ball bermaydi", st.get_pts(pid_ref) == pts_before)
check("taklif qiluvchiga xabar ketdi",
      any(cid == 1202 for cid, _ in SENT), SENT)
check("o'zini taklif qilib bo'lmaydi", st.set_ref(1202, 1202) is False)
check("takroriy referral hisoblanmaydi", st.set_ref(1201, 1202) is False)

st.add_letter(1201, "Birinchi xatim", ["Kino"], "classic")
asyncio.run(core.reward_ref(1201))
check("birinchi xatdan keyin +10 ball", st.get_pts(pid_ref) == pts_before + 10,
      st.get_pts(pid_ref))
asyncio.run(core.reward_ref(1201))
check("referral mukofoti bir marta", st.get_pts(pid_ref) == pts_before + 10)
check("referral soni 1", st.refs(1202) == 1 and st.refs_ok(1202) == 1)

st.apply_ref_reward(1202, 3)
check("3 ta taklif -> 7 kun premium", st.is_prem(1202) and st.prem_days(1202) >= 6)
check("referral matni", "ref_1202" in core.invite_text(1202, "testbot"))

# premium fermasi yo'qligi: 10 ta taklif -> 7 + 30 = 37 kun (300 emas)
st.add_pair(2001, 2002)
for i in range(10):
    nu = 3000 + i
    st.set_ref(nu, 2001)
    asyncio.run(core.reward_ref(nu))
farm_days = st.prem_days(2001)
check("10 taklif -> 37 kun (farm yo'q)", 30 <= farm_days <= 37, farm_days)
check("tasdiqlangan takliflar 10", st.refs_ok(2001) == 10, st.refs_ok(2001))

# eski (xat yozgan) foydalanuvchi referral bo'la olmaydi
st.add_letter(4001, "eski xat", ["Kino"], "classic")
check("eski foydalanuvchi referral bo'la olmaydi", st.set_ref(4001, 2002) is False)
# botni ochgan, lekin hali xat yozmagan do'st — taklif qilina oladi
st.touch(4501)
check("botni ochgan do'st taklif bo'ladi", st.set_ref(4501, 2002) is True)

# taklif/shikoyat kalitlarida TTL bor
l_ttl = st.add_letter(4601, "ttl", ["Kino"], "classic")
st.seen(l_ttl, 4602)
check("seen TTL", st.r.ttl(f"seen:{l_ttl}") > 0, st.r.ttl(f"seen:{l_ttl}"))
st.add_report(l_ttl, 4602, 4601, "x")
check("report TTL", st.r.ttl(f"rep:4602:{l_ttl}") > 0,
      st.r.ttl(f"rep:4602:{l_ttl}"))

# --------------------- 17. ESLATMA SOZLAMALARI ---------------------------
st.add_pair(1301, 1302)
st.touch(1301)
st.touch(1302)
st.now = lambda: dt.datetime(2026, 10, 23, 20, 0)
st.set_reminders(1301, False)
msgs_off = asyncio.run(core.run_reminders())
check("eslatma o'chirilganda yuborilmaydi",
      all(u != 1301 for u, _t, _k in msgs_off),
      [(u, t[:20]) for u, t, _k in msgs_off])
st.set_reminders(1301, True)
check("eslatma qayta yoqiladi", st.reminders_on(1301) is True)
st.set_reminders(1303, "0")
check("'0' matni -> o'chirilgan", st.reminders_on(1303) is False)
st.set_reminders(1304, "false")
check("'false' matni -> o'chirilgan", st.reminders_on(1304) is False)
st.set_reminders(1305, "1")
check("'1' matni -> yoqilgan", st.reminders_on(1305) is True)

# -------------------- 18. SHIKOYAT / MODERATSIYA -------------------------
before_rep = st.count_reports()
core.ADMIN_ID = "424242"
SENT.clear()
st.add_pair(1401, 1402)
l_report = st.add_letter(1401, "yomon xat", ["Kino"], "classic")
# xatni ko'rmagan odam shikoyat qila olmaydi
m_unseen = FakeMsg(1403, {"a": "report", "l": l_report})
asyncio.run(core.reply(m_unseen))
check("ko'rmagan odam shikoyat qila olmaydi",
      any("topilmadi" in (a or "") for a in m_unseen.answers), m_unseen.answers)
st.seen(l_report, 1402)
m_rep = FakeMsg(1402, {"a": "report", "l": l_report})
asyncio.run(core.reply(m_rep))
check("shikoyat yozildi", st.count_reports() == before_rep + 1)
check("qabul qilinmagan xatda blok yo'q (begona forward)",
      st.is_blocked(1402, 1401) is False)
check("adminga shikoyat xabari ketdi",
      any(cid == 424242 and "Shikoyat" in txt for cid, txt in SENT), SENT)
check("shikoyatga javob berildi",
      any("tekshiradi" in (a or "") for a in m_rep.answers), m_rep.answers)
# takroriy shikoyat hisoblanmaydi
m_rep2 = FakeMsg(1402, {"a": "report", "l": l_report})
asyncio.run(core.reply(m_rep2))
check("takroriy shikoyat hisoblanmaydi", st.count_reports() == before_rep + 1)
check("takroriy shikoyatga javob",
      any("allaqachon" in (a or "") for a in m_rep2.answers), m_rep2.answers)

# qabul qilingan xat shikoyati -> blok
l_yes = st.add_letter(1401, "yana bir xat", ["Kino"], "classic")
st.seen(l_yes, 1402)
st.set_receiver(l_yes, 1402)
m_rep3 = FakeMsg(1402, {"a": "report", "l": l_yes})
asyncio.run(core.reply(m_rep3))
check("qabul qilingan xatda blok ishlaydi", st.is_blocked(1402, 1401) is True)
check("blok haqida javob",
      any("boshqa xat kelmaydi" in (a or "") for a in m_rep3.answers), m_rep3.answers)

# bloklangandan keyin javob yuborilmaydi
SENT.clear()
m_blk = FakeMsg(1402, {"a": "reply", "l": l_yes, "t": "salom"})
asyncio.run(core.reply(m_blk))
check("bloklangandan keyin javob ketmaydi",
      not any(cid == 1401 for cid, _ in SENT)
      and any("olmaslik" in (a or "") for a in m_blk.answers), m_blk.answers)
core.ADMIN_ID = ""

# ------------------------- 19. ADMIN ANALITIKA ---------------------------
stats = st.admin_stats()
check("admin: bugungi xatlar", stats["letters_today"] >= 1, stats["letters_today"])
check("admin: bugun faol", stats["active_today"] >= 1, stats["active_today"])
check("admin: yangi foydalanuvchilar", stats["new_today"] >= 1, stats["new_today"])
check("admin: shikoyatlar", stats["reports"] >= 1, stats["reports"])
check("admin: referral", stats["refs"] >= 1, stats["refs"])

# --------------------- 20. ILOVA: REFERRAL / ESLATMA ---------------------
os.environ["BOT_USERNAME"] = "testbot"
me2 = api_app._me(1202, {"first_name": "Ref"})
check("ilova: taklif havolasi", me2["invite"].endswith("start=ref_1202"), me2["invite"])
check("ilova: taklif soni", me2["refs"] == 1 and me2["refsOk"] == 1,
      (me2["refs"], me2["refsOk"]))
check("ilova: eslatma holati", me2["remind"] is True)
check("ilova: eslatmani o'chirish",
      api_app._remind(1202, {"on": False})["remind"] is False
      and st.reminders_on(1202) is False)
api_app._remind(1202, {"on": True})
check("ilova: eslatmani yoqish", st.reminders_on(1202) is True)
check("ilova: 'false' matni o'chiradi",
      api_app._remind(1202, {"on": "false"})["remind"] is False
      and st.reminders_on(1202) is False)
api_app._remind(1202, {"on": True})
st.set_reminders(4701, True)
check("'on' yo'q bo'lsa holat o'zgarmaydi",
      api_app._remind(4701, {})["remind"] is True)
st.set_reminders(4702, False)
check("'on' yo'q bo'lsa o'chirilgan qoladi",
      api_app._remind(4702, {})["remind"] is False)


# ------------------- 21. DIZAYN TIZIMI VA MAVZULAR -----------------------
themes = dict(core.THEMES)
ids = [t for t, _ in core.THEMES]
check("yangi mavzular qo'shilgan",
      {"marmar", "neon", "paper"} <= set(ids), ids)
check("marmar bepul, neon/paper premium",
      "marmar" not in core.PREMIUM_THEMES
      and core.theme_ok("marmar", 99999) is True
      and {"neon", "paper"} <= core.PREMIUM_THEMES
      and core.theme_ok("neon", 99999) is False)
form = api_app._form(101, {})
check("ilova barcha mavzularni ko'rsatadi",
      {t["id"] for t in form["themes"]} == set(ids), len(form["themes"]))
js = open(os.path.join(ROOT, "mini_app/app.js"), encoding="utf-8").read()
css = open(os.path.join(ROOT, "mini_app/style.css"), encoding="utf-8").read()

# har mavzu: nom, PNG rangi, qog'oz va karta uslubi, swatch
missing = [t for t in ids if f"{t}:" not in js]
check("JS: har mavzuda nom va rang bor", not missing, missing)
missing_css = [t for t in ids if t != "classic"
               and (f".pl-inner.theme-{t}" not in css or f".card.theme-{t}" not in css)]
check("CSS: har mavzuda karta va qog'oz uslubi", not missing_css, missing_css)
missing_sw = [t for t in ids if f'.tbtn[data-theme="{t}"]' not in css]
check("CSS: har mavzuda rangli nishon", not missing_sw, missing_sw)
check("yorqin mavzular uchun to'q matn",
      "CARD_INK" in js and "marmar:" in js.split("CARD_INK")[1]
      and "paper:" in js.split("CARD_INK")[1])
check("CSS: reduced-motion qo'llab-quvvatlanadi",
      "prefers-reduced-motion" in css)

# --- bezak: kayfiyat presets, emoji pechat, muhr rangi ---
check("mood/pechat/muhr doimiylari",
      bool(core.STAMPS) and "🙏" in core.STAMPS and bool(core.SEALS.get("gold"))
      and set(core.MOODS) == {"sorry", "love", "miss", "meet"})
_lid = st.add_letter(4811, "test xat", ["kinoga"], "love", stamp="🌹", seal="gold")
_L = st.letter(_lid)
check("pechat va muhr xatga saqlanadi",
      _L["stamp"] == "🌹" and _L["seal"] == "gold")
_old = st.add_letter(4812, "eski xat", ["kinoga"], "classic")
check("eski xatlar buzilmaydi (pechat bo'sh)",
      st.letter(_old)["stamp"] == "" and st.letter(_old)["seal"] == "")
_Lv = api_app._letter(4811, {"l": _lid})
check("api xat javobida pechat va muhr bor",
      _Lv.get("stamp") == "🌹" and _Lv.get("seal") == "gold")
_app_src = open(os.path.join(ROOT, "api/app.py"), encoding="utf-8").read()
check("api: pechat/muhr faqat ruxsat etilganlar",
      "stamp not in core.STAMPS" in _app_src
      and "seal not in core.SEALS" in _app_src)
check("JS: kayfiyat presetlari", "Tez kayfiyat" in js and "MOOD" in js)
_lhtml = open(os.path.join(ROOT, "mini_app/letter.html"), encoding="utf-8").read()
check("letter.html: pechat va imzo",
      "stamp-badge" in _lhtml and "letter-sign" in _lhtml)

# CSS qavslari muvozanati (sintaksis tekshiruvi)
check("CSS qavslari muvozanatli",
      css.count("{") == css.count("}") and css.count("(") == css.count(")"))

# auth xatosi uchun foydalanuvchiga tushunarli karta
check("JS: auth kartasi va 'Botni ochish'",
      "authCard" in js and "Botni ochish" in js and "no_init" in js)
check("JS: har bo'limda auth tekshiruvi",
      js.count("r.err === 'auth'") >= 4 and "f.err === 'auth'" in js)
check("api: GET config bot nomini beradi",
      "def do_GET" in open(os.path.join(ROOT, "api/app.py"), encoding="utf-8").read())
check("check endpoint: bot diagnostikasi (?bot=1)",
      "bot=1" in open(os.path.join(ROOT, "api/check.py"), encoding="utf-8").read())

# ------------------------- 22. VAQT KAPSULASI ----------------------------
check("kapsula premium (bepul uchun yopiq)",
      api_app._capsule_new(99999, {"text": "x", "days": 30})["err"] == "premium")

st.add_prem(7001, 30)
res = api_app._capsule_new(7001, {"text": "Kelajakdagi xat", "days": 30,
                                  "theme": "classic"})
check("kapsula yaratildi", res["ok"] and "start=c_" in res["link"], res)
cid, token = res["id"], res["token"]
check("matn URL'da yo'q", "Kelajakdagi" not in res["link"])

early = api_app._capsule_open(7002, {"t": token})
check("erta ochib bo'lmaydi", early["ok"] and early["locked"] is True
      and "text" not in early, early)

st.r.hset(f"capsule:{cid}", "open_at", int(time.time()) - 5)
opened = api_app._capsule_open(7002, {"t": token})
check("vaqti kelganda ochiladi",
      opened["ok"] and opened.get("text") == "Kelajakdagi xat", opened)
check("qabul qiluvchi yozildi", st.capsule(cid)["receiver"] == 7002)
check("boshqa odam ocholmaydi",
      api_app._capsule_open(7003, {"t": token})["err"] == "not_yours")
check("yuboruvchi o'z kapsulasini ochadi",
      api_app._capsule_open(7001, {"t": token})["ok"] is True)
check("noto'g'ri token", api_app._capsule_open(7001, {"t": "yoq"})["err"] == "none")

# kunlik limit (3 ta)
for i in range(2):
    api_app._capsule_new(7001, {"text": f"x{i}", "days": 30})
check("kapsula kunlik limiti",
      api_app._capsule_new(7001, {"text": "x", "days": 30})["err"] == "limit")

# cron: vaqti kelgan kapsula xabarnomasi (bir marta)
c2 = st.add_capsule(7101, "cron xat", 30)
st.r.hset(f"capsule:{c2[0]}", "open_at", int(time.time()) - 5)
st.r.zadd("caps:due", {str(c2[0]): int(time.time()) - 5})
st.r.hset(f"capsule:{c2[0]}", "receiver", 7102)
msgs_caps = asyncio.run(core.run_reminders())
check("kapsula xabarnomasi yuborildi",
      any(u in (7101, 7102) and "kapsula" in t.lower() for u, t, _k in msgs_caps),
      [(u, t[:24]) for u, t, _k in msgs_caps])
for _u, _t, k in msgs_caps:          # cron kabi: har foydalanuvchi uchun alohida
    if k.startswith("cap:"):
        st.capsule_notified(int(k[4:]), _u)
msgs_caps2 = asyncio.run(core.run_reminders())
check("kapsula xabarnomasi takrorlanmaydi",
      all(u not in (7101, 7102) for u, _t, _k in msgs_caps2))

# qisman yetkazish: sender ketdi, receiver ketmadi -> faqat receiver qayta oladi
c3 = st.add_capsule(7401, "qisman kapsula", 30)
st.r.hset(f"capsule:{c3[0]}", "open_at", int(time.time()) - 5)
st.r.zadd("caps:due", {str(c3[0]): int(time.time()) - 5})
st.r.hset(f"capsule:{c3[0]}", "receiver", 7402)
st.capsule_notified(c3[0], 7401)
check("qisman: sender belgilandi, receiver yo'q",
      st.capsule_is_notified(c3[0], 7401)
      and not st.capsule_is_notified(c3[0], 7402))
kind_c3 = f"cap:{c3[0]}"
msgs_part = asyncio.run(core.run_reminders())
check("qisman: faqat receiver xabari qoldi",
      any(u == 7402 and k == kind_c3 for u, _t, k in msgs_part)
      and not any(u == 7401 and k == kind_c3 for u, _t, k in msgs_part),
      [(u, k) for u, _t, k in msgs_part if k == kind_c3])
st.capsule_notified(c3[0], 7402)
check("ikkalasi belgilangach navbatdan chiqadi",
      st.r.zscore("caps:due", str(c3[0])) is None)

# -------------------------- 23. SEVGI BILETLARI --------------------------
st.add_pair(7201, 7202)
check("juftliksiz bilet yuborilmaydi",
      api_app._coupon_new(7203, {"title": "🌙 Rejasiz kechqurun"})["err"] == "no_pair")
c_res = api_app._coupon_new(7201, {"title": "🎬 Kino tanlash huquqi"})
check("bilet yuborildi", c_res["ok"], c_res)
coupon_id = c_res["id"]
check("bepul kunlik limit (1 ta)",
      api_app._coupon_new(7201, {"title": "🌙 Rejasiz kechqurun"})["err"] == "limit")
st.add_prem(7201, 30)
check("premium cheksiz bilet",
      api_app._coupon_new(7201, {"title": "🌙 Rejasiz kechqurun"})["ok"] is True)
check("yuboruvchi ishlata olmaydi",
      api_app._coupon_use(7201, {"id": coupon_id})["err"] == "not_yours")
check("qabul qiluvchi ishlatadi",
      api_app._coupon_use(7202, {"id": coupon_id})["ok"] is True)
check("bilet ikki marta ishlatilmaydi",
      api_app._coupon_use(7202, {"id": coupon_id})["err"] == "already")
check("bilet holati used", st.coupon(coupon_id)["status"] == "used")
mine = api_app._coupons(7201)
check("biletlar ro'yxati", mine["ok"] and len(mine["coupons"]) >= 2
      and mine["titles"], len(mine["coupons"]))
check("admin: kapsula va biletlar",
      st.admin_stats()["capsules"] >= 3 and st.admin_stats()["coupons"] >= 2)

# ------------------- 24. UI / BOT INTEGRATSIYASI ------------------------
bot_src = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
check("JS: vaqt kapsulasi UI",
      "viewCapsuleOpen" in js and "capsulesSection" in js
      and "capsule_new" in js and "capsule_open" in js)
check("JS: sevgi biletlari UI",
      "couponsSection" in js and "coupon_use" in js and "coupon_new" in js)
check("CSS: kapsula/bilet uslublari",
      ".chip" in css and ".coupon" in css and ".linkbox" in css)
check("bot: kapsula havolasi va cron",
      "start=c_" in bot_src and "due_capsules" in bot_src)
check("bot: biletlar (premium limit)", "COUPON_FREE_PER_DAY" in bot_src)

# ------------------- 25. PRODUCTION TUZATISHLARI -------------------------
saved_url = os.environ.get("WEBAPP_URL")
os.environ["WEBAPP_URL"] = "https://example.vercel.app"
check("WEBAPP_URL domen -> /mini_app", core.app_url().endswith("/mini_app"),
      core.app_url())
os.environ["WEBAPP_URL"] = "https://example.vercel.app/mini_app"
check("WEBAPP_URL to'liq yo'l saqlanadi", core.app_url().endswith("/mini_app"))
os.environ["WEBAPP_URL"] = "example.vercel.app"
check("WEBAPP_URL sxemasiz -> https + /mini_app",
      core.app_url().startswith("https://") and core.app_url().endswith("/mini_app"),
      core.app_url())
os.environ["WEBAPP_URL"] = "https://example.vercel.app/?a=1"
check("WEBAPP_URL query saqlanadi",
      core.app_url() == "https://example.vercel.app/?a=1", core.app_url())
if saved_url is None:
    os.environ.pop("WEBAPP_URL", None)
else:
    os.environ["WEBAPP_URL"] = saved_url

# cron: global rate limiter va cap
import api.cron as api_cron  # noqa: E402
check("cron: global rate limiter (<=30/s)",
      hasattr(api_cron, "_Rate") and 1 <= api_cron.RATE <= 30, api_cron.RATE)
check("cron: MAX_MSGS cap va capped flag",
      api_cron.MAX_MSGS > 0 and "capped" in open(
          os.path.join(ROOT, "api/cron.py"), encoding="utf-8").read())

check("kelajakdagi auth_date rad etiladi",
      api_app.verify_ex(make_init(ts=int(time.time()) + 3600))[1] == "bad_date")

# sender avval ochsa ham partner ocholadi
st.add_prem(7301, 30)
r_s = api_app._capsule_new(7301, {"text": "sender first", "days": 30})
c_s, t_s = r_s["id"], r_s["token"]
st.r.hset(f"capsule:{c_s}", "open_at", int(time.time()) - 5)
check("sender birinchi ochadi", api_app._capsule_open(7301, {"t": t_s})["ok"])
check("sender ochgach partner ham ochadi",
      api_app._capsule_open(7302, {"t": t_s})["ok"] is True
      and st.capsule(c_s)["receiver"] == 7302)

# invite username Redis keshidan (tarmoqsiz)
saved_bu = os.environ.pop("BOT_USERNAME", None)
st.r.set("ybot:username", "redbot")
api_app._BOTNAME = None
check("invite Redis keshidan", "redbot" in api_app.invite_link(101))
api_app._BOTNAME = "testbot"
if saved_bu:
    os.environ["BOT_USERNAME"] = saved_bu

# diagnostika endpointi himoyasi
os.environ["SETUP_KEY"] = "secret123"
check("check: kalitsiz rad etiladi",
      api_check._key_ok("/api/check?bot=1") is False)
check("check: kalit bilan ochiladi",
      api_check._key_ok("/api/check?bot=1&s=secret123") is True)
os.environ.pop("SETUP_KEY", None)
check("check: SETUP_KEY yo'q -> ochiq",
      api_check._key_ok("/api/check?bot=1") is True)




# ------------------- 26. "MESSAGE NOT MODIFIED" HIMOYASI -----------------
from aiogram.exceptions import TelegramBadRequest  # noqa: E402


class _EditMsg:
    def __init__(self, msg):
        self.msg = msg

    async def edit_text(self, *a, **k):
        raise TelegramBadRequest(method=None, message=self.msg)

    async def edit_reply_markup(self, *a, **k):
        raise TelegramBadRequest(method=None, message=self.msg)


asyncio.run(core.safe_edit(
    _EditMsg("Bad Request: message is not modified: specified new message content"),
    "x"))
check("not modified xatosi yutiladi", True)
raised = False
try:
    asyncio.run(core.safe_edit(_EditMsg("Bad Request: message can't be edited"), "x"))
except TelegramBadRequest:
    raised = True
check("boshqa Telegram xatosi ko'tariladi", raised)


# ------------------- 27. YANGI PREMIUM O'YINLAR --------------------------
for _g in ("wyr", "td", "deep"):
    check(f"yangi o'yin {_g}", _g in core.GAMES and core.GAMES[_g].get("prem") is True)

st.add_pair(7501, 7502)
check("bepul wyr o'ynay olmaydi",
      api_app._answer(7501, {"g": "wyr", "data": [0, 0, 0, 0, 0]})["err"] == "premium")
st.add_prem(7501, 30)
st.add_prem(7502, 30)
games2 = {g["id"]: g for g in api_app._games(7501)["games"]}
check("wyr savollari (5 ta, variantlar bilan)",
      len(games2["wyr"]["qs"]) == 5 and isinstance(games2["wyr"]["qs"][0], list)
      and len(games2["wyr"]["qs"][0]) == 3, games2["wyr"]["qs"][:1])
check("td savoli", ("Haqiqat" in games2["td"]["qs"][0]
                     or "Jasorat" in games2["td"]["qs"][0]))
check("deep savoli", isinstance(games2["deep"]["qs"][0], str)
      and len(games2["deep"]["qs"][0]) > 10)

r1 = api_app._answer(7501, {"g": "td", "data": {}})
r2 = api_app._answer(7502, {"g": "td", "data": {}})
check("td: ikkalasi bajarsa natija", r1["waiting"] is True and r2["result"] is not None,
      (r1, r2))
rw1 = api_app._answer(7501, {"g": "wyr", "data": [0, 1, 0, 1, 0]})
rw2 = api_app._answer(7502, {"g": "wyr", "data": [0, 1, 0, 1, 0]})
check("wyr: ball hisoblandi", rw1["waiting"] is True and rw2["result"] is not None,
      rw2)

SENT.clear()
dp1 = api_app._answer(7501, {"g": "deep", "data": ["mening javobim"]})
dp2 = api_app._answer(7502, {"g": "deep", "data": ["uning javobi"]})
check("deep: javoblar almashildi",
      dp1["waiting"] is True and dp2["result"] is not None
      and any("Chuqur" in t for _c, t in SENT),
      [(c, t[:30]) for c, t in SENT][-2:])

_q, _opts = core.qtext("wyr", 0)
_a, _b = _opts
check("bot: wyr savol matni", "yoki" in _q and _a and _b)
check("bot: td/deep kunlik savol", bool(core.td_of_day()) and bool(core.deep_of_day()))
# 3 variantli yangi o'yinlar (tl / hot) — bot ham, ilova ham bittadan ko'proq tugma
_tlq, _tlo = core.qtext("tl", core.qidx("tl", 0))
check("bot: tl 3 variant", len(_tlo) == 3 and _tlq)
_hotq, _hoto = core.qtext("hot", core.qidx("hot", 0))
check("bot: hot 3 variant", len(_hoto) == 3 and _hotq == core.HOT[core.qidx("hot", 0)])

idx_html = open(os.path.join(ROOT, "mini_app/index.html"), encoding="utf-8").read()
check("splash logotip (HTML)", 'id="splash"' in idx_html and "splash-logo" in idx_html)
check("splash CSS/JS", ".splash-screen" in css and "hideSplash" in js)

# ------------- 28. KAYFIYAT / OVOZ / AI / YANGI O'YINLAR ----------------
check("kayfiyat: set/today", st.set_mood(7901, 4) == 4 and st.mood_today(7901) == 4)
check("kayfiyat: noto'g'ri qiymat", st.set_mood(7901, 9) == 0)
check("kayfiyat: tarix", st.mood_history(7901, 3)[-1] == 4)
check("mood API", api_app._mood(7901, {"m": 5})["mood"] == 5)
check("mood API xato", api_app._mood(7901, {"m": "x"})["err"] == "bad_mood")
me_m = api_app._me(7901, {"first_name": "M"})
check("me: kayfiyat maydonlari", me_m["mood"] == 5 and "moodIcons" in me_m)

for _g in ("nhi", "fin", "comp"):
    check(f"yangi o'yin {_g}", _g in core.GAMES)
st.add_pair(7902, 7903)
g3 = {g["id"]: g for g in api_app._games(7902)["games"]}
check("nhi savollari", len(g3["nhi"]["qs"]) == 5 and g3["nhi"]["opt"] == ["Ha", "Yo'q"])
check("comp savollari (premium)", len(g3["comp"]["qs"]) == 6 and g3["comp"]["locked"] is True)
check("fin savoli", isinstance(g3["fin"]["qs"][0], str) and len(g3["fin"]["qs"][0]) > 5)
check("nhi bepul javob",
      api_app._answer(7902, {"g": "nhi", "data": [0, 1, 0, 1, 0]})["waiting"] is True)
check("comp premium (bepul)",
      api_app._answer(7902, {"g": "comp", "data": [0] * 6})["err"] == "premium")

# --- yangi o'yinlar: bepul va premium alohida ---
for _g in ("tl", "f5", "hot", "date", "goal"):
    check(f"yangi o'yin {_g}", _g in core.GAMES)
check("yangi o'yinlar: bepul/premium ajratilgan",
      not core.GAMES["tl"].get("prem") and not core.GAMES["f5"].get("prem")
      and core.GAMES["hot"].get("prem") and core.GAMES["date"].get("prem")
      and core.GAMES["goal"].get("prem"),
      {k: core.GAMES[k].get("prem") for k in ("tl", "f5", "hot", "date", "goal")})
check("tl savollari (5 ta, 3 variant)",
      len(g3["tl"]["qs"]) == 5 and all(len(x) == 4 for x in g3["tl"]["qs"]),
      g3["tl"]["qs"][:1])
check("hot savollari (6 ta, 3 variant)",
      len(g3["hot"]["qs"]) == 6 and g3["hot"]["opt"] == core.HOT_OPT
      and len(g3["hot"]["opt"]) == 3, g3["hot"].get("opt"))
check("f5 / date / goal savollari matni",
      all(isinstance(g3[k]["qs"][0], str) and len(g3[k]["qs"][0]) > 20
          for k in ("f5", "date", "goal")),
      {k: g3[k]["qs"][0][:30] for k in ("f5", "date", "goal")})
check("td HTML belgilari mini ilovada tozalangan",
      "<b>" not in g3["td"]["qs"][0] and "Haqiqat" in g3["td"]["qs"][0],
      g3["td"]["qs"][0][:40])
check("bepul tl o'ynaydi (3 variantli javob)",
      api_app._answer(7902, {"g": "tl", "data": [0, 1, 2, 0, 1]})["waiting"] is True)
check("noto'g'ri variant raqami rad etiladi",
      api_app._answer(7903, {"g": "tl", "data": [0, 1, 3, 0, 1]})["err"] == "bad_data")
check("premium hot (bepul o'ynay olmaydi)",
      api_app._answer(7902, {"g": "hot", "data": [0] * 6})["err"] == "premium")
check("premium date (bepul o'ynay olmaydi)",
      api_app._answer(7902, {"g": "date", "data": ["reja"]})["err"] == "premium")
check("bepul f5 mission",
      api_app._answer(7903, {"g": "f5", "data": {}})["waiting"] is True)

orig_coach = core.ai_helper.coach_chat
core.ai_helper.coach_chat = lambda h, q: "1) Hissiyotingizni ayting. 2) Tinch o'tiring."
st.add_prem(7904, 30)
m_c = FakeOut(7904, text="/maslahat nima qilay?")
asyncio.run(core.coach_cmd(m_c))
check("AI maslahat (premium)",
      any("Hissiyotingizni" in (a or "") for a in m_c.answers), m_c.answers)
m_f = FakeOut(7905, text="/maslahat x")
asyncio.run(core.coach_cmd(m_f))
check("AI maslahat premium gate",
      any("premium" in (a or "").lower() for a in m_f.answers), m_f.answers)
for _i in range(2):
    asyncio.run(core.coach_cmd(FakeOut(7904, text="/maslahat yana")))
m_lim = FakeOut(7904, text="/maslahat yana")
asyncio.run(core.coach_cmd(m_lim))
check("AI maslahat kunlik limit",
      any("limit" in (a or "").lower() for a in m_lim.answers), m_lim.answers)
check("AI suhbat tarixi saqlandi", len(st.coach_history(7904)) >= 4,
      st.coach_history(7904))
m_clr = FakeOut(7904, text="/maslahat tozalash")
asyncio.run(core.coach_cmd(m_clr))
check("AI suhbat tozalanadi", st.coach_history(7904) == [],
      st.coach_history(7904))

# ai_helper: tarix promptga qo'shiladi
_captured = {}
_orig_ask = core.ai_helper._ask
def _fake_ask(prompt, n=300):
    _captured["p"] = prompt
    return "javob"
core.ai_helper._ask = _fake_ask
core.ai_helper.coach("savol", [{"r": "user", "t": "oldingi gap"}])
check("AI: tarix promptda", "Oldingi suhbat" in _captured.get("p", "")
      and "oldingi gap" in _captured.get("p", ""))
core.ai_helper._ask = _orig_ask
core.ai_helper.coach_chat = orig_coach


async def _fake_send_voice(chat_id, file_id, **kw):
    SENT.append((chat_id, "voice:" + file_id))


core.bot.send_voice = _fake_send_voice


class FakeVoiceMsg(FakeOut):
    def __init__(self, uid, file_id="F1", duration=10):
        super().__init__(uid)
        self.voice = types.SimpleNamespace(file_id=file_id, duration=duration)


class St2:
    def __init__(self):
        self.cur = None

    async def set_state(self, s):
        self.cur = s

    async def get_state(self):
        return self.cur

    async def clear(self):
        self.cur = None

    async def update_data(self, **k):
        pass


st.add_pair(7906, 7907)
m_v0 = FakeOut(7906)
asyncio.run(core.voice_cmd(m_v0, St2()))
check("ovozli xat premium",
      any("premium" in (a or "").lower() for a in m_v0.answers), m_v0.answers)
st.add_prem(7906, 30)
SENT.clear()
asyncio.run(core.voice_cmd(FakeOut(7906), St2()))
mv = FakeVoiceMsg(7906)
asyncio.run(core.voice_got(mv, St2()))
check("ovozli xabar yuborildi",
      any(cid == 7907 and t.startswith("voice:") for cid, t in SENT)
      and st.voices_today(7906) == 1, SENT)
mv_long = FakeVoiceMsg(7906, duration=120)
asyncio.run(core.voice_got(mv_long, St2()))
check("uzun ovoz rad etiladi",
      any("uzun" in (a or "").lower() for a in mv_long.answers))
check("JS: kayfiyat UI", "moodSection" in js and "Kayfiyat barometri" in js)

# ------------------- 29. XAT OCHILISH SAHNASI ---------------------------
check("JS: sahna (buildStage/showStage)",
      "buildStage" in js and "showStage" in js and "lstage" in js)
check("JS: yurak portlashi", "function burst" in js and "burst()" in js)
check("JS: xat va kapsula sahnalari", js.count("showStage(") >= 3, js.count("showStage("))
check("CSS: sahna uslublari",
      ".lstage" in css and ".lpaper" in css and "paperIn" in css)
check("CSS: portlash animatsiyasi", ".burst" in css and "burstFly" in css)
check("cache-busting v20", "app.js?v=20" in idx_html
      and "style.css?v=20" in idx_html)

# ------------------- 30. XAT SAHNASI 2.0 (ovoz/parallaks) ----------------
check("JS: ochilish ovozi", "playOpenSound" in js and "AudioContext" in js)
check("JS: 3D parallaks", "startTilt" in js and "deviceorientation" in js)
check("JS: shablon zarralari", "buildParticles" in js and "lparts" in js)
check("JS: 'ochildi' muhr", "lstamp" in js and "OCHILDI" in js)
check("CSS: zarralar va muhr",
      ".lparts" in css and ".lstamp" in css and "stampIn" in css)
check("CSS: parallaks (translate)", "--px" in css and "--py" in css)
check("cache-busting v20 (splash)", "app.js?v=20" in idx_html)
check("bot: xat havolasida ism", '"n": st.r.get' in bot_src)
check("api: kapsula fromName", "fromName" in open(os.path.join(ROOT, "api/app.py"),
                                                   encoding="utf-8").read())
check("kapsula javobida fromName", "fromName" in api_app._capsule_open(7301, {"t": t_s}))

# ------------------- 31. BIZNING HIKOYA + AI CHAT -----------------------
check("story: premium gate", api_app._story(7902)["err"] == "premium")
st.add_prem(7902, 30)
st.add_prem(7908, 30)
check("story: juftlik kerak", api_app._story(7908)["err"] == "no_pair")
_st = api_app._story(7902)
check("story: maydonlar", _st["ok"] and {"user", "partner", "days", "pts",
      "streak", "letters", "quotes", "topTheme"} <= set(_st), _st)
check("JS: hikoya slaydlari",
      "storySection" in js and "drawStorySlide" in js and "STORY_W" in js)
check("CSS: hikoya rasmi", ".story-img" in css)
# "Bizning hikoya" ishlamasligining sababi: bitta await xato butun "Hisobim" ni
# tushirar edi — endi har bir bo'lim mustaqil + api timeout + xato UI da ko'rsatiladi
check("Hisobim: bo'limlar mustaqil (bittasi xato boshqasini tushirmaydi)",
      "const one = async (fn)" in js and "await one(storySection)" in js
      and "await one(couponsSection)" in js)
check("hikoya: rasm chizishda xato bo'limni buzmaydi",
      ("Rasmni yaratib bo‘lmadi" in js) or ("Rasmni yaratib bo'lmadi" in js))
check("api: timeout (sekin server butun sahifani ushlab turmaydi)",
      "AbortController" in js and "ac.abort()" in js)
check("Bog'im: yuklanma + xato holati qayta urinish bilan",
      "Yuklanmoqda" in js and "setTab('garden')" in js
      and (("Ma’lumotni yuklab bo‘lmadi" in js)
           or ("Ma'lumotni yuklab bo'lmadi" in js)))
check("AI: suhbat funksiyasi", hasattr(core.ai_helper, "coach_chat"))

# ------------------- 32. SPLASH LOGO v3 (bot avatarining o'zi) ----------
check("splash: logo rasmi (bot avatarining aynan o'zi)",
      "splash-logo" in idx_html and "logo.jpg" in idx_html
      and "splash-glow" in idx_html)
check("splash: logo fayli mavjud va yengil",
      os.path.exists(os.path.join(ROOT, "mini_app/logo.jpg"))
      and os.path.getsize(os.path.join(ROOT, "mini_app/logo.jpg")) < 60000,
      os.path.getsize(os.path.join(ROOT, "mini_app/logo.jpg"))
      if os.path.exists(os.path.join(ROOT, "mini_app/logo.jpg")) else "yo'q")
check("splash: logo nusxasi sinxron",
      open(os.path.join(ROOT, "mini_app/logo.jpg"), "rb").read()
      == open(os.path.join(ROOT, "public/mini_app/logo.jpg"), "rb").read())
check("splash: minimal ko'rish vaqti", "SPLASH_MIN" in js and "1900" in js)
check("splash: kirish va glow animatsiyasi",
      "logoIn" in css and "glowPulse" in css and "floatY" in css)
check("splash: zaxira yopilish (6s)", "splashOut .7s ease 6s" in css)
check("splash: reduced-motion hurmat qilinadi",
      "prefers-reduced-motion:reduce" in css
      and ".splash-logo{opacity:1" in css)

# ------------------- 33. HAFTALIK HISOBOT (admin) -----------------------
_ws = st.week_stats()
check("haftalik: maydonlar", {"week", "totals", "from", "to"} <= set(_ws))
check("haftalik: matn",
      all(x in core.weekly_text(_ws) for x in ("Haftalik", "Yangi", "Premium")))
_saved_admin = core.ADMIN_ID
_saved_now = st.now
core.ADMIN_ID = "7009"
st.now = lambda: dt.datetime(2026, 11, 2, 20, 0)      # dushanba
SENT.clear()
_ok1 = asyncio.run(core.send_weekly_report())
_ok2 = asyncio.run(core.send_weekly_report())
_ok3 = asyncio.run(core.send_weekly_report(force=True))
check("haftalik: yuborildi", bool(_ok1) and any(c == 7009 for c, _ in SENT), SENT)
check("haftalik: takrorlanmaydi", _ok2 is False)
check("haftalik: force ishlaydi", _ok3 is True)
core.ADMIN_ID = _saved_admin
st.now = _saved_now
m_rep = FakeOut(1, text="/report")
asyncio.run(core.report_cmd(m_rep))
check("haftalik: begona /report olmaydi", m_rep.answers == [], m_rep.answers)

# ------------------- 34. KANAL KONTENTI / KUNLIK POST -------------------
import importlib  # noqa: E402
_ch = json.load(open(os.path.join(ROOT, "content/channel_posts.json"), encoding="utf-8"))
check("kanal: 30 kunlik kontent", len(_ch["daily"]) >= 30 and len(_ch["weekly"]) >= 4,
      (len(_ch["daily"]), len(_ch["weekly"])))
check("kanal: hafta kontenti qo'shilgan (37+5)",
      len(_ch["daily"]) >= 37 and len(_ch["weekly"]) >= 5,
      (len(_ch["daily"]), len(_ch["weekly"])))
check("kanal: 2-batch (47+6)",
      len(_ch["daily"]) >= 47 and len(_ch["weekly"]) >= 6,
      (len(_ch["daily"]), len(_ch["weekly"])))
check("kanal: matnlar takrorlanmaydi",
      len({p["text"].strip() for p in _ch["daily"] + _ch["weekly"]})
      == len(_ch["daily"]) + len(_ch["weekly"]))
check("kanal: matnlar to'liq", all((p.get("text") or "").strip() for p in _ch["daily"]))
check("kanal: poll variantlari",
      all(len(p.get("options") or []) >= 2
          for p in _ch["daily"] if p.get("type") == "poll"))

os.environ["CRON_SECRET"] = "test-secret"
import api.channel as ch  # noqa: E402
importlib.reload(ch)
_it, _kind, _idx, _day = ch._pick(dt.datetime(2026, 11, 2, 9, 0))
check("kanal: dushanba weekly", _kind == "weekly" and _day == "2026-11-02")
_it2, _kind2, _idx2, _day2 = ch._pick(dt.datetime(2026, 11, 3, 9, 0))
check("kanal: seshanba daily", _kind2 == "daily" and _day2 == "2026-11-03")
check("kanal: kalitsiz rad", ch._key_ok("/api/channel", {}) is False)
check("kanal: kalit bilan", ch._key_ok("/api/channel?s=test-secret", {}) is True)
os.environ["SETUP_KEY"] = "setup-test"
check("kanal: SETUP_KEY bilan ham ochiladi",
      ch._key_ok("/api/channel?s=setup-test", {}) is True)
check("kanal: noto'g'ri kalit rad",
      ch._key_ok("/api/channel?s=nope", {}) is False)
os.environ.pop("SETUP_KEY", None)
os.environ.pop("CRON_SECRET", None)
check("kanal: vercel cron", any(c.get("path") == "/api/channel"
      for c in json.load(open(os.path.join(ROOT, "vercel.json")))["crons"]))

# --------------- 35. TO'LOV HIMOYASI / TRIAL / PROMO / FEEDBACK ----------
check("to'lov: charge bir marta hisobga olinadi", st.claim_charge("ch_test_1") is True)
check("to'lov: replay rad etiladi", st.claim_charge("ch_test_1") is False)
check("to'lov: bo'sh charge rad etiladi", st.claim_charge("") is False)
check("to'lov: summa mos", core.pay_amount_ok("month", core.PRICES["month"], "XTR"))
check("to'lov: summa mos emas",
      core.pay_amount_ok("month", core.PRICES["month"] - 1, "XTR") is False)
check("to'lov: valyuta XTR bo'lishi shart",
      core.pay_amount_ok("month", core.PRICES["month"], "USD") is False)
check("to'lov: payload o'qiladi",
      core.pay_kind("prem:month:777") == "month"
      and core.pay_kind("gift:777") == "gift"
      and core.pay_kind("premium_7902") == "month"
      and core.pay_kind("boshqa") is None)


class FakePayMsg(FakeMsg):
    def __init__(self, uid, payload, amount, currency="XTR", charge="ch_x"):
        super().__init__(uid)
        self.successful_payment = types.SimpleNamespace(
            invoice_payload=payload, total_amount=amount,
            currency=currency, telegram_payment_charge_id=charge)


class FakePre:
    def __init__(self, payload, amount, currency="XTR"):
        self.invoice_payload = payload
        self.total_amount = amount
        self.currency = currency
        self.ok = None
        self.err = None

    async def answer(self, ok=True, error_message=None):
        self.ok, self.err = ok, error_message


_p_ok = FakePre("prem:month:555", core.PRICES["month"])
asyncio.run(core.pre(_p_ok))
check("pre_checkout: to'g'ri summa qabul qilinadi", _p_ok.ok is True)
_p_bad = FakePre("prem:month:555", 1)
asyncio.run(core.pre(_p_bad))
check("pre_checkout: noto'g'ri summa rad etiladi",
      _p_bad.ok is False and bool(_p_bad.err), (_p_bad.ok, _p_bad.err))
_p_none = FakePre("boshqa:1", core.PRICES["month"])
asyncio.run(core.pre(_p_none))
check("pre_checkout: notanish payload rad etiladi", _p_none.ok is False)

_m_pay = FakePayMsg(9101, "prem:month:9101", core.PRICES["month"], charge="ch_ok_1")
asyncio.run(core.paid(_m_pay))
check("to'lov: premium faollashadi",
      st.is_prem(9101) and st.prem_days(9101) >= 29, st.prem_days(9101))
_days_before = st.prem_days(9101)
_m_replay = FakePayMsg(9101, "prem:month:9101", core.PRICES["month"],
                       charge="ch_ok_1")
asyncio.run(core.paid(_m_replay))
check("to'lov: replay premium qo'shmaydi", st.prem_days(9101) == _days_before,
      st.prem_days(9101))
check("to'lov: replay xabari",
      any("allaqachon" in (a or "").lower() for a in _m_replay.answers),
      _m_replay.answers)
_m_bad_pay = FakePayMsg(9102, "prem:month:9102", 1, charge="ch_bad_1")
asyncio.run(core.paid(_m_bad_pay))
check("to'lov: noto'g'ri summa premium bermaydi", not st.is_prem(9102),
      st.prem_days(9102))
check("to'lov: noto'g'ri summa xabari",
      any("mos emas" in (a or "") for a in _m_bad_pay.answers), _m_bad_pay.answers)
_m_gift = FakePayMsg(9103, "gift:9103", core.PRICES["gift"], charge="ch_gift_1")
asyncio.run(core.paid(_m_gift))
check("to'lov: sovg'a havolasi beriladi",
      any("gift_" in (a or "") for a in _m_gift.answers), _m_gift.answers)

# --- yangi: Mini App invoysi (premium_<user_id>, 50 XTR) ---
_p_prem = FakePre("premium_7902", api_app.PREMIUM_STARS)
asyncio.run(core.pre(_p_prem))
check("pre_checkout: premium_ invoys qabul qilinadi", _p_prem.ok is True)
_p_prem_bad = FakePre("premium_7902", 1)
asyncio.run(core.pre(_p_prem_bad))
check("pre_checkout: premium_ noto'g'ri summa rad etiladi",
      _p_prem_bad.ok is False)

async def _fake_invoice_link(*a, **k):
    return "https://t.me/invoice/fake_premium_7902"
core.bot.create_invoice_link = _fake_invoice_link
_r_inv = api_app._invoice(7902, {})
check("invoice: havola va payload qaytaradi",
      _r_inv.get("ok") is True
      and str(_r_inv.get("link", "")).startswith("https://")
      and _r_inv.get("payload") == "premium_7902")

_m_inv_pay = FakePayMsg(7902, "premium_7902", api_app.PREMIUM_STARS,
                        charge="ch_inv_1")
asyncio.run(core.paid(_m_inv_pay))
check("invoice to'lov: premium faollashadi",
      st.is_prem(7902) and st.prem_days(7902) >= 29, st.prem_days(7902))
_days_inv_before = st.prem_days(7902)
_m_inv_replay = FakePayMsg(7902, "premium_7902", api_app.PREMIUM_STARS,
                           charge="ch_inv_1")
asyncio.run(core.paid(_m_inv_replay))
check("invoice to'lov: replay premium qo'shmaydi",
      st.prem_days(7902) == _days_inv_before, st.prem_days(7902))
check("invoice to'lov: replay xabari",
      any("allaqachon" in (a or "").lower() for a in _m_inv_replay.answers),
      _m_inv_replay.answers)

check("trial: bir marta beriladi", st.grant_trial(9201, 3) == 3)
check("trial: premium faol", st.is_prem(9201) and st.prem_days(9201) >= 2,
      st.prem_days(9201))
check("trial: qayta berilmaydi", st.grant_trial(9201, 3) == 0)
check("trial: noto'g'ri kunlar rad etiladi",
      st.grant_trial(9202, 0) == 0 and st.grant_trial(9203, 40) == 0)

_l_trial = st.add_letter(9301, "Yarashamizmi?", ["Kino"], "classic")
_m_yes = FakeMsg(9302, {"a": "yes", "l": _l_trial, "o": "Kino"})
asyncio.run(core.reply(_m_yes))
check("trial: yangi juftlikka ikkalasiga beriladi",
      st.is_prem(9301) and st.is_prem(9302),
      (st.prem_days(9301), st.prem_days(9302)))
check("trial: xabarda aytiladi",
      any("sinov" in (a or "") for a in _m_yes.answers), _m_yes.answers)

_promo = st.promo_new("sevgi2026", 7, 2)
check("promo: yaratiladi",
      bool(_promo) and _promo["code"] == "SEVGI2026" and _promo["days"] == 7
      and _promo["left"] == 2, _promo)
check("promo: takroriy kod yaratilmaydi",
      st.promo_new("SEVGI2026", 7, 5) is None)
check("promo: noto'g'ri kun/soni rad etiladi",
      st.promo_new("K1", 0, 5) is None and st.promo_new("K2", 7, 9999) is None)
check("promo: kod tozalanadi", st._promo_code(" sevgi 2026! ") == "SEVGI2026",
      st._promo_code(" sevgi 2026! "))
check("promo: faollashtiriladi", st.promo_use("sevgi2026", 9401) == (7, "ok"))
check("promo: premium beriladi", st.is_prem(9401))
check("promo: bir odam bir marta",
      st.promo_use("SEVGI2026", 9401) == (0, "used"))
check("promo: qoldiq kamayadi", st.promo_info("SEVGI2026")["left"] == 1)
check("promo: ikkinchi odam ishlatadi",
      st.promo_use("SEVGI2026", 9402) == (7, "ok"))
check("promo: limit tugaganda rad etiladi",
      st.promo_use("SEVGI2026", 9403) == (0, "empty"))
check("promo: yo'q kod", st.promo_use("YOQKOD", 9404) == (0, "none"))
check("promo: bo'sh kod", st.promo_use("", 9405) == (0, "bad"))
check("promo: ro'yxatda ko'rinadi",
      any(x["code"] == "SEVGI2026" for x in st.promo_list()), st.promo_list())

_saved_admin = core.ADMIN_ID
core.ADMIN_ID = "7009411199"
_m_new = FakeMsg(7009411199, text="/promo new 5 BAYRAM 2")
asyncio.run(core.promo_cmd(_m_new))
check("bot: admin promo yaratadi",
      any("BAYRAM" in (a or "") for a in _m_new.answers), _m_new.answers)
_m_use = FakeMsg(9501, text="/promo BAYRAM")
asyncio.run(core.promo_cmd(_m_use))
check("bot: promo faollashtiriladi",
      st.is_prem(9501)
      and any("faollashtirildi" in (a or "") for a in _m_use.answers),
      _m_use.answers)
_m_use2 = FakeMsg(9501, text="/promo BAYRAM")
asyncio.run(core.promo_cmd(_m_use2))
check("bot: promo ikkinchi marta ishlamaydi",
      any("allaqachon" in (a or "") for a in _m_use2.answers), _m_use2.answers)
_m_use3 = FakeMsg(9502, text="/promo BAYRAM")
asyncio.run(core.promo_cmd(_m_use3))
check("bot: oxirgi qoldiq ishlatiladi",
      st.promo_info("BAYRAM")["left"] == 0
      and any("faollashtirildi" in (a or "") for a in _m_use3.answers),
      (_m_use3.answers, st.promo_info("BAYRAM")))
_m_use4 = FakeMsg(9504, text="/promo BAYRAM")
asyncio.run(core.promo_cmd(_m_use4))
check("bot: qoldiq tugagach rad etiladi",
      any("limit" in (a or "").lower() for a in _m_use4.answers), _m_use4.answers)
_m_list = FakeMsg(7009411199, text="/promo list")
asyncio.run(core.promo_cmd(_m_list))
check("bot: promo ro'yxati",
      any("BAYRAM" in (a or "") for a in _m_list.answers), _m_list.answers)
_m_hack = FakeMsg(9503, text="/promo new 5 HACK 2")
asyncio.run(core.promo_cmd(_m_hack))
check("bot: oddiy user kod yarata olmaydi", st.promo_info("HACK") is None,
      st.promo_info("HACK"))

st.r.rpush("feedback", json.dumps({"u": 9601, "t": "Birinchi fikr",
                                   "ts": 1700000000}))
st.r.rpush("feedback", json.dumps({"u": 9602, "t": "<b>xavfli</b>",
                                   "ts": 1700000100}))
st.r.rpush("feedback", "buzuq-json")
_rows = st.recent_feedback(10)
check("feedback: yangi -> eski tartibda", [x["u"] for x in _rows] == [9602, 9601],
      _rows)
check("feedback: buzuq yozuv o'tkazib yuboriladi", len(_rows) == 2)
_m_fb = FakeMsg(7009411199)
asyncio.run(core.feedbacks_cmd(_m_fb))
check("bot: /feedbacks admin uchun (escape bilan)",
      bool(_m_fb.answers) and "xavfli" in _m_fb.answers[-1]
      and "&lt;b&gt;" in _m_fb.answers[-1], _m_fb.answers)
_m_fb2 = FakeMsg(9603)
asyncio.run(core.feedbacks_cmd(_m_fb2))
check("bot: /feedbacks begonaga jim", _m_fb2.answers == [], _m_fb2.answers)
core.ADMIN_ID = _saved_admin

_chk_src = open(os.path.join(ROOT, "api/check.py"), encoding="utf-8").read()
check("check: CHANNEL_ID ko'rsatiladi", '"CHANNEL_ID"' in _chk_src)
check("check: LINK_SECRET ko'rsatiladi", '"LINK_SECRET"' in _chk_src)
check("check: TRIAL_DAYS ko'rsatiladi", '"TRIAL_DAYS"' in _chk_src)
check("check: ADMIN_ID qiymati oshkor bo'lmaydi", '"ADMIN_ID": bool(' in _chk_src)
check("check: maxfiy maydonlar SETUP_KEY ortida", "_key_ok(self.path or \"\")" in _chk_src)
_readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README: CHANNEL_ID hujjatlashtirilgan", "CHANNEL_ID" in _readme)
check("README: /api/channel hujjatlashtirilgan", "/api/channel" in _readme)
check("README: promo hujjatlashtirilgan", "/promo" in _readme)
check("README: trial hujjatlashtirilgan", "TRIAL_DAYS" in _readme)
_setup_src = open(os.path.join(ROOT, "api/setup.py"), encoding="utf-8").read()
check("setup: /promo menyuda", 'command="promo"' in _setup_src)
check("bot: /feedbacks buyrug'i", 'Command("feedbacks"' in bot_src)

# ---------------- 38. ANIMATSION XAT SAHIFASI (letter.html) -------------
_letter = open(os.path.join(ROOT, "mini_app/letter.html"), encoding="utf-8").read()
check("letter.html: mavjud va nusxasi sinxron",
      _letter == open(os.path.join(ROOT, "public/mini_app/letter.html"),
                      encoding="utf-8").read())
check("letter: FOR YOU + Telegram SDK",
      "FOR YOU" in _letter and "telegram-web-app.js" in _letter
      and "Telegram.WebApp" in _letter)
check("letter: zarrachalar chegarasi 800",
      "MAX_PARTICLES: 800" in _letter and "Math.min(n, Config.MAX_PARTICLES)" in _letter)
check("letter: konvert → halqa → atirgul",
      "envelopeShape" in _letter and "ringShape" in _letter
      and "roseShape" in _letter)
check("letter: ism harf-harf + script shrift",
      "revealName" in _letter and "Caveat+Brush" in _letter)
check("letter: barmoq bilan aylantirish",
      "pointermove" in _letter and "touchmove" in _letter
      and "rotY +=" in _letter)
check("letter: xatni o'qish + qayta + ulashish",
      'id="readBtn"' in _letter and "function replay" in _letter
      and "shareMessage" in _letter)
check("letter: video havola + «Meni bos» tugmasi",
      'id="videoBtn"' in _letter and "UI.video" in _letter
      and "DIRECT_MEDIA" in _letter and "openLink" in _letter)
check("letter: musiqa tanlash butunlay olib tashlandi",
      "musicBtn" not in _letter and "MUSIC_LIST" not in _letter
      and "applyMusicLink" not in _letter and "musicSheet" not in _letter
      and "pickAudioFile" not in _letter and "params.music" not in _letter)
check("letter: 15 ta mavzu, har birida o'z foni va teksturasi",
      _letter.count("bg: [") >= 15 and "const THEMES" in _letter
      and "tex: 'marble'" in _letter and "tex: 'neon'" in _letter
      and "tex: 'fiber'" in _letter and "Theme.pick" in _letter,
      _letter.count("bg: ["))
check("letter: oq qog'oz varaq butunlay olib tashlangan",
      "Paper.sheet" not in _letter and "const Paper" not in _letter
      and "envelopeFront" not in _letter
      and "Director.phase === PHASE.BURST" in _letter)
check("letter: serverdagi mavzu ochilganda zudlik bilan qo'llanadi",
      "Theme.pick(params.theme)" in _letter
      and "params.theme = j.theme" in _letter)
check("letter: yengil mavzular uchun matn rangi", "this.light()" in _letter
      and "marmar" in _letter and "paper" in _letter)
check("mini_app: mavzu tanlash «✍️ Yozish» dagi «🎨 Dizayn» kartasida",
      "'🎨 Dizayn'" in js and "tgrid" in css and "S.theme" in js
      and 'id="fThemes"' not in _letter)
check("letter: taymer va shaxsiy forma",
      "startCountdown" in _letter and "showForm" in _letter)
check("letter: javob tugmalari (yes/later/stop/reply)",
      "function buildAnswers" in _letter and "'yes'" in _letter
      and "'later'" in _letter and "'stop'" in _letter and "'reply'" in _letter)
check("letter: skip (ikki marta bosish)",
      "function skipAnimation" in _letter and "dblclick" in _letter)
check("letter: holat xabari (yuborilmoqda)",
      "function showToast" in _letter and "Yuborilmoqda" in _letter)
check("letter: tayyor shablonlar", "REPLY_TEMPLATES" in _letter)
check("letter: xat vaqti (N kun oldin)",
      "function letterMetaText" in _letter and "yozilgan" in _letter)
check("letter: yuboruvchi video havolasini qo'yadi",
      "MediaSection" in _letter and "params.media" in _letter
      and "buildShareUrl" in _letter and "'v'" in _letter)
check("letter: reduced-motion hurmat qilinadi", "prefers-reduced-motion" in _letter)
check("letter: bot havolasi (?d=) qo'llab-quvvatlanadi",
      "decodeBotPayload" in _letter and "Q.get('d')" in _letter)
check("letter: faqat ?l= bo'lsa serverdan yuklaydi",
      "loadFromServer" in _letter and "action: 'letter'" in _letter)
check("letter: wow effektlar (yulduz, oltin ramka, chaqnash, ovoz)",
      "drawStars" in _letter and "drawGoldFrame" in _letter
      and "flashScreen" in _letter and "openChime" in _letter
      and "heartsTick" in _letter)
check("bot: xat havolasi letter.html ga ochiladi",
      "letter.html?d=" in bot_src)
_seen_letter_id = st.add_letter(9701, "Animatsion xat matni", ["Kino"], "love")
_letter_api = api_app._letter(9701, {"l": _seen_letter_id})
check("api: letter javobida fromName",
      "fromName" in _letter_api, list(_letter_api.keys()))
check("app: xotiradan animatsiya bilan ochish",
      "openLetterAnim" in js and "letter.html?" in js)
check("api: letter_seen action", "letter_seen" in api_app.ACTIONS)

# letter_seen: yuboruvchiga bir marta xabar
_l_seen = st.add_letter(9701, "Animatsion xat matni 2", ["Kino"], "love")
SENT.clear()
_r_seen = api_app.ACTIONS["letter_seen"](9702, {}, {"l": _l_seen})
check("letter_seen: ok + birinchi marta xabar",
      _r_seen.get("ok") and _r_seen.get("notified") is True, _r_seen)
SENT.clear()
_r_seen2 = api_app.ACTIONS["letter_seen"](9702, {}, {"l": _l_seen})
check("letter_seen: takroriy xabar yo'q",
      _r_seen2.get("notified") is False and SENT == [], (_r_seen2, SENT))
check("letter_seen: o'z xati jim",
      api_app.ACTIONS["letter_seen"](9701, {}, {"l": _l_seen}).get("mine") is True)
check("letter_seen: yo'q xat",
      api_app.ACTIONS["letter_seen"](9703, {}, {"l": 999999}).get("err") == "none")
check("letter_seen: buzuq id",
      api_app.ACTIONS["letter_seen"](9703, {}, {"l": "x"}).get("err") == "bad_id")

# ------------------- 39. COOLDOWN va JAVOBSIZ ESLATMA -------------------
st.r.delete("lts:9801", "seen_wait", "remind_seen:9801:9802")
check("cooldown: xat yozilmagan — ruxsat", st.cooldown_left(9801) == 0)
_l_cd = st.add_letter(9801, "Cooldown sinovi", ["Kino"], "classic")
check("cooldown: add_letter vaqtni yozadi", st.last_letter_ts(9801) > 0)
check("cooldown: darhol qayta yozib bo'lmaydi", st.cooldown_left(9801) > 0)
_new_cd = api_app._newletter(9801, {"text": "Yana xat", "offers": ["Kino"],
                                    "theme": "classic"})
check("cooldown: api newletter rad etadi",
      _new_cd.get("err") == "cooldown" and _new_cd.get("wait", 0) >= 1, _new_cd)
st.r.delete(f"lts:9801")
check("cooldown: vaqt o'tsa ruxsat", st.cooldown_left(9801) == 0)

st.r.delete("seen_wait")
_l_wait = st.add_letter(9901, "Javobsiz xat", ["Kino"], "love")
api_app.ACTIONS["letter_seen"](9902, {}, {"l": _l_wait})
_wait_rows = st.pending_unanswered(10)
check("eslatma: navbatga tushdi",
      any(int(x["l"]) == int(_l_wait) and int(x["u"]) == 9902 for x in _wait_rows),
      _wait_rows)
check("eslatma: bir marta (claim)", st.claim_reminded(_l_wait, 9902) is True
      and st.claim_reminded(_l_wait, 9902) is False)
st.drop_unanswered(_l_wait, 9902)
check("eslatma: navbatdan chiqdi",
      not any(int(x["l"]) == int(_l_wait) for x in st.pending_unanswered(10)))

# ------------------- 40. XAT HAVOLASI: HMAC IMZO ------------------------
_l_sig = st.add_letter(9951, "Imzo sinovi", ["Kino"], "classic")
_sig = st.link_sig(_l_sig)
check("imzo: 16 belgi", isinstance(_sig, str) and len(_sig) == 16, _sig)
check("imzo: to'g'ri imzo qabul", st.link_ok(_l_sig, _sig) is True)
check("imzo: buzilgan imzo rad", st.link_ok(_l_sig, _sig[:-1] + "0") is False)
check("imzo: bo'sh imzo rad", st.link_ok(_l_sig, "") is False)
check("imzo: buzuq id -> bo'sh", st.link_sig("abc") == "")
_l_link = st.letter_link(_l_sig, "testbot")
check("imzo: havola formati",
      _l_link.startswith(f"https://t.me/testbot?start=l_{_l_sig}_")
      and len(_l_link.split("_")[-1]) == 16, _l_link)
check("imzo: username yo'q -> bo'sh", st.letter_link(_l_sig, "") == "")

# bot: imzosiz/buzuq havola begona odamga ochilmaydi
_m_forge = FakeOut(9952)
asyncio.run(core.start(
    _m_forge,
    CommandObject(prefix="/", command="start", args=f"l_{_l_sig}_deadbeef"),
    FSMContext(storage=core.dp.storage,
               key=StorageKey(bot_id=123456, chat_id=9952, user_id=9952))))
check("bot: buzuq imzo rad etiladi",
      any("eskirgan" in (a or "") for a in _m_forge.answers), _m_forge.answers)

# to'g'ri imzo bilan ochiladi
_m_ok_link = FakeOut(9953)
asyncio.run(core.start(
    _m_ok_link,
    CommandObject(prefix="/", command="start",
                  args=f"l_{_l_sig}_{_sig}"),
    FSMContext(storage=core.dp.storage,
               key=StorageKey(bot_id=123456, chat_id=9953, user_id=9953))))
check("bot: imzolangan havola ishlaydi",
      any("xat" in (a or "").lower() for a in _m_ok_link.answers),
      _m_ok_link.answers)

# /link — yuboruvchiga yangi imzolangan havola
_m_link = FakeOut(9951)
asyncio.run(core.link_cmd(_m_link))
check("/link: imzolangan havola beradi",
      any(f"start=l_{_l_sig}_" in (a or "") for a in _m_link.answers),
      _m_link.answers)

# api newletter ham imzolangan havola qaytaradi
st.r.delete("lts:9961")
_new_link = api_app._newletter(9961, {"text": "API havola", "offers": ["Kino"],
                                      "theme": "classic"})
check("api: newletter imzolangan havola",
      "start=l_" in (_new_link.get("link") or "")
      and len((_new_link.get("link") or "").split("_")[-1]) == 16,
      _new_link)

# ------------------- 36. KANAL VIZUAL KONTENTI (rasm/GIF) ---------------
_assets = os.path.join(ROOT, "mini_app/assets")
_names = ("01_qanday_ishlaydi.png", "02_imkoniyatlar.png", "03_premium.png",
          "05_demo.mp4")
check("assets: barcha fayllar bor",
      all(os.path.exists(os.path.join(_assets, n)) for n in _names),
      [n for n in _names if not os.path.exists(os.path.join(_assets, n))])
check("assets: hajmlar oqilona (rasm < 600 KB, video < 4 MB)",
      all(os.path.getsize(os.path.join(_assets, n)) < (4_000_000 if n.endswith(
          ".mp4") else 600_000) for n in _names))
check("assets: public nusxasi sinxron",
      all(open(os.path.join(_assets, n), "rb").read()
          == open(os.path.join(ROOT, "public/mini_app/assets", n), "rb").read()
          for n in _names))
check("assets: generator mavjud", os.path.exists(
    os.path.join(ROOT, "content/gen_assets.py")))
check("bot: /start da demo video",
      "05_demo.mp4" in bot_src and "send_video" in bot_src)
check("assets: past sifatli GIF olib tashlangan",
      not os.path.exists(os.path.join(_assets, "04_xat_ochilishi.gif")))
check("assets: haqiqiy ekran yozuvi (05_demo.mp4)",
      1_000_000 < os.path.getsize(os.path.join(_assets, "05_demo.mp4")) < 4_500_000,
      os.path.getsize(os.path.join(_assets, "05_demo.mp4")))
check("assets: video public nusxasi sinxron",
      open(os.path.join(_assets, "05_demo.mp4"), "rb").read()
      == open(os.path.join(ROOT, "public/mini_app/assets/05_demo.mp4"), "rb").read())
check("UI: brand logotipi (emoji o'rniga rasm)",
      "brand-mark" in idx_html and ".brand-mark" in css and "logo.jpg" in idx_html)
check("kontent: video generatori mavjud",
      os.path.exists(os.path.join(ROOT, "content/make_video.py")))
check("kontent: letter.html Python tekshiruvchisi",
      os.path.exists(os.path.join(ROOT, "content/check_letter_page.py")))

# ------------------- 37. KANAL: DUBLIKAT HIMOYASI ----------------------
_ch_bt, _ch_ch = ch.BOT_TOKEN, ch.CHANNEL_ID
_orig_post, _orig_pick = ch._post, ch._pick
_sent = []
ch.BOT_TOKEN, ch.CHANNEL_ID = "1:x", "-100test"
ch._post = lambda item: (_sent.append(item),
                         {"ok": True, "result": {"message_id": 777}})[1]
_r1 = ch._run()
check("kanal: birinchi post yuboriladi", _r1["ok"] and _r1["message_id"] == 777, _r1)
_r2 = ch._run()
check("kanal: kunlik dublikat bloklanadi",
      bool(_r2.get("skipped")) and len(_sent) == 1, _r2)
_r3 = ch._run(force=True)
check("kanal: force ham bir xil matnni takrorlamaydi",
      bool(_r3.get("skipped")) and len(_sent) == 1, _r3)
ch._pick = lambda now=None: ({"type": "text", "text": "Sinov matni 2"},
                             "daily", 0, "2027-03-15")
ch._post = lambda item: {"ok": False, "description": "boom"}
_rf = ch._run()
check("kanal: xatoda kunlik qulf bo'shaydi",
      _rf["ok"] is False and st.r.get("ch:last:2027-03-15") is None,
      (_rf, st.r.get("ch:last:2027-03-15")))
ch._post = lambda item: {"ok": True, "result": {"message_id": 42}}
_rok = ch._run()
check("kanal: qayta urinishda yuboriladi", _rok["ok"] and _rok["message_id"] == 42, _rok)
_log = ch._log(5)
check("kanal: log yoziladi (yangi -> eski)",
      _log["ok"] and _log["posts"] and _log["posts"][0]["id"] == 42, _log)
ch._post, ch._pick = _orig_post, _orig_pick
ch.BOT_TOKEN, ch.CHANNEL_ID = _ch_bt, _ch_ch

# ------------- 40. MONITORING, ANALITIKA va DIZAYN (kengaytirilgan) --------
# monitoring: kritik xato haqida admin xabari (spam bo'lmasligi uchun throttled)
_old_admin = core.ADMIN_ID
core.ADMIN_ID = "999"
st.r.delete("ybot:alertlock")
_ok1 = asyncio.run(core.admin_alert("sinov xatosi"))
_ok2 = asyncio.run(core.admin_alert("sinov xatosi 2"))
check("monitoring: admin xabari yuboriladi", _ok1 is True)
check("monitoring: admin xabari throttled (spam yo'q)", _ok2 is False)
check("monitoring: admin xabari matni yuborilgan",
      any("sinov xatosi" in (t or "") for _, t in SENT), SENT[-2:])
core.ADMIN_ID = _old_admin
st.r.delete("ybot:alertlock")

# analitika: foydalanuvchi o'sishi statistikasi
_g = st.growth_stats(30)
check("analitika: o'sish statistikasi to'liq",
      isinstance(_g, dict)
      and {"users", "new7", "new30", "active7", "active30"} <= set(_g),
      sorted(_g.keys()) if isinstance(_g, dict) else _g)

# limit: kunlik xat limiti muhit orqali boshqariladi
_bot_src2 = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
_store_src2 = open(os.path.join(ROOT, "store.py"), encoding="utf-8").read()
check("limit: DAILY_LIMIT muhit o'zgaruvchisidan olinadi",
      "LETTER_DAILY_LIMIT" in _bot_src2 and "LETTER_COOLDOWN_H" in _store_src2)

# diagnostika: /api/check — env o'zgaruvchilari, webhook, o'sish, xato yoshi
_check_src = open(os.path.join(ROOT, "api/check.py"), encoding="utf-8").read()
check("diagnostika: env + o'sish + xato yoshi ko'rsatiladi",
      "WEBHOOK_SECRET" in _check_src and "growth_stats" in _check_src
      and "last_error_age_sec" in _check_src)

# monitoring: webhook va API xatolarida admin chaqiriladi
_wh_src = open(os.path.join(ROOT, "api/webhook.py"), encoding="utf-8").read()
_ap_src = open(os.path.join(ROOT, "api/app.py"), encoding="utf-8").read()
check("monitoring: webhook/API xatolarida admin xabari bor",
      "admin_alert" in _wh_src and "admin_alert" in _ap_src
      and "lasterror_at" in _wh_src and "lasterror_at" in _ap_src)
check("monitoring: ADMIN_ID siz ham xato sonini ko'ra olasiz",
      "errcount" in _wh_src and "errcount" in _ap_src
      and "err_count" in _check_src and "telegram_admin_alerts" in _check_src
      and '"monitoring"' in _check_src)

# dizayn: Telegram themeParams ishlatiladi (matn rangi buzilmaydi)
_app_js = open(os.path.join(ROOT, "mini_app/app.js"), encoding="utf-8").read()
check("dizayn: Telegram themeParams ishlatiladi",
      "themeParams" in _app_js and "applyThemeParams" in _app_js
      and "--tg-btn" in _app_js and "--tg-btn-text" in _app_js)

# dizayn: radius/padding --r-* o'zgaruvchilarida
_css = open(os.path.join(ROOT, "mini_app/style.css"), encoding="utf-8").read()
check("dizayn: radius --r-* o'zgaruvchilarida",
      "--r-sm" in _css and _css.count("var(--r-") >= 25, _css.count("var(--r-"))

# dizayn: letter.html umumiy tokenlarni ishlatadi
_letter_now = open(os.path.join(ROOT, "mini_app/letter.html"), encoding="utf-8").read()
check("dizayn: letter.html umumiy tokenlarni ishlatadi",
      "--r-sm" in _letter_now and "--r-md" in _letter_now and "--r-lg" in _letter_now
      and "var(--glass)" in _letter_now and "var(--line-2)" in _letter_now
      and "var(--purple)" in _letter_now)

# dizayn: yengil mavzuda toq shaffof qatlam (matn o'qilishi uchun)
check("dizayn: yengil mavzuda --glass teskari qilinadi",
      "rgba(255,255,255,.72)" in _letter_now
      and "s.setProperty('--glass'" in _letter_now)

# mini_app va public/mini_app nusxalari sinxron bo'lishi shart
check("mini_app: public nusxasi sinxron",
      open(os.path.join(ROOT, "mini_app/app.js"), encoding="utf-8").read()
      == open(os.path.join(ROOT, "public/mini_app/app.js"), encoding="utf-8").read()
      and open(os.path.join(ROOT, "mini_app/style.css"), encoding="utf-8").read()
      == open(os.path.join(ROOT, "public/mini_app/style.css"), encoding="utf-8").read())

# kunlik savol/missiya: 30 kun ichida takrorlanmasin
check("kunlik savol: 30 ta noyob savol",
      len(core.DAILY_Q) >= 30 and len(set(core.DAILY_Q)) == len(core.DAILY_Q),
      len(core.DAILY_Q))
check("kunlik missiya: 30 ta noyob topshiriq",
      len(core.MISSIONS) >= 30 and len(set(core.MISSIONS)) == len(core.MISSIONS),
      len(core.MISSIONS))
_qs = [core.DAILY_Q[i % len(core.DAILY_Q)] for i in range(30)]
_ms = [core.MISSIONS[i % len(core.MISSIONS)] for i in range(30)]
check("kunlik savol: 30 kun ichida birorta ham takrorlanmaydi",
      len(set(_qs)) == 30, len(set(_qs)))
check("kunlik missiya: 30 kun ichida birorta ham takrorlanmaydi",
      len(set(_ms)) == 30, len(set(_ms)))

# ------------- 41. YANGI O'YINLAR, PREMIUM XOTIRA LIMITI, 3D DIZAYN --------
check("yangi o'yin: hs (bepul) va pf (premium) qo'shildi",
      "hs" in st.GAMES and "pf" in st.GAMES
      and not st.GAMES["hs"].get("prem") and st.GAMES["pf"].get("prem"))
check("yangi o'yin: savol banklari 3 variantli",
      len(core.HS) >= 5 and len(core.PF) >= 6
      and all(len(r) == 4 for r in core.HS) and all(len(r) == 4 for r in core.PF),
      (len(core.HS), len(core.PF)))
_hsq, _hso = core.qtext("hs", 0)
_pfq, _pfo = core.qtext("pf", 0)
check("yangi o'yin: qtext 3 ta variant beradi",
      len(_hso) == 3 and len(_pfo) == 3 and str(_hsq) and str(_pfq))
check("yangi o'yin: QMAP da ro'yxatda (indeks to'g'ri)",
      core.QMAP.get("hs") is core.HS and core.QMAP.get("pf") is core.PF)
st.add_pair(9601, 9602)
_g9601 = {g["id"]: g for g in api_app._games(9601)["games"]}
check("ilova: yangi o'yin savollari keladi (3 variantli)",
      len(_g9601["hs"]["qs"]) == 5 and len(_g9601["pf"]["qs"]) == 6
      and len(_g9601["hs"]["qs"][0]) == 4, _g9601["hs"]["qs"][0])
check("premium pf: bepul o'ynay olmaydi",
      api_app._answer(9601, {"g": "pf", "data": [0] * 6})["err"] == "premium")
check("bepul hs: o'ynaydi",
      api_app._answer(9601, {"g": "hs", "data": [0] * 5})["ok"])

# premium limit: xotiralar arxivi
check("premium limit: bepul 10 ta xotira",
      st.library_limit(9601) == st.LIBRARY_FREE == 10, st.library_limit(9601))
check("premium limit: API limitni qaytaradi",
      api_app._library(9601).get("limit") == st.LIBRARY_FREE)
st.add_prem(9603, 30)
check("premium limit: premium cheksiz (100)",
      st.library_limit(9603) == st.LIBRARY_PREMIUM == 100, st.library_limit(9603))

# dizayn 3D
_css2 = open(os.path.join(ROOT, "mini_app/style.css"), encoding="utf-8").read()
check("dizayn 3D: perspektiva va 3D kaskad",
      "perspective:1400px" in _css2 and "rotateX(-10deg)" in _css2
      and "nth-child(n+9)" in _css2)
check("dizayn: tugmalar qaltiramaydi (jitter yo'q)",
      "rotateX(5deg)" not in _css2
      and "translateY(-3px) scale(1.04)" not in _css2
      and ".btn:active{transform:scale(.97)}" in _css2
      and "function tiltView()" in js
      and "v.style.removeProperty('--tiltx')" in js)

# build/render: import vaqtida REDIS_URL KeyError bermasligi kerak
# (aks holda Vercel butun build'ni to'xtaydi)
check("build: import vaqtida muhit o'zgaruvchisi xatosi yo'q",
      'os.environ["REDIS_URL"]' not in _store_src2
      and 'os.environ["REDIS_URL"]' not in _bot_src2
      and 'os.environ.get("REDIS_URL"' in _store_src2
      and 'os.environ.get("REDIS_URL"' in _bot_src2)

# --------- 43. PREMIUM: 🕶 YASHIRIN XAT, 🎬 VIDEO XAT, 📊 HISOBOT ----------
_an = st.add_letter(9911, "Yashirin xat", ["Kino"], "classic", True,
                    "https://t.me/x", "Ko'r")
check("premium: yashirin xat + video saqlanadi",
      st.letter(_an)["anon"] == 1
      and st.letter(_an)["media"] == "https://t.me/x"
      and st.letter(_an)["media_title"] == "Ko'r")
_lb = st.add_letter(9911, "Oddiy xat", ["Kino"], "classic")
check("oddiy xat: yashirin emas, videosiz",
      st.letter(_lb)["anon"] == 0 and st.letter(_lb)["media"] == "")

st.add_pair(9912, 9913)
st.add_prem(9912, 30)
_rn = api_app._newletter(9912, {"text": "yashirin", "offers": ["Kino"],
                                "theme": "classic", "anon": True})
check("premium: yashirin xat yaratiladi",
      _rn.get("ok") and st.letter(_rn["id"])["anon"] == 1, _rn)
_rn2 = api_app._newletter(9914, {"text": "oddiy", "offers": ["Kino"],
                                 "theme": "classic", "anon": True})
check("bepul: yashirin xat rad etiladi (oddiy bo'lib qoladi)",
      _rn2.get("ok") and st.letter(_rn2["id"])["anon"] == 0, _rn2)
st.add_prem(9915, 30)
_rn3 = api_app._newletter(9915, {"text": "video", "offers": ["Kino"],
                                 "theme": "classic",
                                 "media": "https://youtu.be/x",
                                 "mediaTitle": "Ko'r"})
check("premium: video xat saqlanadi",
      _rn3.get("ok") and st.letter(_rn3["id"])["media"] == "https://youtu.be/x"
      and st.letter(_rn3["id"])["media_title"] == "Ko'r", _rn3)
_rn4 = api_app._newletter(9916, {"text": "video", "offers": ["Kino"],
                                 "theme": "classic",
                                 "media": "https://youtu.be/x"})
check("bepul: video xat rad etiladi",
      _rn4.get("ok") and st.letter(_rn4["id"])["media"] == "", _rn4)

_ws = st.week_pair_stats(9912, 7)
check("premium: haftalik hisobot tuzilishi to'liq",
      isinstance(_ws, dict)
      and {"letters", "games", "gamesTotal", "pts", "streak"} <= set(_ws),
      sorted(_ws.keys()) if isinstance(_ws, dict) else _ws)
check("premium: juftlik yo'q bo'lsa hisobot None",
      st.week_pair_stats(9999, 7) is None)
check("premium: report endpoint premium gate",
      api_app._report(9916, {})["err"] == "premium")
check("premium: report endpoint juftliksiz",
      api_app._report(9915, {})["err"] == "no_pair")
check("premium: report endpoint ishlaydi",
      api_app._report(9912, {}).get("ok") is True)

check("premium: letter.html yashirin xatni ko'rsatadi",
      "params.anon" in _letter_now and "Yashirin xat" in _letter_now
      and "d.a" in _letter_now and "j.media" in _letter_now)
check("premium: ilovada yashirin xat + hisobot bo'limlari bor",
      "reportSection" in _app_js and "Yashirin xat" in _app_js
      and "btn-on" in _app_js)

# --------- 44. BOSQICH 1: TUGMALAR, FON, QALTIRASH ----------------------
_letter_now2 = open(os.path.join(ROOT, "mini_app/letter.html"), encoding="utf-8").read()
_app_js2 = open(os.path.join(ROOT, "mini_app/app.js"), encoding="utf-8").read()
check("tuzatish: ism tugmalar ustiga tushmaydi (.name.tools)",
      ".name.tools{bottom:calc(env(safe-area-inset-bottom) + 232px)}" in _letter_now2
      and "UI.name.classList.add('tools')" in _letter_now2
      and "UI.hint.classList.remove('on')" in _letter_now2)
check("tuzatish: har mavzu uchun o'qiladigan xat fon va matn rangi",
      "--sheet-bg" in _letter_now2 and "--sheet-ink" in _letter_now2
      and "--foryou-glow" in _letter_now2 and "s.setProperty('--sheet-ink', t.ink)" in _letter_now2)
check("tuzatish: fon tanlash jonli qo'llanadi (applyTheme)",
      "const applyTheme = (k, label)" in _app_js2
      and "previewPaper.className = 'pl-inner theme-' + k" in _app_js2
      and "c1.className = 'card theme-' + k" in _app_js2
      and "applyTheme(S.theme)" in _app_js2)
check("tuzatish: yengil mavzularda matn rangi moslashadi",
      "LIGHT_THEMES" in _app_js2 and "INK_FOR" in _app_js2
      and ".letter-preview" in _css2)

# --------- 45. «BIZNING XOTIRA» + «YURAK YO'LI» O'YINI -------------------
_photo_src = open(os.path.join(ROOT, "api/photo.py"), encoding="utf-8").read()
_game_html = open(os.path.join(ROOT, "mini_app/game.html"), encoding="utf-8").read()
_game_pub = os.path.join(ROOT, "public/mini_app/game.html")
check("xotira: foto API imzolangan havola (token chiqmaydi)",
      "def photo_url" in open(os.path.join(ROOT, "api/app.py"), encoding="utf-8").read()
      and "def sig_ok" in _photo_src
      and "BOT_TOKEN" not in _game_html)

_memlid = st.add_letter(9951, "Xotira xati", ["Kino"], "mint",
                        memory="Birinchi uchrashgan kunimiz 🌹",
                        photos=["AbCdEfGh1234567890", "ZyXwVuTsRqPoNmLkJi"])
_ML = st.letter(_memlid)
check("xotira: matn va rasmlar saqlanadi",
      _ML["memory"].startswith("Birinchi uchrashgan")
      and len(_ML["photos"]) == 2, _ML)
_oldlid = st.add_letter(9950, "Eski xat", ["Kino"], "classic")
_old = st.letter(_oldlid)
check("xotira: eski xatlar buzilmaydi",
      _old is not None and _old.get("memory", "") == "" and _old.get("photos") == [])

_mr = api_app._newletter(9952, {"text": "Xotira", "offers": ["Kino"],
                                "theme": "mint",
                                "memory": "Bizning birinchi sayrimiz",
                                "photos": ["GoodFileId_123456789", "bad!", "GoodFileId_123456789"]})
check("api: xotira yaratiladi va noto'g'ri file_id rad etiladi",
      _mr.get("ok") and len(st.letter(_mr["id"])["photos"]) == 1
      and st.letter(_mr["id"])["memory"] == "Bizning birinchi sayrimiz", _mr)
_ml = api_app._letter(9951, {"l": _memlid})
check("api: xat javobida xotira, rasmlar va imzolangan havolalar bor",
      _ml.get("ok") and _ml.get("hasMemory") is True
      and len(_ml.get("photoUrls", [])) == 2
      and all("?let=1&id=" in u and "&sig=" in u for u in _ml["photoUrls"]), _ml)
check("api: rasm havolasi tajovuzkor tomonidan yasalmaydi (faqat egasi)",
      api_app._letter(9953, {"l": _memlid})["err"] == "not_yours")

st.set_receiver(_memlid, 9952)
_ms = api_app._mem_letter(9952, {"l": _memlid})
check("api: memory_start faqat xat egasi/qabul qiluvchiga",
      _ms.get("ok") and _ms["memory"].startswith("Birinchi")
      and api_app._mem_letter(9954, {"l": _memlid})["err"] == "not_yours", _ms)

_d1 = api_app._mem_decision(9952, {"l": _memlid, "choice": "yes"})
_d2 = api_app._mem_decision(9952, {"l": _memlid, "choice": "no"})
check("api: kurash qarori bir marta yoziladi",
      _d1.get("ok") and _d1["first"] is True
      and _d2.get("ok") and _d2["first"] is False
      and st.memory_get_decision(_memlid, 9952) == "yes")
check("api: noto'g'ri tanlov va begona qaror rad etiladi",
      api_app._mem_decision(9952, {"l": _memlid, "choice": "hack"})["err"] == "bad_choice"
      and api_app._mem_decision(9951, {"l": _memlid, "choice": "no"})["err"] == "not_yours")

_gr = api_app._game_result(9951, {"l": _memlid, "moves": 18, "obstacles": 6,
                                  "secs": 74, "falls": 2, "won": True})
check("api: o'yin statistikasi saqlanadi (idempotent)",
      _gr.get("ok") and st.game_stats(_memlid, 9951)["moves"] == 18
      and st.game_stats(_memlid, 9951)["obstacles"] == 6
      and st.game_stats(_memlid, 9951)["secs"] == 74)
_ms2 = api_app._mem_letter(9952, {"l": _memlid})
check("api: qabul qiluvchi yuboruvchi statistikasini ko'radi",
      _ms2.get("ok") and _ms2["senderStats"]["moves"] == 18, _ms2)

_rc1 = api_app._reconcile(9952, {"l": _memlid})
_rc2 = api_app._reconcile(9952, {"l": _memlid})
check("api: «Yarashaman» bir marta xabar yuboradi",
      _rc1.get("ok") and _rc1["first"] is True
      and _rc2.get("ok") and _rc2["first"] is False
      and st.is_reconciled(_memlid))
check("api: «Yarashaman» faqat qabul qiluvchidan",
      api_app._reconcile(9951, {"l": _memlid})["err"] == "not_yours")

check("api/photo: imzolangan havola tekshiruvi (uid bilan)",
      api_app.photo_url(_memlid, 9952, 0, kind="let").startswith("/api/photo?let=1&id=" + str(_memlid))
      and "&u=9952&i=0&e=" in api_app.photo_url(_memlid, 9952, 0, kind="let")
      and "&sig=" in api_app.photo_url(_memlid, 9952, 0, kind="let")
      and "sig_ok" in _photo_src and "urllib.request.urlopen" in _photo_src)
check("letter.html: «Sevging uchun kurashishni istaysanmi?» va qaror ekrani",
      "Sevging uchun kurashishni istaysanmi?" in _letter_now2
      and "buildMemoryDecision" in _letter_now2
      and "Ha, tayyorman" in _letter_now2
      and "Menga bunday harakat kerak emas" in _letter_now2
      and "memory_decision" in _letter_now2)
check("app.js: xotira matni + rasm yuklash",
      "Bizning xotira" in _app_js2 and "compressImage" in _app_js2
      and "upload_photo" in _app_js2 and "photos: S.photos.map" in _app_js2)
check("game.html: Yurak yo'li, statistika, sandiq, yarashish",
      "Yurak yo'li" in _game_html and "Boshlash" in _game_html
      and "game_result" in _game_html and "Nihoyat yetib keldingiz" in _game_html
      and "Yarashaman" in _game_html and "reconcile" in _game_html
      and "Tushunmovchilik" in _game_html and "O'jarlik" in _game_html)
check("game.html: public nusxasi sinxron",
      os.path.isfile(_game_pub)
      and open(_game_pub, encoding="utf-8").read() == _game_html)
check("bot: keyinroq/to'xtatish xabarlarida motivatsiya bor",
      "faqat siz harakat qilsangiz" in open(os.path.join(ROOT, "bot.py"),
                                            encoding="utf-8").read())

# --------- 46. MUZEY (XOTIRA ARXIVI) -------------------------------
_museum_now = open(os.path.join(ROOT, "mini_app/museum.html"), encoding="utf-8").read()
_mus_pub = os.path.join(ROOT, "public/mini_app/museum.html")
_mus_uid = 9961
_mus1 = st.museum_add(_mus_uid, "Birinchi uchrashgan kun", "AgRtYvXz1234567890", "meet")
_mus2 = st.museum_add(_mus_uid, "Sevgi xat", "AbCdEfGh1234567890", "love")
_mus_list = st.museum_list(_mus_uid)
_mus_texts = [m["text"] for m in _mus_list]
check("muzey: xotiralar saqlanadi",
      len(_mus_list) == 2 and "Birinchi uchrashgan kun" in _mus_texts
      and "Sevgi xat" in _mus_texts, _mus_list)
_mus_one = st.museum_get(_mus_uid, _mus1["id"])
check("muzey: bitta xotirani olish (faqat egasi)",
      _mus_one is not None and _mus_one["room"] == "meet"
      and _mus_one["photo"].startswith("AgRtYvXz"), _mus_one)
check("muzey: boshqa foydalanuvchi ko'ra olmaydi",
      st.museum_get(9962, _mus1["id"]) is None)
_mus_rem = st.museum_remove(_mus_uid, _mus1["id"])
check("muzey: o'chirish",
      _mus_rem is True and st.museum_get(_mus_uid, _mus1["id"]) is None)

_mra = api_app._museum_add(_mus_uid, {"text": "Yangi xotira", "photo": "NewFileId_1234567", "room": "joy"})
_check_mra = api_app._museum_add(_mus_uid, {"text": "Noto'g'ri", "photo": "bad!", "room": "x"})
check("api: museum_add qo'shva va noto'g'ri rasmni rad etilishi",
      _mra.get("ok") and _mra["item"]["text"] == "Yangi xotira"
      and _check_mra.get("err") == "bad_photo", _mra)

_ml = api_app._museum_list(_mus_uid, {})
check("api: museum_list faqat foydalanuvchiga xos",
      _ml.get("ok") and len(_ml["items"]) >= 2
      and all("photoUrl" in it for it in _ml["items"])
      and all("/api/photo?mus=1&id=" in it["photoUrl"] for it in _ml["items"]), _ml)

_mp = api_app._museum_photo(_mus_uid, {"id": _mra["item"]["id"]})
check("api: museum_photo imzolangan havola",
      _mp.get("ok") and "/api/photo?mus=1&id=" in _mp["photoUrl"]
      and "&sig=" in _mp["photoUrl"])
check("api: museum_photo boshqa foydalanuvchiga yoq",
      api_app._museum_photo(9962, {"id": _mra["item"]["id"]})["err"] == "not_found")

_mr2 = api_app._museum_remove(_mus_uid, {"id": _mra["item"]["id"]})
check("api: museum_remove",
      _mr2.get("ok") and _mr2["removed"] is True
      and st.museum_get(_mus_uid, _mra["item"]["id"]) is None)

check("museum.html: muzey interfeysi",
      "Xotira muzeyi" in _museum_now
      and "🏛" in _museum_now
      and "Muzeykir" in _app_js2
      and "museum.html" in _app_js2)
check("museum.html: public nusxasi sinxron",
      os.path.isfile(_mus_pub)
      and open(_mus_pub, encoding="utf-8").read() == _museum_now)

# --------- 47. KANAL / MAJBURIY OBUNA -----------------------------
_bot_src_full = open(os.path.join(ROOT, "bot.py"), encoding="utf-8").read()
_check_src_full = open(os.path.join(ROOT, "api/check.py"), encoding="utf-8").read()
check("kanal: CHANNEL_ID konstanti bor", "CHANNEL_ID = os.environ.get" in _bot_src_full)
check("kanal: check_subscribed funksiya bor", "async def check_subscribed" in _bot_src_full)
check("kanal: check_sub callback bor", 'F.data == "check_sub"' in _bot_src_full)
check("kanal: send_channel funksiya bor", "async def send_channel" in _bot_src_full)
check("check.py: send_channel_telegram bor", "def send_channel_telegram" in _check_src_full)
check("check.py: CHANNEL_ID diagnosticida", '"CHANNEL_ID"' in _check_src_full)
check("kanal: CHANNEL_POSTS ro'yxati bor", "CHANNEL_POSTS" in _bot_src_full)
check("kanal: post_scheduled_channel_message funksiya bor", "async def post_scheduled_channel_message" in _bot_src_full)
check("kanal: should_post_today funksiya bor", "async def should_post_today" in _bot_src_full)
check("kanal: /post_kanal buyrug'i bor", '@dp.message(Command("post_kanal"))' in _bot_src_full)
check("kanal: post_kanal_cmd admin tekshiruvi", "admin_here" in _bot_src_full)

print()
if FAILS:
    print(f"❌ {len(FAILS)} ta tekshiruv yiqildi: {FAILS}")
    sys.exit(1)
print("✅ Barcha tekshiruvlar o'tdi")