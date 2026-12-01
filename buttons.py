from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import PLANS, UPI_ID, OWNER_USERNAME


def main_menu_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ START FORWARDING", callback_data="startfwd")],
        [
            InlineKeyboardButton("🔐 Login", callback_data="login"),
            InlineKeyboardButton("🎯 Set Channel", callback_data="setch"),
        ],
        [
            InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
            InlineKeyboardButton("🛒 Buy Premium", callback_data="buy"),
        ],
        [
            InlineKeyboardButton("📋 My Plan", callback_data="myplan"),
            InlineKeyboardButton("🆔 Get ID", callback_data="getid"),
        ],
        [InlineKeyboardButton("ℹ️ Help & Commands", callback_data="help")],
        [InlineKeyboardButton("👨‍💻 Owner", url=f"https://t.me/{OWNER_USERNAME}")],
    ])


def plans_kb():
    rows = []
    for key, p in PLANS.items():
        tag = " ⭐" if key == "30d" else ""
        rows.append([InlineKeyboardButton(
            f"{p['emoji']} {p['label']} — ₹{p['price']}{tag}",
            callback_data=f"plan_{key}"
        )])
    return InlineKeyboardMarkup(rows)


def payment_kb(plan_key: str, price: int):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📲 Pay via UPI App", url=f"upi://pay?pa={UPI_ID}&pn=SRCBot&am={price}&cu=INR")],
        [InlineKeyboardButton("✅ Payment Done — Send Proof", callback_data=f"paysent_{plan_key}")],
        [InlineKeyboardButton("🔙 Back to Plans", callback_data="buy")],
    ])


def admin_approve_kb(uid: int, msg_id: int):
    keys = list(PLANS.keys())
    rows = []
    for i in range(0, len(keys), 2):
        row = []
        for k in keys[i:i+2]:
            row.append(InlineKeyboardButton(
                f"✅ {PLANS[k]['label']}",
                callback_data=f"appv_{uid}_{k}_{msg_id}"
            ))
        rows.append(row)
    rows.append([InlineKeyboardButton("❌ Reject", callback_data=f"rjct_{uid}_{msg_id}")])
    return InlineKeyboardMarkup(rows)


def settings_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Caption", callback_data="setg_caption"),
         InlineKeyboardButton("✏️ Rename Prefix", callback_data="setg_rename")],
        [InlineKeyboardButton("🧹 Remove Words", callback_data="setg_remove"),
         InlineKeyboardButton("🔗 Hyperlink", callback_data="setg_link")],
        [InlineKeyboardButton("🗑 Reset All Settings", callback_data="setg_reset")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="gomenu")],
    ])


def back_kb(cb="gomenu"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=cb)]])
