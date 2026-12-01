import os

# ================= TELEGRAM CONFIG =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))

# ================= PAYMENT CONFIG =================
UPI_ID = os.environ.get("UPI_ID", "")
UPI_NAME = os.environ.get("UPI_NAME", "Bot Owner")

# ================= BOT INFO =================
BOT_NAME = os.environ.get("BOT_NAME", "SRC EXTRACTOR")
OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "Owner")

# ================= LIMITS =================
FREE_LIMIT = 5
FORWARD_DELAY = 0.6

# ================= PREMIUM PLANS =================
PLANS = {
    "1d":  {"days": 1,  "price": 15,  "emoji": "⚡", "label": "1 Day"},
    "3d":  {"days": 3,  "price": 40,  "emoji": "🔥", "label": "3 Days"},
    "5d":  {"days": 5,  "price": 60,  "emoji": "💎", "label": "5 Days"},
    "7d":  {"days": 7,  "price": 80,  "emoji": "🚀", "label": "7 Days"},
    "15d": {"days": 15, "price": 140, "emoji": "👑", "label": "15 Days"},
    "30d": {"days": 30, "price": 250, "emoji": "🏆", "label": "30 Days — BEST VALUE"},
}
