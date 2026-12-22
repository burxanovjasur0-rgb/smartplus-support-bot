"""
Smart+ — Taklif va shikoyatlar boti.

Ishga tushirish:
    pip install aiogram
    python bot.py

Guruhdagi buyruqlar:
    /hisobot          — oxirgi 7 kun
    /hisobot bugun    — bugungi
    /hisobot oy       — shu oy boshidan
    /ochiq            — hal qilinmagan murojaatlar ro'yxati

Mijozga javob: guruhdagi murojaat xabariga (yoki uning rasmiga) reply qiling.
"""
import asyncio
import html
import logging
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
    ReplyParameters,
)

# ==================== SOZLAMALAR ====================
# Serverda (Railway) bu qiymatlar "Variables" bo'limidan olinadi.
# Kompyuterda ishlatsangiz, qo'shtirnoq ichidagini o'zgartirishingiz mumkin.
TOKEN = os.getenv("BOT_TOKEN", "BU_YERGA_TOKENNI_QOYING")
GROUP_ID = int(os.getenv("GROUP_ID", "-1000000000000"))   # guruh ID'si (minus bilan)
DB_PATH = os.getenv("DB_PATH", "murojaatlar.db")          # ma'lumotlar shu faylga saqlanadi
REPORT_HOUR = 9                # avtomatik hisobot soati (Toshkent vaqti)
# ====================================================

# Filiallar: chapdagi kod QR ichiga yoziladi (faqat lotin harf, raqam, _ ).
# O'ngdagisi guruhda ko'rinadigan nom. Kerak bo'lsa qo'shing yoki o'chiring.
BRANCHES = {
    "aks_dagbitskiy": "Aksessuar — Dagbitskiy",
    "aks_pavarot": "Aksessuar — Pavarot",
    "aks_sum": "Aksessuar — SUM",
    "aks_qarshi": "Aksessuar — Qarshi",
    "aks_orikzor": "Aksessuar — O'rikzor",
    "zap_nariman": "Zapchast — SMART+ Nariman",
    "zap_chelak": "Zapchast — SMART+ Chelak",
    "zap_pavarot": "Zapchast — Pavarot",
    "zap_dagbitskiy": "Zapchast — Dagbitskiy",
    "tel_dagbitskiy": "Telefon — Dagbitskiy",
    "tel_pavarot": "Telefon — Pavarot",
    "tel_qarshi": "Telefon — Qarshi",
    "tel_sum": "Telefon — SUM",
    "tel_mobilehouse": "Telefon — Mobile house",
}

# Shikoyat mavzulari
CATEGORIES = {
    "xodim":   {"uz": "👤 Sotuvchi / xodim",      "ru": "👤 Продавец / сотрудник"},
    "narx":    {"uz": "💰 Narx",                   "ru": "💰 Цена"},
    "sifat":   {"uz": "📦 Tovar sifati",           "ru": "📦 Качество товара"},
    "kafolat": {"uz": "🔄 Kafolat / almashtirish", "ru": "🔄 Гарантия / обмен"},
    "dokon":   {"uz": "🏬 Do'kon tartibi",         "ru": "🏬 Порядок в магазине"},
    "boshqa":  {"uz": "❓ Boshqa",                 "ru": "❓ Другое"},
}

T = {
    "uz": {
        "welcome": "Assalomu alaykum! Siz <b>{branch}</b> filialidasiz.\n\n"
                   "Fikringiz biz uchun muhim. Xohlasangiz, anonim yozishingiz mumkin.\n"
                   "Nima qoldirmoqchisiz?",
        "choose_branch": "Qaysi filial haqida yozmoqchisiz?",
        "btn_taklif": "💡 Taklif",
        "btn_shikoyat": "⚠️ Shikoyat",
        "choose_cat": "Shikoyat nima haqida?",
        "ask_text_taklif": "Marhamat, taklifingizni yozing:",
        "ask_text_shikoyat": "Marhamat, shikoyatingizni yozing.\nRasm ham yuborishingiz mumkin.",
        "photo_need_text": "Rasm qabul qilindi. Endi qisqacha yozib bering:",
        "text_only": "Iltimos, matn yozing yoki rasm yuboring.",
        "ask_photo": "Rasm qo'shmoqchimisiz? (masalan, tovar yoki chek rasmi)\n"
                     "Rasm yuboring yoki «O'tkazib yuborish»ni bosing.",
        "photo_more": "Rasm qabul qilindi. Yana yuborishingiz yoki «Tayyor»ni bosishingiz mumkin.",
        "btn_done": "✅ Tayyor",
        "btn_skip": "⏭ O'tkazib yuborish",
        "ask_rating": "Filial xizmatini baholang:",
        "your_rating": "Bahoingiz: {stars}",
        "no_rating": "Baho qo'yilmadi.",
        "ask_identity": "Murojaatingiz ismingiz bilan yuborilsinmi yoki anonim?",
        "btn_named": "👤 Ismim bilan yuborish",
        "btn_anon": "🙈 Anonim qolish",
        "chose_named": "Ismingiz bilan yuboriladi.",
        "chose_anon": "Anonim yuboriladi. Ismingiz ko'rsatilmaydi.",
        "thanks": "Rahmat! Murojaatingiz №{id} qabul qilindi va rahbariyatga yetkazildi. 🙏\n"
                  "Javob bo'lsa, shu yerga yuboramiz.\n\nYana yozish uchun /start bosing.",
        "admin_reply": "📩 Rahbariyat javobi (murojaat №{id}):",
        "resolved": "✅ Murojaatingiz №{id} hal qilindi. Fikringiz uchun rahmat!",
        "press_button": "Iltimos, tugmalardan birini bosing.",
        "press_start": "Boshlash uchun /start bosing.",
    },
    "ru": {
        "welcome": "Здравствуйте! Вы в филиале <b>{branch}</b>.\n\n"
                   "Ваше мнение важно для нас. При желании можно написать анонимно.\n"
                   "Что вы хотите оставить?",
        "choose_branch": "О каком филиале вы хотите написать?",
        "btn_taklif": "💡 Предложение",
        "btn_shikoyat": "⚠️ Жалоба",
        "choose_cat": "О чём жалоба?",
        "ask_text_taklif": "Пожалуйста, напишите ваше предложение:",
        "ask_text_shikoyat": "Пожалуйста, напишите вашу жалобу.\nМожно также отправить фото.",
        "photo_need_text": "Фото получено. Теперь кратко опишите ситуацию:",
        "text_only": "Пожалуйста, напишите текст или отправьте фото.",
        "ask_photo": "Хотите добавить фото? (например, товара или чека)\n"
                     "Отправьте фото или нажмите «Пропустить».",
        "photo_more": "Фото получено. Можете отправить ещё или нажать «Готово».",
        "btn_done": "✅ Готово",
        "btn_skip": "⏭ Пропустить",
        "ask_rating": "Оцените обслуживание в филиале:",
        "your_rating": "Ваша оценка: {stars}",
        "no_rating": "Без оценки.",
        "ask_identity": "Отправить обращение с вашим именем или анонимно?",
        "btn_named": "👤 С моим именем",
        "btn_anon": "🙈 Анонимно",
        "chose_named": "Будет отправлено с вашим именем.",
        "chose_anon": "Будет отправлено анонимно. Ваше имя не покажется.",
        "thanks": "Спасибо! Ваше обращение №{id} принято и передано руководству. 🙏\n"
                  "Если будет ответ, мы пришлём его сюда.\n\nЧтобы написать снова, нажмите /start.",
        "admin_reply": "📩 Ответ руководства (обращение №{id}):",
        "resolved": "✅ Ваше обращение №{id} решено. Спасибо за ваше мнение!",
        "press_button": "Пожалуйста, нажмите одну из кнопок.",
        "press_start": "Чтобы начать, нажмите /start.",
    },
}

STATUS = {"new": "🆕 Yangi", "seen": "👀 Ko'rib chiqilmoqda", "done": "✅ Hal qilindi"}
MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
          "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
TZ = timezone(timedelta(hours=5))  # Toshkent
MAX_PHOTOS = 10

# ==================== MA'LUMOTLAR BAZASI ====================
db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT,
    branch TEXT,
    kind TEXT,
    category TEXT,
    text TEXT,
    photos INTEGER DEFAULT 0,
    rating INTEGER,
    phone TEXT,
    lang TEXT,
    user_chat_id INTEGER,
    status TEXT DEFAULT 'new',
    status_by TEXT,
    card_msg_id INTEGER
);
CREATE TABLE IF NOT EXISTS msg_map (
    group_msg_id INTEGER PRIMARY KEY,
    ticket_id INTEGER
);
""")
for col in ("wants_reply INTEGER", "user_name TEXT", "user_username TEXT"):
    try:
        db.execute(f"ALTER TABLE tickets ADD COLUMN {col}")  # eski bazaga yangi ustunlar
    except sqlite3.OperationalError:
        pass  # ustun allaqachon bor
db.commit()


def now_str() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def get_ticket(tid: int):
    return db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()


def map_msg(group_msg_id: int, tid: int):
    db.execute("INSERT OR REPLACE INTO msg_map VALUES (?, ?)", (group_msg_id, tid))
    db.commit()


def stars(n) -> str:
    return f"{'⭐' * n} ({n}/5)" if n else "—"


# ==================== GURUHDAGI KARTOCHKA ====================
def card(t) -> str:
    head = "⚠️ <b>SHIKOYAT</b>" if t["kind"] == "shikoyat" else "💡 <b>TAKLIF</b>"
    created = datetime.strptime(t["created_at"], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
    text = t["text"] or "(faqat rasm)"
    if len(text) > 3000:
        text = text[:3000] + "…"
    lines = [f"{head}  №{t['id']}", "",
             f"🏬 Filial: {BRANCHES.get(t['branch'], t['branch'])}"]
    if t["category"]:
        lines.append(f"📂 Mavzu: {CATEGORIES[t['category']]['uz']}")
    lines += [
        f"⭐ Baho: {stars(t['rating'])}",
        f"🕒 Vaqt: {created}",
    ]
    if t["user_name"]:
        who = f'<a href="tg://user?id={t["user_chat_id"]}">{html.escape(t["user_name"])}</a>'
        if t["user_username"]:
            who += f" (@{html.escape(t['user_username'])})"
        lines.append(f"👤 Mijoz: {who}")
    else:
        lines.append("👤 Mijoz: 🙈 Anonim")
    if t["phone"]:  # eski murojaatlar uchun
        lines.append(f"📞 Aloqa: {html.escape(t['phone'])}")
    if t["lang"] == "ru":
        lines.append("🌐 Mijoz rus tilida yozgan")
    if t["photos"]:
        lines.append(f"📷 Rasm: {t['photos']} ta (pastda)")
    status = STATUS[t["status"]]
    if t["status_by"] and t["status"] != "new":
        status += f" — {html.escape(t['status_by'])}"
    lines += ["", f"📝 {html.escape(text)}", "", f"📌 Holat: {status}"]
    if t["status"] != "done":
        lines.append("<i>Mijozga javob yozish uchun shu xabarga reply qiling.</i>")
    return "\n".join(lines)


def status_kb(t) -> InlineKeyboardMarkup:
    tid = t["id"]
    if t["status"] == "new":
        row = [InlineKeyboardButton(text="👀 Ko'rib chiqilmoqda", callback_data=f"st:{tid}:seen"),
               InlineKeyboardButton(text="✅ Hal qilindi", callback_data=f"st:{tid}:done")]
    elif t["status"] == "seen":
        row = [InlineKeyboardButton(text="✅ Hal qilindi", callback_data=f"st:{tid}:done")]
    else:
        row = [InlineKeyboardButton(text="↩️ Qayta ochish", callback_data=f"st:{tid}:new")]
    return InlineKeyboardMarkup(inline_keyboard=[row])


async def refresh_card(bot: Bot, tid: int):
    t = get_ticket(tid)
    try:
        await bot.edit_message_text(card(t), chat_id=GROUP_ID, message_id=t["card_msg_id"],
                                    reply_markup=status_kb(t))
    except TelegramBadRequest:
        pass  # xabar o'zgarmagan bo'lsa


# ==================== HISOBOT ====================
def build_report(start: datetime, end: datetime, title: str) -> str:
    s, e = start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S")
    rows = db.execute("SELECT * FROM tickets WHERE created_at >= ? AND created_at < ?",
                      (s, e)).fetchall()
    open_all = db.execute("SELECT COUNT(*) FROM tickets WHERE status != 'done'").fetchone()[0]
    header = f"📊 <b>{title}</b>\n{start:%d.%m.%Y} — {(end - timedelta(seconds=1)):%d.%m.%Y}\n"
    if not rows:
        return header + f"\nBu davrda murojaat bo'lmadi.\n\n⏳ Hal qilinmagan (jami): {open_all}"

    takliflar = sum(1 for r in rows if r["kind"] == "taklif")
    shikoyatlar = len(rows) - takliflar
    ratings = [r["rating"] for r in rows if r["rating"]]
    avg = f"{sum(ratings) / len(ratings):.1f}" if ratings else "—"
    done = sum(1 for r in rows if r["status"] == "done")

    per_branch = defaultdict(lambda: {"t": 0, "s": 0, "r": []})
    for r in rows:
        b = per_branch[r["branch"]]
        b["t" if r["kind"] == "taklif" else "s"] += 1
        if r["rating"]:
            b["r"].append(r["rating"])
    cats = Counter(r["category"] for r in rows if r["kind"] == "shikoyat" and r["category"])

    out = [header,
           f"Jami murojaat: <b>{len(rows)}</b>  (💡 {takliflar} | ⚠️ {shikoyatlar})",
           f"O'rtacha baho: ⭐ {avg}",
           f"Hal qilingan: {done} / {len(rows)}",
           f"⏳ Hal qilinmagan (jami): {open_all}",
           "", "<b>Filiallar bo'yicha:</b>"]
    for code, b in sorted(per_branch.items(), key=lambda x: (-x[1]["s"], -x[1]["t"])):
        r_avg = f"⭐{sum(b['r']) / len(b['r']):.1f}" if b["r"] else "⭐—"
        out.append(f"• {BRANCHES.get(code, code)}: 💡{b['t']} ⚠️{b['s']} {r_avg}")
    if cats:
        out += ["", "<b>Shikoyat mavzulari:</b>"]
        for c, n in cats.most_common():
            out.append(f"• {CATEGORIES[c]['uz']}: {n}")
    return "\n".join(out)


def week_report() -> str:
    end = datetime.now(TZ) + timedelta(seconds=1)
    return build_report(end - timedelta(days=7), end, "Haftalik hisobot")


def month_report(prev: bool) -> str:
    now = datetime.now(TZ)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if prev:
        end = month_start
        start = (end - timedelta(days=1)).replace(day=1)
    else:
        start, end = month_start, now + timedelta(seconds=1)
    return build_report(start, end, f"{MONTHS[start.month - 1]} oyi hisoboti")


def today_report() -> str:
    now = datetime.now(TZ)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return build_report(start, now + timedelta(seconds=1), "Bugungi hisobot")


async def scheduler(bot: Bot):
    """Har dushanba haftalik, har oyning 1-sanasida oylik hisobot yuboradi."""
    while True:
        now = datetime.now(TZ)
        nxt = now.replace(hour=REPORT_HOUR, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        await asyncio.sleep((nxt - now).total_seconds())
        today = datetime.now(TZ)
        try:
            if today.weekday() == 0:
                await bot.send_message(GROUP_ID, week_report())
            if today.day == 1:
                await bot.send_message(GROUP_ID, month_report(prev=True))
        except Exception:
            logging.exception("Hisobot yuborilmadi")


# ==================== MIJOZ TOMONI (shaxsiy chat) ====================
private = Router()
private.message.filter(F.chat.type == "private")
private.callback_query.filter(F.message.chat.type == "private")


class Form(StatesGroup):
    lang = State()
    branch = State()
    kind = State()
    category = State()
    text = State()
    photo = State()
    rating = State()
    identity = State()


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


async def lang_of(state: FSMContext) -> str:
    return (await state.get_data()).get("lang", "uz")


@private.message(CommandStart())
async def start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    code = (command.args or "").strip()
    await state.update_data(branch=code if code in BRANCHES else None, photos=[])
    await state.set_state(Form.lang)
    await message.answer("Tilni tanlang / Выберите язык:",
                         reply_markup=kb([[("🇺🇿 O'zbekcha", "l:uz"), ("🇷🇺 Русский", "l:ru")]]))


async def show_kind(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    L = T[data["lang"]]
    await state.set_state(Form.kind)
    await call.message.edit_text(
        L["welcome"].format(branch=BRANCHES[data["branch"]]),
        reply_markup=kb([[(L["btn_taklif"], "k:taklif"), (L["btn_shikoyat"], "k:shikoyat")]]))


@private.callback_query(Form.lang, F.data.startswith("l:"))
async def pick_lang(call: CallbackQuery, state: FSMContext):
    lang = call.data[2:]
    await state.update_data(lang=lang)
    if (await state.get_data())["branch"]:
        await show_kind(call, state)
    else:
        await state.set_state(Form.branch)
        await call.message.edit_text(
            T[lang]["choose_branch"],
            reply_markup=kb([[(name, f"b:{code}")] for code, name in BRANCHES.items()]))
    await call.answer()


@private.callback_query(Form.branch, F.data.startswith("b:"))
async def pick_branch(call: CallbackQuery, state: FSMContext):
    code = call.data[2:]
    if code in BRANCHES:
        await state.update_data(branch=code)
        await show_kind(call, state)
    await call.answer()


@private.callback_query(Form.kind, F.data.startswith("k:"))
async def pick_kind(call: CallbackQuery, state: FSMContext):
    kind = call.data[2:]
    lang = await lang_of(state)
    await state.update_data(kind=kind, category=None)
    if kind == "shikoyat":
        await state.set_state(Form.category)
        items = list(CATEGORIES.items())
        rows = [[(v[lang], f"c:{k}") for k, v in items[i:i + 2]] for i in range(0, len(items), 2)]
        await call.message.edit_text(T[lang]["choose_cat"], reply_markup=kb(rows))
    else:
        await state.set_state(Form.text)
        await call.message.edit_text(T[lang]["ask_text_taklif"])
    await call.answer()


@private.callback_query(Form.category, F.data.startswith("c:"))
async def pick_category(call: CallbackQuery, state: FSMContext):
    cat = call.data[2:]
    lang = await lang_of(state)
    await state.update_data(category=cat)
    await state.set_state(Form.text)
    await call.message.edit_text(f"{CATEGORIES[cat][lang]}\n\n{T[lang]['ask_text_shikoyat']}")
    await call.answer()


def photo_kb(lang):
    L = T[lang]
    return kb([[(L["btn_done"], "p:done"), (L["btn_skip"], "p:skip")]])


@private.message(Form.text, F.text)
async def get_text(message: Message, state: FSMContext):
    lang = await lang_of(state)
    await state.update_data(text=message.text)
    if (await state.get_data())["photos"]:
        await ask_rating(message, state)
    else:
        await state.set_state(Form.photo)
        await message.answer(T[lang]["ask_photo"], reply_markup=photo_kb(lang))


@private.message(Form.text, F.photo)
async def text_step_photo(message: Message, state: FSMContext):
    lang = await lang_of(state)
    data = await state.get_data()
    data["photos"].append(message.photo[-1].file_id)
    await state.update_data(photos=data["photos"])
    if message.caption:
        await state.update_data(text=message.caption)
        await state.set_state(Form.photo)
        await message.answer(T[lang]["photo_more"], reply_markup=photo_kb(lang))
    elif not message.media_group_id or message.media_group_id != data.get("mgid"):
        await state.update_data(mgid=message.media_group_id)
        await message.answer(T[lang]["photo_need_text"])


@private.message(Form.text)
async def text_wrong(message: Message, state: FSMContext):
    await message.answer(T[await lang_of(state)]["text_only"])


@private.message(Form.photo, F.photo)
async def get_photo(message: Message, state: FSMContext):
    lang = await lang_of(state)
    data = await state.get_data()
    if len(data["photos"]) < MAX_PHOTOS:
        data["photos"].append(message.photo[-1].file_id)
        await state.update_data(photos=data["photos"])
    # albom bo'lsa, faqat bir marta javob beramiz
    if not message.media_group_id or message.media_group_id != data.get("mgid"):
        await state.update_data(mgid=message.media_group_id)
        await message.answer(T[lang]["photo_more"], reply_markup=photo_kb(lang))


@private.callback_query(Form.photo, F.data.startswith("p:"))
async def photo_done(call: CallbackQuery, state: FSMContext):
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer()
    await ask_rating(call.message, state)


async def ask_rating(message: Message, state: FSMContext):
    lang = await lang_of(state)
    await state.set_state(Form.rating)
    rows = [[(str(i) + "⭐", f"r:{i}") for i in range(1, 6)], [(T[lang]["btn_skip"], "r:0")]]
    await message.answer(T[lang]["ask_rating"], reply_markup=kb(rows))


@private.callback_query(Form.rating, F.data.startswith("r:"))
async def get_rating(call: CallbackQuery, state: FSMContext):
    n = int(call.data[2:])
    L = T[await lang_of(state)]
    await state.update_data(rating=n or None)
    await call.message.edit_text(L["your_rating"].format(stars="⭐" * n) if n else L["no_rating"])
    await call.answer()
    await state.set_state(Form.identity)
    await call.message.answer(L["ask_identity"], reply_markup=kb([[(L["btn_named"], "i:1")],
                                                                    [(L["btn_anon"], "i:0")]]))


@private.callback_query(Form.identity, F.data.startswith("i:"))
async def get_identity(call: CallbackQuery, state: FSMContext, bot: Bot):
    named = call.data == "i:1"
    L = T[await lang_of(state)]
    await call.message.edit_text(L["chose_named"] if named else L["chose_anon"])
    await call.answer()
    # Ism faqat mijoz o'zi rozi bo'lsa saqlanadi
    user = call.from_user if named else None
    await finish(call.message, state, bot, user)


async def finish(message: Message, state: FSMContext, bot: Bot, user):
    data = await state.get_data()
    await state.clear()
    photos = data.get("photos", [])
    cur = db.execute(
        "INSERT INTO tickets (created_at, branch, kind, category, text, photos, rating, "
        "user_name, user_username, lang, user_chat_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (now_str(), data["branch"], data["kind"], data.get("category"), data.get("text"),
         len(photos), data.get("rating"), user.full_name if user else None,
         user.username if user else None, data["lang"], message.chat.id))
    db.commit()
    tid = cur.lastrowid
    t = get_ticket(tid)

    # Ism faqat mijoz "Ismim bilan" ni tanlasa ko'rsatiladi
    msg = await bot.send_message(GROUP_ID, card(t), reply_markup=status_kb(t))
    db.execute("UPDATE tickets SET card_msg_id=? WHERE id=?", (msg.message_id, tid))
    map_msg(msg.message_id, tid)

    reply = ReplyParameters(message_id=msg.message_id)
    if len(photos) == 1:
        p = await bot.send_photo(GROUP_ID, photos[0], caption=f"№{tid} rasmi",
                                 reply_parameters=reply)
        map_msg(p.message_id, tid)
    elif len(photos) > 1:
        sent = await bot.send_media_group(GROUP_ID, [InputMediaPhoto(media=p) for p in photos],
                                          reply_parameters=reply)
        for p in sent:
            map_msg(p.message_id, tid)

    await message.answer(T[data["lang"]]["thanks"].format(id=tid))


@private.message()
async def private_fallback(message: Message, state: FSMContext):
    if await state.get_state():
        await message.answer(T[await lang_of(state)]["press_button"])
    else:
        await message.answer(T["uz"]["press_start"] + "\n" + T["ru"]["press_start"])


# ==================== RAHBARIYAT TOMONI (guruh) ====================
group = Router()
group.message.filter(F.chat.id == GROUP_ID)
group.callback_query.filter(F.message.chat.id == GROUP_ID)


@group.message(Command("hisobot"))
async def cmd_report(message: Message, command: CommandObject):
    arg = (command.args or "").strip().lower()
    if arg == "oy":
        text = month_report(prev=False)
    elif arg == "bugun":
        text = today_report()
    else:
        text = week_report()
    await message.answer(text)


@group.message(Command("ochiq"))
async def cmd_open(message: Message):
    rows = db.execute("SELECT * FROM tickets WHERE status != 'done' ORDER BY id").fetchall()
    if not rows:
        await message.answer("🎉 Hal qilinmagan murojaat yo'q.")
        return
    today = datetime.now(TZ).date()
    out = [f"⏳ <b>Hal qilinmagan murojaatlar: {len(rows)}</b>", ""]
    for r in rows[:40]:
        days = (today - datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S").date()).days
        icon = "⚠️" if r["kind"] == "shikoyat" else "💡"
        when = "bugun" if days == 0 else f"{days} kun oldin"
        out.append(f"{icon} №{r['id']} — {BRANCHES.get(r['branch'], r['branch'])} — "
                   f"{when} — {STATUS[r['status']]}")
    if len(rows) > 40:
        out.append(f"... va yana {len(rows) - 40} ta")
    await message.answer("\n".join(out))


@group.callback_query(F.data.startswith("st:"))
async def set_status(call: CallbackQuery, bot: Bot):
    _, tid, st = call.data.split(":")
    tid = int(tid)
    t = get_ticket(tid)
    if not t or st not in STATUS:
        await call.answer()
        return
    db.execute("UPDATE tickets SET status=?, status_by=? WHERE id=?",
               (st, call.from_user.first_name, tid))
    db.commit()
    await refresh_card(bot, tid)
    if st == "done" and t["status"] != "done":
        try:
            await bot.send_message(t["user_chat_id"], T[t["lang"]]["resolved"].format(id=tid))
        except Exception:
            pass  # mijoz botni bloklagan bo'lishi mumkin
    await call.answer("Holat yangilandi")


@group.message(F.reply_to_message)
async def admin_reply(message: Message, bot: Bot):
    row = db.execute("SELECT ticket_id FROM msg_map WHERE group_msg_id=?",
                     (message.reply_to_message.message_id,)).fetchone()
    if not row:
        return
    t = get_ticket(row["ticket_id"])
    try:
        await bot.send_message(t["user_chat_id"], T[t["lang"]]["admin_reply"].format(id=t["id"]))
        await bot.copy_message(t["user_chat_id"], GROUP_ID, message.message_id)
    except TelegramForbiddenError:
        await message.reply("❌ Mijoz botni bloklagan, javob yetib bormadi.")
        return
    except TelegramBadRequest as e:
        await message.reply(f"❌ Javob yuborilmadi: {html.escape(str(e))}")
        return
    if t["status"] == "new":
        db.execute("UPDATE tickets SET status='seen', status_by=? WHERE id=?",
                   (message.from_user.first_name, t["id"]))
        db.commit()
        await refresh_card(bot, t["id"])
    await message.reply("✅ Javob mijozga yuborildi.")


# ==================== ESKI TUGMALAR ====================
fallback = Router()


@fallback.callback_query()
async def stale_button(call: CallbackQuery):
    await call.answer()


# ==================== ISHGA TUSHIRISH ====================
async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_routers(group, private, fallback)
    asyncio.create_task(scheduler(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
