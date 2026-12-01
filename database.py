import time
import sqlite3

db = sqlite3.connect("bot.db", check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    free_used INTEGER DEFAULT 0,
    premium_until REAL DEFAULT 0,
    session_string TEXT,
    dest_id TEXT,
    caption TEXT DEFAULT '',
    rename_prefix TEXT DEFAULT '',
    remove_words TEXT DEFAULT '',
    hyperlink TEXT DEFAULT '',
    thumb_id TEXT DEFAULT ''
)""")
db.commit()


def get_user(uid: int):
    row = db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    if not row:
        db.execute("INSERT INTO users (user_id) VALUES (?)", (uid,))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    return row


def set_value(uid: int, field: str, value):
    db.execute(f"UPDATE users SET {field}=? WHERE user_id=?", (value, uid))
    db.commit()


def is_premium(uid: int) -> bool:
    return get_user(uid)[2] > time.time()


def add_premium_days(uid: int, days: int):
    u = get_user(uid)
    remaining = max(0.0, u[2] - time.time())
    new_until = time.time() + (days * 86400) + remaining
    set_value(uid, "premium_until", new_until)
    set_value(uid, "free_used", 0)


def days_left(uid: int) -> float:
    u = get_user(uid)
    return max(0.0, (u[2] - time.time()) / 86400)


def add_usage(uid: int, count: int):
    u = get_user(uid)
    set_value(uid, "free_used", u[1] + count)
