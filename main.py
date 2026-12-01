import re
import io
import os
import time
import qrcode
import asyncio
import traceback
import threading
from urllib.parse import quote
from flask import Flask

from pyrogram import Client, filters
from pyrogram.errors import (
    SessionPasswordNeeded, PhoneCodeInvalid, PhoneCodeExpired,
    FloodWait, RPCError
)
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from config import (
    BOT_TOKEN, API_ID, API_HASH, ADMIN_ID, UPI_ID, UPI_NAME,
    BOT_NAME, FREE_LIMIT, FORWARD_DELAY, PLANS
)
import database as db
from buttons import (
    main_menu_kb, plans_kb, payment_kb, admin_approve_kb,
    settings_kb, back_kb
)

app = Client("src_extractor", api_id=API_ID, api_hash=API_HASH,
            bot_token=BOT_TOKEN, workers=30)

STATES = {}
LOGIN = {}
STOP_FLAGS = {}
ACTIVE_TRANSFERS = {}   # ek user = ek transfer at a time

WELCOME = (
    "✨ **{name}** ✨\n\n"
    "⚡ **Fastest Telegram Content Extractor**\n"
    "🔐 Private & Restricted Channels\n"
    "📝 Custom Caption + Rename\n"
    "🎬 Video/Files bulk transfer\n\n"
    "📊 **Status:** {status}\n"
    "🧑 **Session:** {session}\n"
    "🎯 **Destination:** {dest}\n\n"
    "👇 **Choose an option:**"
)


def status_text(uid):
    u = db.get_user(uid)
    if db.is_premium(uid):
        return "👑 PREMIUM ACTIVE"
    return f"🆓 FREE TIER — {u[1]}/{FREE_LIMIT} Used"


def session_status(uid):
    return "✅ Connected" if db.get_user(uid)[3] else "❌ Missing (/login)"


def dest_status(uid):
    d = db.get_user(uid)[4]
    return f"✅ `{d}`" if d else "❌ Not Set"


async def send_menu(m, uid):
    await m.reply(
        WELCOME.format(name=BOT_NAME, status=status_text(uid),
                       session=session_status(uid), dest=dest_status(uid)),
        reply_markup=main_menu_kb(),
        disable_web_page_preview=True,
    )


# ══════════════════ /start ══════════════════
@app.on_message(filters.command("start"))
async def start_cmd(c, m: Message):
    STATES.pop(m.from_user.id, None)
    ACTIVE_TRANSFERS.pop(m.from_user.id, None)
    db.get_user(m.from_user.id)
    await send_menu(m, m.from_user.id)


@app.on_callback_query(filters.regex("^gomenu$"))
async def go_menu(c, q):
    STATES.pop(q.from_user.id, None)
    await q.message.delete()
    await send_menu(q.message, q.from_user.id)
    await q.answer()


@app.on_callback_query(filters.regex("^getid$"))
async def get_id(c, q):
    await q.message.reply(f"🆔 Your ID: `{q.from_user.id}`")
    await q.answer()


@app.on_callback_query(filters.regex("^help$"))
async def help_menu(c, q):
    await q.message.reply(
        "📖 **COMMANDS:**\n\n"
        "`/start` — Main Menu\n"
        "`/login` — Account connect\n"
        "`/setchannel` — Destination set\n"
        "`/setting` — Settings\n"
        "`/buy` — Premium plans 🛒\n"
        "`/myplan` — Plan status\n"
        "`/stop` — Transfer rok do\n"
        "`/id` — Telegram ID\n"
        "`/logout` — Session disconnect\n"
        "`/reset` — Settings reset\n\n"
        "📤 **Fast Start:** Login → SetChannel → Start Forwarding!\n\n"
        "✅ **Restricted content bhi chalega** — download+upload karke!"
    )
    await q.answer()


# ══════════════════ LOGIN FLOW ══════════════════
async def ask_login(m):
    await m.reply(
        "🔐 **LOGIN — Step 1/3**\n\n"
        "📱 Apna **mobile number** bhejo:\n"
        "Example: `+919876543210` ya `919876543210`\n\n"
        "✅ Dono format chalega!",
        reply_markup=back_kb(),
    )
    STATES[m.from_user.id] = {"step": "phone"}


@app.on_callback_query(filters.regex("^login$"))
async def login_cb(c, q):
    await ask_login(q.message)
    await q.answer()


@app.on_message(filters.command("login"))
async def login_cmd(c, m):
    await ask_login(m)


@app.on_message(filters.command("logout"))
async def logout_cmd(c, m):
    db.set_value(m.from_user.id, "session_string", None)
    LOGIN.pop(m.from_user.id, None)
    STATES.pop(m.from_user.id, None)
    await m.reply("✅ **Logged out!** Session delete ho gayi.")


async def handle_phone(m):
    uid = m.from_user.id
    phone = m.text.strip().replace(" ", "").replace("-", "")
    if not phone.startswith("+"):
        phone = "+" + phone
    if not re.match(r"^\+\d{10,14}$", phone):
        return await m.reply(
            "❌ **Invalid number!**\n\nSahi format me bhejo:\n`+919876543210` ya `919876543210`"
        )
    msg = await m.reply("⏳ Code bhej rahe hain...")
    try:
        client = Client(f"login_{uid}", API_ID, API_HASH, in_memory=True)
        await client.connect()
        sent = await client.send_code(phone)
    except Exception as e:
        STATES.pop(uid, None)
        return await msg.edit_text(f"❌ Error: `{e}`\n\nDobara /login karo")
    LOGIN[uid] = {"client": client, "phone": phone, "hash": sent.phone_code_hash}
    STATES[uid] = {"step": "code"}
    await msg.edit_text(
        "🔐 **LOGIN — Step 2/3**\n\n"
        "✅ Telegram ne code bheja hai!\n"
        "📩 **Verification code** bhejo:"
    )


async def handle_code(m):
    uid = m.from_user.id
    data = LOGIN.get(uid)
    if not data:
        STATES.pop(uid, None)
        return await m.reply("⚠️ Session gayab! Pehle /login karo.")
    code = m.text.strip().replace(" ", "")
    if not code.isdigit():
        return await m.reply("❌ Sirf **numbers** bhejo! Telegram app wala code:")
    try:
        await data["client"].sign_in(data["phone"], data["hash"], code)
    except (PhoneCodeInvalid, PhoneCodeExpired):
        STATES.pop(uid, None)
        return await m.reply("❌ Code galat/expired! Dobara /login karo")
    except SessionPasswordNeeded:
        STATES[uid] = {"step": "password"}
        return await m.reply(
            "🔐 **LOGIN — Step 3/3**\n\n🔒 2FA enabled hai!\n🔑 Apna **cloud password** bhejo:"
        )
    except Exception as e:
        STATES.pop(uid, None)
        return await m.reply(f"❌ Error: `{e}`\n\nDobara /login karo")
    await finish_login(m, uid)


async def handle_password(m):
    uid = m.from_user.id
    data = LOGIN.get(uid)
    if not data:
        STATES.pop(uid, None)
        return await m.reply("⚠️ Pehle /login karo.")
    try:
        await data["client"].check_password(m.text.strip())
    except Exception:
        return await m.reply("❌ Galat password! Dobara try karo:")
    await finish_login(m, uid)


async def finish_login(m, uid):
    data = LOGIN.pop(uid, None)
    STATES.pop(uid, None)
    if not data:
        return
    try:
        session_str = await data["client"].export_session_string()
        await data["client"].disconnect()
    except Exception as e:
        return await m.reply(f"❌ Error: `{e}`)
    db.set_value(uid, "session_string", session_str)
    await m.reply(
        "🎉 **LOGIN SUCCESS!**\n\n✅ Account connect ho gaya!\n"
        "➡️ Ab **Set Channel** dabao!",
        reply_markup=main_menu_kb(),
    )


# ══════════════════ SET CHANNEL ══════════════════
async def ask_dest(m):
    await m.reply(
        "🎯 **DESTINATION SETUP**\n\n"
        "📍 Channel/group **ID** bhejo:\n"
        "Format: `-1001234567890`\n\n"
        "💡 Ya `mine` likho — **Saved Messages** me aayega",
        reply_markup=back_kb(),
    )
    STATES[m.from_user.id] = {"step": "dest"}


@app.on_callback_query(filters.regex("^setch$"))
async def setch_cb(c, q):
    await ask_dest(q.message)
    await q.answer()


@app.on_message(filters.command("setchannel"))
async def setch_cmd(c, m):
    await ask_dest(m)


@app.on_message(filters.command("id"))
async def id_cmd(c, m):
    await m.reply(f"🆔 Your ID: `{m.from_user.id}`\n💬 Chat ID: `{m.chat.id}`")


async def handle_dest(m):
    uid = m.from_user.id
    text = m.text.strip()
    if text.lower() in ("mine", "me"):
        db.set_value(uid, "dest_id", "me")
        return await m.reply("✅ Destination — **Saved Messages** 💾")
    if re.match(r"^-\d{5,}$", text) or re.match(r"^@[\w_]{4,}$", text):
        db.set_value(uid, "dest_id", text)
        return await m.reply(f"✅ Destination set: `{text}`")
    await m.reply("❌ Invalid! Format: `-100xxxxxxxxxx` ya `mine`")


# ══════════════════ SETTINGS ══════════════════
@app.on_callback_query(filters.regex("^settings$"))
async def settings_cb(c, q):
    u = db.get_user(q.from_user.id)
    await q.message.reply(
        "⚙️ **SETTINGS — Permanent**\n\n"
        f"📝 Caption: `{u[5] or '—'}`\n"
        f"✏️ Rename Prefix: `{u[6] or '—'}`\n"
        f"🧹 Remove Words: `{u[7] or '—'}`\n"
        f"🔗 Hyperlink: `{u[8] or '—'}`\n\n"
        "💡 Har transfer me auto-apply hoga!",
        reply_markup=settings_kb(),
    )
    await q.answer()


SETTING_PROMPTS = {
    "caption": ("caption", "📝 **CAPTION**\n\nNaya caption bhejo:\n💡 `{original}` = original caption"),
    "rename": ("rename_prefix", "✏️ **RENAME PREFIX**\n\nFile name ke aage ka text:\nExample: `@MyChannel | `"),
    "remove": ("remove_words", "🧹 **REMOVE WORDS**\n\nComma se words likho:\nExample: `join, link, channel`"),
    "link": ("hyperlink", "🔗 **HYPERLINK**\n\nCaption bottom me lagne wala text:"),
}


@app.on_callback_query(filters.regex(r"^setg_(\w+)$"))
async def setg_cb(c, q):
    field = q.data.split("_")[1]
    if field not in SETTING_PROMPTS:
        return await q.answer()
    db_field, prompt = SETTING_PROMPTS[field]
    STATES[q.from_user.id] = {"step": f"set_{db_field}"}
    await q.message.reply(prompt)
    await q.answer()


@app.on_callback_query(filters.regex("^setg_reset$"))
async def setg_reset(c, q):
    uid = q.from_user.id
    for f in ("caption", "rename_prefix", "remove_words", "hyperlink", "thumb_id"):
        db.set_value(uid, f, "")
    await q.answer("✅ Settings reset!", show_alert=True)
    await q.message.delete()


async def apply_setting(m, field, value):
    db.set_value(m.from_user.id, field, value)
    STATES.pop(m.from_user.id, None)
    await m.reply("✅ **Saved!** Ab har transfer me auto-apply hoga! 🎯")


# ══════════════════ BUY / PAYMENT ══════════════════
@app.on_callback_query(filters.regex("^buy$"))
async def buy_cb(c, q):
    await q.message.edit_text(
        "🛒 **PREMIUM PLANS**\n\n"
        "⚡ Unlimited Forwarding\n🔁 Max Speed\n"
        "🎬 Bulk Video Transfer\n📝 Custom Rename\n\n👇 Select plan:",
        reply_markup=plans_kb(),
    )
    await q.answer()


@app.on_message(filters.command("buy"))
async def buy_cmd(c, m):
    await m.reply(
        "🛒 **PREMIUM PLANS**\n\n⚡ Unlimited Forwarding\n🔁 Max Speed\n\n👇 Select plan:",
        reply_markup=plans_kb(),
    )


@app.on_callback_query(filters.regex(r"^plan_(\w+)$"))
async def plan_selected(c, q):
    key = q.data.split("_")[1]
    p = PLANS[key]
    upi_link = f"upi://pay?pa={quote(UPI_ID)}&pn={quote(UPI_NAME)}&am={p['price']}&cu=INR"
    try:
        img = qrcode.make(upi_link)
        bio = io.BytesIO()
        img.save(bio, "PNG")
        bio.seek(0)
        bio.name = "qr.png"
        per_day = f"\n💡 Only ₹{round(p['price']/p['days'],1)}/day!" if key == "30d" else ""
        caption = (
            "🧾 **ORDER SUMMARY**\n"
            f"📦 Plan: {p['emoji']} **{p['label']}**\n"
            f"💰 Price: **₹{p['price']}**{per_day}\n\n"
            f"💳 **UPI ID:** `{UPI_ID}`\n"
            f"👤 Name: `{UPI_NAME}`\n\n"
            "1️⃣ QR scan karo / UPI pay karo\n"
            "2️⃣ **Payment screenshot** yahan bhejo\n"
            "3️⃣ Admin approve karega ✅"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Back to Plans", callback_data="buy")],
        ])
        await q.message.reply_photo(bio, caption=caption, reply_markup=kb)
    except Exception:
        await q.message.reply(
            f"🧾 **ORDER SUMMARY**\n"
            f"📦 Plan: {p['emoji']} **{p['label']}**\n"
            f"💰 Price: **₹{p['price']}**\n\n"
            f"💳 **UPI ID:** `{UPI_ID}`\n"
            f"👤 Name: `{UPI_NAME}`\n\n"
            "**Payment screenshot bhejo** — admin approve karega ✅",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Plans", callback_data="buy")],
            ])
        )
    STATES[q.from_user.id] = {"step": "screenshot", "plan": key}
    await q.answer("Ab screenshot bhejo!")


@app.on_callback_query(filters.regex(r"^paysent_(\w+)$"))
async def paysent_cb(c, q):
    key = q.data.split("_")[1]
    STATES[q.from_user.id] = {"step": "screenshot", "plan": key}
    await q.message.reply("📸 Ab **payment screenshot** bhejo (photo) 👇")
    await q.answer()


@app.on_message(filters.command("proof"))
async def proof_cmd(c, m):
    await m.reply("📸 Ab **payment screenshot** bhejo (photo) 👇")
    STATES[m.from_user.id] = {"step": "screenshot", "plan": "1d"}


@app.on_message(filters.private & filters.photo)
async def on_screenshot(c, m: Message):
    uid = m.from_user.id
    state = STATES.get(uid, {})
    if state.get("step") != "screenshot":
        state = {"step": "screenshot", "plan": "1d"}
    key = state.get("plan", "1d")
    if key not in PLANS:
        key = "1d"
    plan = PLANS[key]
    await m.reply("✅ **Screenshot received!**\n⏳ Admin approval ka wait karo...")
    try:
        await m.copy(ADMIN_ID, caption=(
            f"💰 **NEW PAYMENT CLAIM**\n"
            f"👤 {m.from_user.first_name} | ID: `{uid}`\n"
            f"📦 Plan: {plan['label']} (₹{plan['price']})"
        ))
        await c.send_message(
            ADMIN_ID, "⚡ Approve karo (correct plan select karo):",
            reply_markup=admin_approve_kb(uid, m.id)
        )
    except Exception as e:
        await m.reply(f"⚠️ Admin ko bhejne me error: `{e}`")
    STATES.pop(uid, None)


@app.on_callback_query(filters.regex(r"^appv_(\d+)_(\w+)_(\d+)$"))
async def approve_pay(c, q):
    if q.from_user.id != ADMIN_ID:
        return await q.answer("Admin only!", show_alert=True)
    parts = q.data.split("_")
    uid = int(parts[1])
    plan_key = parts[2]
    if plan_key not in PLANS:
        return await q.answer("Plan invalid!", show_alert=True)
    plan = PLANS[plan_key]
    db.add_premium_days(uid, plan["days"])
    try:
        await c.send_message(uid, (
            "🎉 **PREMIUM ACTIVE!**\n\n"
            f"👑 Plan: {plan['label']}\n⏳ {plan['days']} days\n\n"
            "⚡ Unlimited forwarding unlocked!\n/start karo! 🚀"
        ))
    except Exception:
        pass
    await q.message.edit_text(f"✅ **APPROVED** — {plan['label']} for `{uid}`")
    await q.answer("Approved!")


@app.on_callback_query(filters.regex(r"^rjct_(\d+)_(\d+)$"))
async def reject_pay(c, q):
    if q.from_user.id != ADMIN_ID:
        return await q.answer("Admin only!", show_alert=True)
    uid = int(q.data.split("_")[1])
    try:
        await c.send_message(uid, "❌ Payment rejected! Owner ko contact karo.")
    except Exception:
        pass
    await q.message.edit_text("❌ REJECTED")
    await q.answer("Rejected!")


# ══════════════════ MY PLAN ══════════════════
@app.on_callback_query(filters.regex("^myplan$"))
async def myplan_cb(c, q):
    uid = q.from_user.id
    u = db.get_user(uid)
    if db.is_premium(uid):
        await q.message.reply(
            f"👑 **PREMIUM PLAN**\n\n⏳ Days Left: **{db.days_left(uid):.1f}**\n🔁 Limit: **Unlimited**"
        )
    else:
        await q.message.reply(
            f"🆓 **FREE TIER**\n\n📊 Used: **{u[1]}/{FREE_LIMIT}**\n\n💡 Upgrade: /buy"
        )
    await q.answer()


@app.on_message(filters.command("myplan"))
async def myplan_cmd(c, m):
    uid = m.from_user.id
    if db.is_premium(uid):
        await m.reply(f"👑 **PREMIUM** — {db.days_left(uid):.1f} days left!")
    else:
        await m.reply(f"🆓 **FREE** — {db.get_user(uid)[1]}/{FREE_LIMIT} used")


# ══════════════════ FORWARDING (DOWNLOAD+UPLOAD ENGINE) ══════════════════
@app.on_callback_query(filters.regex("^startfwd$"))
async def startfwd_cb(c, q):
    uid = q.from_user.id
    u = db.get_user(uid)
    await q.answer()
    if ACTIVE_TRANSFERS.get(uid):
        return await q.message.reply("⏳ Ek transfer already chal raha hai! Rokne ke liye `/stop`")
    if not db.is_premium(uid) and u[1] >= FREE_LIMIT:
        return await q.message.reply(
            f"🚫 **Quota khatam!** ({u[1]}/{FREE_LIMIT})\n🛒 Premium lo — ₹15 se!",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🛒 Buy Premium", callback_data="buy")]]
            ),
        )
    if not u[3]:
        await q.message.reply("⚠️ **Session missing!** Pehle **Login** dabao ya `/login`.")
        return
    if not u[4]:
        await q.message.reply("⚠️ **Destination missing!** Pehle **Set Channel** dabao.")
        return
    await q.message.reply(
        "📤 **FORWARD SETUP**\n\n"
        "Source ka **post link** bhejo + **kitne posts** chahiye:\n\n"
        "🔒 Private channel:\n`https://t.me/c/1234567890/500 50`\n\n"
        "🌐 Public channel:\n`https://t.me/channelname/500 50`\n\n"
        "✅ Restricted content bhi chalega!\n*(500 number se peeche ke 50 messages)*"
    )
    STATES[uid] = {"step": "source"}


@app.on_message(filters.command("stop"))
async def stop_cmd(c, m):
    uid = m.from_user.id
    if ACTIVE_TRANSFERS.get(uid):
        await m.reply("🛑 **Rok raha hoon...** transfer turant rukega!")
    else:
        await m.reply(" ℹ️ Koi active transfer nahi hai.")


def build_caption(original, u):
    cap_setting = u[5]
    if cap_setting:
        text = cap_setting.replace("{original}", original or "")
    else:
        text = original or ""
    if u[7]:
        for word in u[7].split(","):
            word = word.strip()
            if word:
                text = text.replace(word, "")
    parts = [p for p in [text.strip(), u[8]] if p]
    final = "\n\n".join(parts)
    if u[6]:
        final = f"{u[6]}\n{final}"
    return final[:1024] if final else None


async def start_transfer(m: Message):
    uid = m.from_user.id
    u = db.get_user(uid)
    premium = db.is_premium(uid)
    remaining_free = FREE_LIMIT - u[1]

    try:
        parts = m.text.strip().split()
        link = parts[0]
        count = int(parts[1]) if len(parts) > 1 else 10
    except (ValueError, IndexError):
        return await m.reply("❌ Format: `https://t.me/c/1234567890/500 50`")

    if not premium and count > remaining_free:
        if remaining_free <= 0:
            return await m.reply("🚫 Quota over! /buy 🛒")
        count = remaining_free
        await m.reply(f"⚠️ Free limit! Sirf **{count}** transfer honge.")

    # Link parse
    try:
        if "/c/" in link:
            p = link.split("/c/")[1].split("/")
            chat_id = int("-100" + p[0])
            start_id = int(p[1]) if len(p) > 1 else 0
        else:
            p = link.split("t.me/")[1].split("/")
            chat_id = p[0]
            start_id = int(p[1]) if len(p) > 1 else 0
    except (ValueError, IndexError):
        return await m.reply("❌ Link galat! Example: `https://t.me/c/1234567890/500`")

    if start_id <= 0:
        return await m.reply("❌ Link me post number missing! Example: `https://t.me/c/1234567890/500`")

    dest = u[4]
    status = await m.reply(
        "⏳ **TRANSFER STARTED**\n"
        f"📦 {count} msgs | {'MAX ⚡' if premium else 'Normal 🆓'}\n\n"
        "🔄 Restricted content: Download → Upload mode ✅"
    )

    ACTIVE_TRANSFERS[uid] = True
    user = Client(f"u_{uid}", API_ID, API_HASH, session_string=u[3], in_memory=True)
    success, failed = 0, 0
    last_edit = 0

    try:
        await user.start()

        # Ek ek message uthao — download karke upload karo
        for i in range(start_id, max(0, start_id - count), -1):
            # STOP check
            stop_flag = STOP_FLAGS.get(uid)
            if stop_flag:
                await asyncio.sleep(0.5)
                break

            try:
                msg_obj = await user.get_messages(chat_id, i)
            except Exception:
                failed += 1
                continue

            # Sirf media files lo
            if msg_obj.empty or msg_obj.service or not (
                msg_obj.video or msg_obj.document or msg_obj.photo or msg_obj.audio
            ):
                continue

            caption = build_caption(msg_obj.caption, u)

            # ✅ METHOD 1: Try copy (fast)
            ok = False
            for attempt in range(2):  # 2 try
                try:
                    await user.copy_message(dest, chat_id, i,
                                            caption=caption) if caption else await user.copy_message(dest, chat_id, i)
                    ok = True
                    break
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                except RPCError:
                    await asyncio.sleep(1)
                except Exception:
                    break

            # ✅ METHOD 2: Copy fail → DOWNLOAD + UPLOAD (restricted content bypass)
            if not ok:
                try:
                    file_path = await user.download_media(msg_obj, in_memory=True)
                    if caption:
                        await user.send_document(
                            dest, file_path,
                            caption=caption,
                            file_name=getattr(msg_obj.document or msg_obj.video, 'file_name', None) or f"file_{i}"
                        ) if (msg_obj.document or msg_obj.video) else await user.send_photo(dest, file_path, caption=caption)
                    else:
                        await user.send_document(dest, file_path) if (msg_obj.document or msg_obj.video) else await user.send_photo(dest, file_path)
                    ok = True
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                except Exception:
                    pass

            if ok:
                success += 1
            else:
                failed += 1

            # Progress update (har 3 sec)
            if time.time() - last_edit > 3:
                last_edit = time.time()
                try:
                    await status.edit_text(
                        f"⏳ **TRANSFERRING**\n"
                        f"✅ Done: {success}/{count}\n"
                        f"❌ Failed: {failed}\n\n"
                        f"🛑 Stop: /stop"
                    )
                except Exception:
                    pass

            await asyncio.sleep(0 if premium else FORWARD_DELAY)

    except Exception as e:
        error_detail = str(e)
        await m.reply(f"❌ **Transfer Error:**\n`{error_detail[:300]}`")
        traceback.print_exc()
    finally:
        try:
            await user.stop()
        except Exception:
            pass

        if not premium:
            db.add_usage(uid, success)

        try:
            await status.edit_text(
                f"✅ **TRANSFER DONE!**\n\n"
                f"✅ Success: **{success}**\n"
                f"❌ Failed: **{failed}**"
            )
        except Exception:
            pass

        STOP_FLAGS.pop(uid, None)
        ACTIVE_TRANSFERS.pop(uid, None)

        # ✅ Dobara START dabaane ki zarurat nahi — menu wapas bhejo
        await m.reply(
            "👇 **Main Menu:**",
            reply_markup=main_menu_kb()
        )


# ══════════════════ TEXT ROUTER ══════════════════
@app.on_message(filters.private & filters.text, group=1)
async def text_router(c, m: Message):
    if m.text and m.text.startswith("/"):
        return
    uid = m.from_user.id
    state = STATES.get(uid)
    if not state:
        return
    step = state.get("step")

    if step == "phone":
        await handle_phone(m)
    elif step == "code":
        await handle_code(m)
    elif step == "password":
        await handle_password(m)
    elif step == "dest":
        STATES.pop(uid, None)
        await handle_dest(m)
    elif step == "source":
        STATES.pop(uid, None)
        await start_transfer(m)
    elif step and step.startswith("set_"):
        field = step[4:]
        await apply_setting(m, field, m.text.strip())


# ══════════════════ MISC ══════════════════
@app.on_message(filters.command("reset"))
async def reset_cmd(c, m):
    uid = m.from_user.id
    for f in ("caption", "rename_prefix", "remove_words", "hyperlink", "thumb_id"):
        db.set_value(uid, f, "")
    STATES.pop(uid, None)
    await m.reply("♻️ **Settings reset!**")


# ══════════════════ FLASK WEB SERVER (Render fix) ══════════════════
web = Flask(__name__)


@web.route("/")
def home():
    return "🤖 SRC EXTRACTOR Bot is RUNNING!"


def run_web():
    web.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))


if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    print("🚀 SRC EXTRACTOR BOT RUNNING!")
    app.run()
