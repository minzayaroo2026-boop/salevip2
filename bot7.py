import os
import io
import re
import json
import time
import html
import hashlib
import threading
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests
from flask import Flask, request, jsonify, render_template_string
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = (os.environ.get("ADMIN_ID") or "").strip()     # Owner Telegram ID
DB_CHANNEL_ID = os.environ.get("DB_CHANNEL_ID")           # Private DB Channel ID (-100...)
REPORT_URL = (os.environ.get("REPORT_URL") or "").strip().rstrip("/")  # Render 3 URL

MM_TZ = timezone(timedelta(hours=6, minutes=30))

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# ====================================================
# ဆက်သွယ်ရန် Bot Links
# ====================================================
BOT_LINK_1 = "https://t.me/TranslateMovies2vip_bot"
BOT_LINK_2 = "https://t.me/Oursource2_bot"

BOT_USERNAME = ""
db_message_id = None
db_lock = threading.Lock()

# Database Data
db_data = {
    "payments": [
        {"type": "KPay", "number": "09764199664", "name": "Min Zayar Oo"}
    ],
    "packages": {
        "1": {"label": "1 Movie", "price": "1,000 Ks", "links": []},
        "10": {"label": "10 Movies", "price": "5,000 Ks", "links": []},
        "20": {"label": "20 Movies", "price": "6,000 Ks", "links": []},
        "30": {"label": "30 Movies", "price": "8,000 Ks", "links": []}
    },
    "upgrades": {
        "10to20": {"label": "10 မှ 20 Movies တိုး (+10 ကား)", "price": "2,000 Ks"},
        "10to30": {"label": "10 မှ 30 Movies တိုး (+20 ကား)", "price": "4,000 Ks"}
    },
    "upgrade_admins": [
        "@beststoryken"
    ],
    "staff_admins": [],     # Staff Admin User IDs (လောလောဆယ် အလွတ်ထားသည်)
    "used_slips": {}
}

def now_mm():
    return datetime.now(MM_TZ)

def is_owner(chat_id):
    return bool(ADMIN_ID) and str(chat_id) == str(ADMIN_ID)

def get_all_admins():
    admins = []
    if ADMIN_ID:
        admins.append(str(ADMIN_ID))
    for sid in db_data.get("staff_admins", []):
        s = str(sid).strip()
        if s and s not in admins:
            admins.append(s)
    return admins

def is_admin(chat_id):
    return str(chat_id) in get_all_admins()

# ----------------------------------------------------
# ၁။ Telegram Mini App HTML (လေးထောင့်ကွက် File Upload Box)
# ----------------------------------------------------
UPLOAD_PAGE_HTML = """
<!DOCTYPE html>
<html lang="my">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>ငွေလွှဲပြေစာ ပို့ရန်</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body {
      margin: 0; padding: 16px;
      background: var(--tg-theme-bg-color, #17212b);
      color: var(--tg-theme-text-color, #ffffff);
    }
    .card {
      background: var(--tg-theme-secondary-bg-color, #232e3c);
      border-radius: 14px; padding: 18px;
      max-width: 440px; margin: 0 auto;
    }
    h2 { margin: 0 0 6px; font-size: 18px; }
    .badge {
      display: inline-block; background: #2b5278; color: #fff;
      padding: 4px 10px; border-radius: 8px; font-size: 13px; margin-bottom: 14px;
    }
    label { display: block; font-size: 13px; margin: 12px 0 6px; opacity: 0.9; font-weight: 600; }
    select, input[type="text"] {
      width: 100%; padding: 11px 12px; border-radius: 10px;
      border: 1px solid rgba(255,255,255,0.18);
      background: var(--tg-theme-bg-color, #17212b);
      color: var(--tg-theme-text-color, #ffffff);
      font-size: 14px; outline: none;
    }
    .upload-box {
      border: 2px dashed #4ea4f6;
      border-radius: 12px;
      padding: 24px 14px;
      text-align: center;
      cursor: pointer;
      background: rgba(78, 164, 246, 0.08);
      margin-top: 6px;
      transition: 0.2s;
    }
    .upload-box:active { transform: scale(0.99); }
    .upload-icon { font-size: 36px; margin-bottom: 6px; }
    .upload-text { font-size: 14px; font-weight: 600; }
    .upload-sub { font-size: 12px; opacity: 0.75; margin-top: 4px; }
    #slipInput { display: none; }
    #previewImg {
      display: none; width: 100%; max-height: 240px;
      object-fit: contain; border-radius: 10px; margin-top: 12px;
      border: 1px solid rgba(255,255,255,0.15);
    }
    .btn {
      width: 100%; margin-top: 18px; padding: 13px;
      border: none; border-radius: 10px;
      background: var(--tg-theme-button-color, #2ea6ff);
      color: var(--tg-theme-button-text-color, #ffffff);
      font-size: 15px; font-weight: 700; cursor: pointer;
    }
    .btn:disabled { opacity: 0.5; cursor: not-allowed; }
    .status {
      margin-top: 12px; text-align: center; font-size: 13px;
      padding: 10px; border-radius: 8px; display: none;
    }
    .status.ok { display: block; background: rgba(46, 204, 113, 0.2); color: #2ecc71; }
    .status.err { display: block; background: rgba(231, 76, 60, 0.2); color: #ff6b6b; }
  </style>
</head>
<body>
  <div class="card">
    <h2>🧾 ငွေလွှဲပြေစာ ပို့ရန်</h2>
    <div class="badge">🎬 {{ ctx }}</div>

    <form id="slipForm">
      <input type="hidden" name="uid" id="uidField" value="{{ uid }}" />
      <input type="hidden" name="ctx" value="{{ ctx }}" />

      <label for="payType">💳 ဘယ် Pay ကနေ ငွေလွှဲထားလဲ?</label>
      <select name="pay_type" id="payType" required>
        {% for pt in pay_types %}
        <option value="{{ pt }}">{{ pt }}</option>
        {% endfor %}
      </select>

      <label for="noteInput">📝 မှတ်ချက် / ဇာတ်ကားနာမည် (Optional)</label>
      <input type="text" name="note" id="noteInput" placeholder="ဥပမာ - 10 to 20 / ကားနာမည်" />

      <label>📸 ငွေလွှဲပြေစာပုံ (Screenshot) ထည့်ပါ</label>
      <div class="upload-box" onclick="document.getElementById('slipInput').click()">
        <div class="upload-icon">📤</div>
        <div class="upload-text" id="uploadText">ဒီလေးထောင့်ကွက်ကို နှိပ်ပြီး ပြေစာပုံ ရွေးပါ</div>
        <div class="upload-sub">JPG / PNG Screenshot ကိုသာ ထည့်ပေးပါ</div>
        <img id="previewImg" alt="Slip Preview" />
      </div>
      <input type="file" name="slip" id="slipInput" accept="image/*" required />

      <button type="submit" class="btn" id="submitBtn">✅ ပြေစာပို့မည်</button>
      <div class="status" id="statusBox"></div>
    </form>
  </div>

  <script>
    const tg = window.Telegram && window.Telegram.WebApp;
    if (tg) {
      tg.ready();
      tg.expand();
      if (tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) {
        document.getElementById("uidField").value = tg.initDataUnsafe.user.id;
      }
    }

    const slipInput = document.getElementById("slipInput");
    const previewImg = document.getElementById("previewImg");
    const uploadText = document.getElementById("uploadText");
    const form = document.getElementById("slipForm");
    const submitBtn = document.getElementById("submitBtn");
    const statusBox = document.getElementById("statusBox");

    slipInput.addEventListener("change", function () {
      const file = this.files[0];
      if (file) {
        uploadText.textContent = "✅ ရွေးချယ်ပြီး: " + file.name;
        const reader = new FileReader();
        reader.onload = (e) => {
          previewImg.src = e.target.result;
          previewImg.style.display = "block";
        };
        reader.readAsDataURL(file);
      }
    });

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (!slipInput.files[0]) {
        statusBox.className = "status err";
        statusBox.textContent = "⚠️ ငွေလွှဲပြေစာပုံကို အရင်ရွေးပေးပါ။";
        return;
      }
      submitBtn.disabled = true;
      submitBtn.textContent = "⏳ ပေးပို့နေပါသည်...";
      statusBox.style.display = "none";

      try {
        const formData = new FormData(form);
        const res = await fetch("/api/upload_slip", { method: "POST", body: formData });
        const data = await res.json();
        if (data.ok) {
          statusBox.className = "status ok";
          statusBox.textContent = data.duplicate
            ? "⚠️ ဤပြေစာကို ယခင်က အသုံးပြုပြီးသား ဖြစ်နေပါသည်။"
            : "✅ ငွေလွှဲပြေစာ ပေးပို့ပြီးပါပြီ! ခေတ္တစောင့်ဆိုင်းပေးပါ။";
          setTimeout(() => { if (tg) tg.close(); }, 1400);
        } else {
          throw new Error(data.error || "ပေးပို့မရပါ");
        }
      } catch (err) {
        statusBox.className = "status err";
        statusBox.textContent = "❌ Error: " + err.message;
        submitBtn.disabled = false;
        submitBtn.textContent = "✅ ပြေစာပို့မည်";
      }
    });
  </script>
</body>
</html>
"""

# ----------------------------------------------------
# ၂။ Report Bot (@translatemoviesken_bot) ဆီ Auto-Save လှမ်းပို့ခြင်း
# ----------------------------------------------------
def send_slip_to_report_bot(file_bytes, filename, mime_type, uid, raw_name, ctx_label, pay_type, note):
    if not REPORT_URL:
        return
    dt = now_mm()
    data = {
        "admin_id": str(ADMIN_ID),
        "bot": f"@{BOT_USERNAME}",
        "user_id": str(uid),
        "customer": raw_name,
        "item": ctx_label,
        "pay_type": pay_type,
        "note": note or "",
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M")
    }
    url = f"{REPORT_URL}/api/save_slip"
    for attempt in range(2):
        try:
            files = {"slip": (filename or "slip.jpg", io.BytesIO(file_bytes), mime_type or "image/jpeg")}
            r = requests.post(url, data=data, files=files, timeout=30)
            if r.status_code == 200 and r.json().get("ok"):
                return
            print(f"Report save_slip error: {r.status_code} {r.text[:200]}")
        except Exception as e:
            print(f"Report save_slip exception (try {attempt+1}): {e}")
            time.sleep(2)

def send_accept_to_report_bot(channel_id, channel_title, user_id, customer_name):
    if not REPORT_URL:
        return
    dt = now_mm()
    payload = {
        "admin_id": str(ADMIN_ID),
        "bot": f"@{BOT_USERNAME}",
        "channel_id": str(channel_id),
        "channel": channel_title or "VIP Channel",
        "user_id": str(user_id),
        "customer": customer_name,
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M")
    }
    url = f"{REPORT_URL}/api/add_accept"
    def _post():
        for attempt in range(2):
            try:
                r = requests.post(url, json=payload, timeout=25)
                if r.status_code == 200 and r.json().get("ok"):
                    return
            except Exception as e:
                print(f"Report add_accept exception (try {attempt+1}): {e}")
                time.sleep(2)
    threading.Thread(target=_post, daemon=True).start()

# ----------------------------------------------------
# ၃။ Slip Processing (Duplicate စစ် + Auto-Save to Report Channel)
# ----------------------------------------------------
def process_payment_slip(uid, display_name, raw_name, file_bytes, filename, mime_type, ctx_label, pay_type, note, source_label):
    load_db()
    slip_hash = hashlib.sha256(file_bytes).hexdigest()[:16]
    now_str = now_mm().strftime("%Y-%m-%d %H:%M")
    used_slips = db_data.setdefault("used_slips", {})
    prev_record = used_slips.get(slip_hash)
    is_duplicate = bool(prev_record)
    safe_note = html.escape(note) if note else "မှတ်ချက်မပါပါ"

    if not is_duplicate:
        used_slips[slip_hash] = f"{raw_name} ({now_str})"
        save_db()
        # Approve မလိုဘဲ @translatemoviesken_bot ရဲ့ Channel ထဲ Auto-Save သိမ်းမည်
        threading.Thread(
            target=send_slip_to_report_bot,
            args=(file_bytes, filename, mime_type, uid, raw_name, ctx_label, pay_type, note),
            daemon=True
        ).start()

    # Owner + Staff Admin များဆီ ပို့ပေးမည်
    if is_duplicate:
        caption_text = (
            f"🚨 <b>DUPLICATE SLIP (ပြေစာ ၂ ခါထပ်နေပါသည် — စာရင်းမသွင်းပါ)!</b> (@{BOT_USERNAME})\n\n"
            f"👤 လက်ရှိပို့သူ: {display_name}\n"
            f"🆔 User ID: <code>{uid}</code>\n"
            f"📌 ယခင်မှတ်တမ်း: {html.escape(str(prev_record))}\n"
            f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
            f"💳 Pay: <b>{html.escape(pay_type)}</b>\n"
            f"📝 မှတ်ချက်: {safe_note}"
        )
    else:
        caption_text = (
            f"🧾 <b>Payment Slip အသစ်! ({html.escape(source_label)})</b> (@{BOT_USERNAME})\n"
            f"👤 ပေးပို့သူ: {display_name}\n"
            f"🆔 User ID: <code>{uid}</code>\n"
            f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
            f"💳 Pay: <b>{html.escape(pay_type)}</b>\n"
            f"🕒 အချိန်: {now_str}\n"
            f"📝 မှတ်ချက်: {safe_note}\n"
            f"💾 <i>(Report Channel ထဲ Auto-Save ပြီး)</i>"
        )

    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton("⚠️ Slip ပြန်ပို့ခိုင်းမည် (ငြင်းမည်)", callback_data=f"reject_{uid}"))

    for adm in get_all_admins():
        try:
            photo_io = io.BytesIO(file_bytes)
            photo_io.name = filename or "slip.jpg"
            bot.send_photo(adm, photo_io, caption=caption_text[:1020], parse_mode="HTML", reply_markup=markup)
        except Exception as e:
            print(f"Send slip to admin {adm} error: {e}")

    return is_duplicate

# ----------------------------------------------------
# ၄။ Flask Routes (Mini App & Upload API)
# ----------------------------------------------------
@app.route('/')
def home():
    return f"VIP Bot (@{BOT_USERNAME}) is running 24/7!"

@app.route('/upload')
def upload_page():
    uid = request.args.get("uid", "")
    ctx = request.args.get("ctx", "VIP Package")
    pay_types = get_unique_payment_types()
    return render_template_string(UPLOAD_PAGE_HTML, uid=uid, ctx=ctx, pay_types=pay_types)

@app.route('/api/upload_slip', methods=['POST'])
def api_upload_slip():
    uid_str = (request.form.get("uid") or "").strip()
    ctx_label = (request.form.get("ctx") or "VIP Package").strip()
    pay_type = (request.form.get("pay_type") or "KPay").strip()
    note = (request.form.get("note") or "").strip()
    file = request.files.get("slip")

    if not file:
        return jsonify({"ok": False, "error": "ပြေစာပုံ မပါဝင်ပါ"}), 400
    file_bytes = file.read()
    if not file_bytes:
        return jsonify({"ok": False, "error": "ဖိုင်အလွတ် ဖြစ်နေပါသည်"}), 400

    uid = int(uid_str) if uid_str.isdigit() else 0
    display_name = f"User_{uid}"
    raw_name = display_name
    if uid:
        try:
            chat_info = bot.get_chat(uid)
            full_name = f"{chat_info.first_name or ''} {chat_info.last_name or ''}".strip()
            raw_name = full_name if full_name else (f"@{chat_info.username}" if chat_info.username else display_name)
            safe_name = html.escape(full_name) if full_name else "Customer"
            display_name = f"{safe_name} (@{html.escape(chat_info.username)})" if chat_info.username else safe_name
        except Exception:
            pass

    is_duplicate = process_payment_slip(
        uid, display_name, raw_name, file_bytes, file.filename or "slip.jpg",
        file.mimetype or "image/jpeg", ctx_label, pay_type, note, "Mini App"
    )

    if uid:
        try:
            if is_duplicate:
                bot.send_message(
                    uid,
                    "⚠️ <b>သတိပေးချက်</b>\n\nဤငွေလွှဲပြေစာကို ယခင်က အသုံးပြုပြီးသား ဖြစ်နေပါသည်။ ပြေစာအသစ် ဖြစ်ပါက ပြန်လည်ပေးပို့ပေးပါခင်ဗျာ 🙏",
                    parse_mode="HTML",
                    reply_markup=get_main_buttons()
                )
            else:
                bot.send_message(
                    uid,
                    f"ကျေးဇူးတင်ပါတယ် <b>{display_name}</b> ခင်ဗျာ 🙏\n\n"
                    f"✅ <b>{html.escape(ctx_label)} ({html.escape(pay_type)})</b> အတွက် ငွေလွှဲပြေစာပုံကို Admin ထံ ပေးပို့ပြီးပါပြီ။ ခေတ္တစောင့်ဆိုင်းပေးပါဗျ။",
                    parse_mode="HTML",
                    reply_markup=get_main_buttons()
                )
        except Exception as e:
            print(f"User notify error: {e}")

    return jsonify({"ok": True, "duplicate": is_duplicate})

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def background_tasks():
    while True:
        time.sleep(300)
        url = os.environ.get("RENDER_EXTERNAL_URL")
        if url:
            try:
                requests.get(url, timeout=10)
            except Exception as e:
                print(f"Ping error: {e}")
        load_db()

# ----------------------------------------------------
# ၅။ Private Channel Database (Document + Text Compatible)
# ----------------------------------------------------
def normalize_packages(pkgs):
    for k, v in pkgs.items():
        if "links" not in v:
            old_link = v.pop("link", "").strip()
            v["links"] = [{"name": "", "url": old_link}] if old_link else []
        else:
            fixed = []
            for item in v["links"]:
                if isinstance(item, str) and item.strip():
                    fixed.append({"name": "", "url": item.strip()})
                elif isinstance(item, dict) and item.get("url"):
                    fixed.append({"name": item.get("name", ""), "url": item["url"].strip()})
            v["links"] = fixed
    return pkgs

def load_db():
    global db_data, db_message_id
    if not DB_CHANNEL_ID:
        return
    with db_lock:
        try:
            chat = bot.get_chat(DB_CHANNEL_ID)
            pm = chat.pinned_message
            if not pm:
                return
            db_message_id = pm.message_id
            raw_json = None
            if pm.document:
                finfo = bot.get_file(pm.document.file_id)
                raw_json = bot.download_file(finfo.file_path).decode("utf-8")
            elif pm.text:
                raw_json = pm.text
            if raw_json:
                loaded = json.loads(raw_json)
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("packages"), dict):
                        db_data["packages"] = normalize_packages(loaded["packages"])
                    if isinstance(loaded.get("payments"), list):
                        db_data["payments"] = loaded["payments"]
                    if isinstance(loaded.get("upgrades"), dict):
                        db_data["upgrades"] = loaded["upgrades"]
                    if isinstance(loaded.get("upgrade_admins"), list):
                        db_data["upgrade_admins"] = loaded["upgrade_admins"]
                    if isinstance(loaded.get("staff_admins"), list):
                        db_data["staff_admins"] = loaded["staff_admins"]
                    if isinstance(loaded.get("used_slips"), dict):
                        db_data["used_slips"] = loaded["used_slips"]
        except Exception as e:
            print(f"DB Load error: {e}")

def save_db():
    global db_message_id
    if not DB_CHANNEL_ID:
        return False
    with db_lock:
        used = db_data.setdefault("used_slips", {})
        if len(used) > 2500:
            for old_k in list(used.keys())[:-2500]:
                del used[old_k]

        json_bytes = json.dumps(db_data, ensure_ascii=False, indent=2).encode("utf-8")
        bio = io.BytesIO(json_bytes)
        bio.name = "vip_db.json"
        old_id = db_message_id
        try:
            msg = bot.send_document(DB_CHANNEL_ID, bio, caption=f"VIP DB ({now_mm().strftime('%Y-%m-%d %H:%M')})")
            bot.pin_chat_message(DB_CHANNEL_ID, msg.message_id, disable_notification=True)
            db_message_id = msg.message_id
            if old_id and old_id != msg.message_id:
                try:
                    bot.delete_message(DB_CHANNEL_ID, old_id)
                except Exception:
                    pass
            return True
        except Exception as e:
            print(f"DB Save error: {e}")
            return False

# ----------------------------------------------------
# ၆။ UI Helpers & Buttons
# ----------------------------------------------------
def get_raw_name(user):
    full = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return full if full else (f"@{user.username}" if user.username else f"User_{user.id}")

def get_user_display(user):
    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    safe_name = html.escape(full_name) if full_name else "Customer"
    if user.username:
        return f"{safe_name} (@{html.escape(user.username)})"
    return safe_name

def get_sorted_pkg_keys():
    return sorted(db_data["packages"].keys(), key=lambda x: int(x) if x.isdigit() else 9999)

def get_unique_payment_types():
    seen = []
    for p in db_data.get("payments", []):
        t = str(p.get("type", "")).strip()
        if t and t not in seen:
            seen.append(t)
    return seen or ["KPay", "Wave"]

def make_slip_upload_button(user_id, ctx_label):
    base_url = (os.environ.get("WEBAPP_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if base_url.startswith("https://"):
        url = f"{base_url}/upload?uid={user_id}&ctx={urllib.parse.quote(ctx_label)}"
        return InlineKeyboardButton("🧾 ငွေလွှဲပြေစာ ပို့ရန်", web_app=WebAppInfo(url=url))
    return InlineKeyboardButton("🧾 ငွေလွှဲပြေစာ ပို့ရန်", callback_data="slip_fallback")

def format_payments_block():
    payments = db_data.get("payments", [])
    if not payments:
        return "💳 <b>ငွေလွှဲရန် အကောင့်များ</b>\n• Admin ထံ ဆက်သွယ်မေးမြန်းပါ။"
    lines = ["💳 <b>ငွေလွှဲရန် အကောင့်များ</b>"]
    for p in payments:
        lines.append(f"📱 <b>{html.escape(p.get('type', 'Payment'))}</b> – <code>{html.escape(p.get('number', ''))}</code> ({html.escape(p.get('name', ''))})")
    return "\n".join(lines)

def format_upgrade_admins_block():
    admins = db_data.get("upgrade_admins", [])
    if not admins:
        return ""
    lines = ["📩 <b>သက်တမ်းတိုးရန် ဆက်သွယ်ရမည့် Admin အကောင့်များ</b>"]
    for adm in admins:
        lines.append(f"• {html.escape(str(adm))}")
    return "\n".join(lines)

def get_main_buttons():
    markup = InlineKeyboardMarkup(row_width=1)
    for k in get_sorted_pkg_keys():
        pkg = db_data["packages"][k]
        markup.add(InlineKeyboardButton(f"🎥 {pkg.get('label', f'{k} Movies')} – {pkg.get('price', '')}", callback_data=f"pkg_{k}"))
    markup.add(InlineKeyboardButton("♻️ သက်တမ်းတိုး / Upgrade (10->20 / 10->30)", callback_data="menu_upgrade"))
    return markup

def append_status_to_msg(msg, status_line):
    try:
        if msg.caption is not None:
            bot.edit_message_caption(f"{msg.caption}\n\n{status_line}"[:1020], chat_id=msg.chat.id, message_id=msg.message_id)
        elif msg.text is not None:
            bot.edit_message_text(f"{msg.text}\n\n{status_line}"[:4090], chat_id=msg.chat.id, message_id=msg.message_id)
    except Exception:
        pass

def build_start_message(user):
    display_name = get_user_display(user)
    pkg_lines = []
    for k in get_sorted_pkg_keys():
        pkg = db_data["packages"][k]
        extra = " <i>(အထူးကား 2,000 Ks)</i>" if k == "1" else ""
        pkg_lines.append(f"🎥 {html.escape(pkg.get('label', f'{k} Movies'))} – <b>{html.escape(pkg.get('price', ''))}</b>{extra}")

    upg_lines = [f"⚡ {html.escape(item['label'])} – <b>{html.escape(item['price'])}</b>" for _, item in db_data.get("upgrades", {}).items()]

    return (
        f"မင်္ဂလာပါ <b>{display_name}</b> ခင်ဗျာ 🙏\n\n"
        f"🎬 <b>VIP MEMBER PRICE LIST</b> 🎬\n\n"
        f"📌 <b>VIP ဇာတ်ကားဈေးနှုန်းများ</b>\n"
        f"{chr(10).join(pkg_lines)}\n\n"
        f"♻️ <b>သက်တမ်းတိုး / Upgrade နှုန်းထားများ</b>\n"
        f"{chr(10).join(upg_lines)}\n\n"
        f"{format_payments_block()}\n\n"
        f"📩 <b>ဆက်သွယ်ရန်</b>\n"
        f"• {BOT_LINK_1}\n"
        f"• {BOT_LINK_2}\n\n"
        f"⚠️ <b>သတိပေးချက်</b>\n"
        f"1️⃣ ကျေးဇူးပြု၍ မန်ဘာဝင်လိုသူများအနေဖြင့် အပေါ်ပါ ဈေးနှုန်းများကို သေချာဖတ်ရှုပြီး Admin စစ်ဆေးပေးချိန်ကို ခေတ္တစောင့်ဆိုင်းပေးပါရန် မေတ္တာရပ်ခံအပ်ပါသည် 🙏\n"
        f"2️⃣ <b>ငွေလွှဲပြေစာ (Payment Slip) ကို \"🧾 ငွေလွှဲပြေစာ ပို့ရန်\" နေရာတွင်သာ ပေးပို့ပေးရန် အရေးကြီးပါသည်။</b>"
    )

def extract_target_user_id(reply_msg):
    if not reply_msg:
        return None
    if getattr(reply_msg, "forward_from", None):
        return reply_msg.forward_from.id
    text_to_search = reply_msg.text or reply_msg.caption or ""
    for pattern in [r"User ID:\s*(\d+)", r"\bID:\s*(\d+)", r"🆔\s*(\d+)"]:
        match = re.search(pattern, text_to_search)
        if match:
            return int(match.group(1))
    return None

def forward_admin_reply_to_customer(message, target_id):
    try:
        ct = message.content_type
        if ct == "text":
            bot.send_message(target_id, f"📩 <b>Admin မှ စာ -</b>\n\n{html.escape(message.text)}", parse_mode="HTML")
        elif ct == "photo":
            cap = f"📩 <b>Admin မှ ပုံ -</b>\n{html.escape(message.caption)}" if message.caption else "📩 <b>Admin မှ ပုံ</b>"
            bot.send_photo(target_id, message.photo[-1].file_id, caption=cap, parse_mode="HTML")
        elif ct == "document":
            cap = f"📩 <b>Admin မှ ဖိုင် -</b>\n{html.escape(message.caption)}" if message.caption else "📩 <b>Admin မှ ဖိုင်</b>"
            bot.send_document(target_id, message.document.file_id, caption=cap, parse_mode="HTML")
        elif ct == "video":
            cap = f"📩 <b>Admin မှ ဗီဒီယို -</b>\n{html.escape(message.caption)}" if message.caption else "📩 <b>Admin မှ ဗီဒီယို</b>"
            bot.send_video(target_id, message.video.file_id, caption=cap, parse_mode="HTML")
        elif ct == "voice":
            bot.send_voice(target_id, message.voice.file_id, caption="📩 Admin မှ အသံဖိုင်")
        elif ct == "audio":
            bot.send_audio(target_id, message.audio.file_id)
        elif ct == "sticker":
            bot.send_sticker(target_id, message.sticker.file_id)
        else:
            bot.copy_message(target_id, message.chat.id, message.message_id)
        bot.reply_to(message, f"✅ Customer (<code>{target_id}</code>) ဆီ ပို့ပြီးပါပြီ။", parse_mode="HTML")
    except Exception as e:
        bot.reply_to(message, f"❌ Customer ဆီ ပို့မရပါ: {e}")

# ----------------------------------------------------
# ၇။ Channel Join Request & Auto Accept Tracking
# ----------------------------------------------------
@bot.chat_join_request_handler()
def handle_join_request(req):
    user = req.from_user
    chat = req.chat
    display_name = get_user_display(user)
    channel_title = html.escape(chat.title or "VIP Channel")

    try:
        bot.send_message(
            user.id,
            f"မင်္ဂလာပါ <b>{display_name}</b> ခင်ဗျာ 🙏\n\n"
            f"📢 <b>{channel_title}</b> သို့ Join Request ပေးပို့ထားတာကို တွေ့ရှိရပါသည်။\n\n"
            f"{format_payments_block()}\n\n"
            f"⚠️ ငွေလွှဲပြီးပါက <b>\"🧾 ငွေလွှဲပြေစာ ပို့ရန်\"</b> မှတစ်ဆင့် ပြေစာပုံ ပေးပို့ပေးပါဗျ။",
            parse_mode="HTML",
            reply_markup=get_main_buttons()
        )
    except Exception as e:
        print(f"Join request DM error: {e}")

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("✅ Accept (လက်ခံမည်)", callback_data=f"jr_acc_{chat.id}_{user.id}"),
        InlineKeyboardButton("❌ Decline (ငြင်းမည်)", callback_data=f"jr_dec_{chat.id}_{user.id}")
    )
    msg_text = (
        f"🚪 <b>Channel Join Request အသစ်!</b> (@{BOT_USERNAME})\n\n"
        f"📢 Channel: <b>{channel_title}</b>\n"
        f"👤 Customer: {display_name}\n"
        f"🆔 User ID: <code>{user.id}</code>"
    )
    for adm in get_all_admins():
        try:
            bot.send_message(adm, msg_text, parse_mode="HTML", reply_markup=markup)
        except Exception as e:
            print(f"Admin notify jr error ({adm}): {e}")

@bot.chat_member_handler()
def handle_chat_member_update(update):
    try:
        old_status = update.old_chat_member.status
        new_status = update.new_chat_member.status
        if old_status in ("left", "kicked", "restricted") and new_status == "member":
            chat = update.chat
            if str(chat.id) == str(DB_CHANNEL_ID):
                return
            user = update.new_chat_member.user
            if user.is_bot:
                return
            send_accept_to_report_bot(chat.id, chat.title or f"Channel_{chat.id}", user.id, get_raw_name(user))
    except Exception as e:
        print(f"chat_member track error: {e}")

# ----------------------------------------------------
# ၈။ Admin Commands (Price, Pay, Links, Upgrade, Staff Admin, Reply)
# ----------------------------------------------------
@bot.message_handler(commands=['admin'])
def set_admin(message):
    global ADMIN_ID
    if not ADMIN_ID:
        ADMIN_ID = str(message.chat.id)
    if not is_admin(message.chat.id):
        return
    db_status = "✅ ချိတ်ဆက်ပြီး" if DB_CHANNEL_ID else "⚠️ DB_CHANNEL_ID မထည့်ရသေးပါ"
    rep_status = f"✅ {REPORT_URL}" if REPORT_URL else "⚠️ REPORT_URL မထည့်ရသေးပါ"
    webapp_url = os.environ.get("WEBAPP_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "မရှိသေးပါ"
    bot.reply_to(
        message,
        f"✅ <b>Admin Panel (@{BOT_USERNAME})</b>\n"
        f"🆔 Your ID: <code>{message.chat.id}</code>\n"
        f"🗄 DB Channel: {db_status}\n"
        f"📊 Report URL: {html.escape(rep_status)}\n"
        f"🌐 Mini App: {html.escape(webapp_url)}\n\n"
        f"💳 <b>KPay / Wave ထည့်-ပြင်-ဖျက်:</b>\n"
        f"• <code>/addpay Wave | 09xxxxxxxxx | Min Zayar Oo</code>\n"
        f"• <code>/editpay 1 KPay | 09764199664 | Min Zayar Oo</code>\n"
        f"• <code>/delpay 1</code>\n\n"
        f"🎬 <b>1/10/20/30 Movies ဈေးနှင့် Link ထည့်-ပြင်-ဖျက်:</b>\n"
        f"• <code>/setprice 10 5,000 Ks</code> / <code>/delpkg 30</code>\n"
        f"• <code>/addlink 1 ကားနာမည် | https://t.me/+xxx</code>\n"
        f"• <code>/editlink 1 1 ကားနာမည်အသစ် | https://t.me/+xxx</code>\n"
        f"• <code>/dellink 1 1</code>\n\n"
        f"♻️ <b>သက်တမ်းတိုး / Upgrade:</b>\n"
        f"• <code>/setupg 10to20 2,000 Ks</code>\n"
        f"• <code>/addupgadmin @username</code> / <code>/delupgadmin 1</code>\n\n"
        f"👮 <b>Staff Admin ထည့်/ဖျက် (Owner Only):</b>\n"
        f"• <code>/addstaff 123456789</code> / <code>/delstaff 123456789</code>\n\n"
        f"💬 <b>Customer Reply:</b> စာကို Swipe Reply ပြန်ပါ (သို့) <code>/reply UserID စာသား</code>\n"
        f"⚙️ /settings | /sync",
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.message_handler(commands=['sync'])
def sync_db_cmd(message):
    if not is_admin(message.chat.id):
        return
    load_db()
    bot.reply_to(message, "🔄 Database မှ Data အသစ်များကို Sync လုပ်ပြီးပါပြီ!")

@bot.message_handler(commands=['reply'])
def cmd_reply_customer(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/reply 123456789 မင်္ဂလာပါ</code>", parse_mode="HTML")
        return
    target_id = int(parts[1])
    try:
        bot.send_message(target_id, f"📩 <b>Admin မှ စာ -</b>\n\n{html.escape(parts[2])}", parse_mode="HTML")
        bot.reply_to(message, f"✅ Customer (<code>{target_id}</code>) ဆီ စာပို့ပြီးပါပြီ။", parse_mode="HTML")
    except Exception as e:
        bot.reply_to(message, f"❌ ပို့မရပါ: {e}")

# --- Staff Admin Commands (Owner Only) ---
@bot.message_handler(commands=['addstaff'])
def add_staff_admin(message):
    if not is_owner(message.chat.id):
        bot.reply_to(message, "⛔ Owner တစ်ဦးတည်းသာ Staff Admin ထည့်နိုင်ပါသည်။")
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addstaff 123456789</code> (Staff ရဲ့ Telegram User ID ဂဏန်းထည့်ပါ)", parse_mode="HTML")
        return
    sid = parts[1].strip()
    load_db()
    staffs = db_data.setdefault("staff_admins", [])
    if sid not in staffs:
        staffs.append(sid)
        save_db()
        bot.reply_to(message, f"👮 Staff Admin (<code>{sid}</code>) ကို ထည့်သွင်းပြီးပါပြီ!", parse_mode="HTML")
    else:
        bot.reply_to(message, f"ℹ️ <code>{sid}</code> က Staff Admin စာရင်းထဲမှာ ရှိပြီးသားပါ။", parse_mode="HTML")

@bot.message_handler(commands=['delstaff'])
def del_staff_admin(message):
    if not is_owner(message.chat.id):
        bot.reply_to(message, "⛔ Owner တစ်ဦးတည်းသာ Staff Admin ဖျက်နိုင်ပါသည်။")
        return
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/delstaff 123456789</code> (သို့) <code>/delstaff 1</code>", parse_mode="HTML")
        return
    val = parts[1].strip()
    load_db()
    staffs = db_data.get("staff_admins", [])
    if val in staffs:
        staffs.remove(val)
        save_db()
        bot.reply_to(message, f"🗑 Staff Admin (<code>{val}</code>) ကို ဖျက်ပြီးပါပြီ။", parse_mode="HTML")
    elif val.isdigit() and 1 <= int(val) <= len(staffs):
        removed = staffs.pop(int(val) - 1)
        save_db()
        bot.reply_to(message, f"🗑 Staff Admin (<code>{removed}</code>) ကို ဖျက်ပြီးပါပြီ။", parse_mode="HTML")
    else:
        bot.reply_to(message, "❌ Staff Admin စာရင်းထဲမှာ မတွေ့ပါ။ /settings နဲ့ စစ်ပါ။")

# --- Upgrade Contact Admin (@username) ---
@bot.message_handler(commands=['addupgadmin'])
def add_upgrade_admin(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addupgadmin @beststoryken</code>", parse_mode="HTML")
        return
    acc = parts[1].strip()
    load_db()
    admins = db_data.setdefault("upgrade_admins", [])
    if acc not in admins:
        admins.append(acc)
        save_db()
        bot.reply_to(message, f"👤 သက်တမ်းတိုး Admin <b>{html.escape(acc)}</b> ကို ထည့်ပြီးပါပြီ!", parse_mode="HTML")
    else:
        bot.reply_to(message, f"ℹ️ <b>{html.escape(acc)}</b> ရှိပြီးသားပါ။", parse_mode="HTML")

@bot.message_handler(commands=['delupgadmin'])
def del_upgrade_admin(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/delupgadmin 1</code>", parse_mode="HTML")
        return
    idx = int(parts[1]) - 1
    load_db()
    admins = db_data.get("upgrade_admins", [])
    if 0 <= idx < len(admins):
        removed = admins.pop(idx)
        save_db()
        bot.reply_to(message, f"🗑 <b>{html.escape(str(removed))}</b> ကို ဖျက်ပြီးပါပြီ။", parse_mode="HTML")
    else:
        bot.reply_to(message, "❌ နံပါတ်မရှိပါ။ /settings နဲ့ စစ်ပါ။")

# --- Payment Accounts (Add / Edit / Delete) ---
@bot.message_handler(commands=['addpay'])
def add_payment(message):
    if not is_admin(message.chat.id):
        return
    parts = [x.strip() for x in message.text[7:].strip().split("|")]
    if len(parts) < 3 or not parts[0] or not parts[1]:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addpay Wave | 09764199664 | Min Zayar Oo</code>", parse_mode="HTML")
        return
    load_db()
    db_data.setdefault("payments", []).append({"type": parts[0], "number": parts[1], "name": parts[2]})
    save_db()
    bot.reply_to(message, f"💳 <b>{html.escape(parts[0])}</b> – <code>{html.escape(parts[1])}</code> ထည့်ပြီးပါပြီ!", parse_mode="HTML")

@bot.message_handler(commands=['editpay'])
def edit_payment(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/editpay 1 KPay | 09764199664 | Min Zayar Oo</code>", parse_mode="HTML")
        return
    idx = int(parts[1]) - 1
    fields = [x.strip() for x in parts[2].split("|")]
    if len(fields) < 3:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/editpay 1 KPay | 09764199664 | Min Zayar Oo</code>", parse_mode="HTML")
        return
    load_db()
    payments = db_data.get("payments", [])
    if 0 <= idx < len(payments):
        payments[idx] = {"type": fields[0], "number": fields[1], "name": fields[2]}
        save_db()
        bot.reply_to(message, f"✏️ Pay ({idx+1}) ကို <b>{html.escape(fields[0])}</b> – <code>{html.escape(fields[1])}</code> သို့ ပြင်ပြီးပါပြီ!", parse_mode="HTML")
    else:
        bot.reply_to(message, "❌ နံပါတ်မရှိပါ။ /settings နဲ့ စစ်ပါ။")

@bot.message_handler(commands=['delpay'])
def delete_payment(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/delpay 1</code>", parse_mode="HTML")
        return
    idx = int(parts[1]) - 1
    load_db()
    payments = db_data.get("payments", [])
    if 0 <= idx < len(payments):
        removed = payments.pop(idx)
        save_db()
        bot.reply_to(message, f"🗑 <b>{html.escape(removed['type'])}</b> ဖျက်ပြီးပါပြီ။", parse_mode="HTML")
    else:
        bot.reply_to(message, "❌ နံပါတ်မရှိပါ။")

# --- Packages & Prices & Links (Add / Edit / Delete) ---
@bot.message_handler(commands=['setprice'])
def set_price(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/setprice 10 5,000 Ks</code>", parse_mode="HTML")
        return
    pkg_key, new_price = parts[1], parts[2].strip()
    load_db()
    if pkg_key not in db_data["packages"]:
        label = "1 Movie" if pkg_key == "1" else f"{pkg_key} Movies"
        db_data["packages"][pkg_key] = {"label": label, "price": new_price, "links": []}
    else:
        db_data["packages"][pkg_key]["price"] = new_price
    save_db()
    bot.reply_to(message, f"💰 <b>{pkg_key} Movie(s)</b> ဈေးနှုန်းကို <b>{html.escape(new_price)}</b> သို့ ပြင်ပြီးပါပြီ!", parse_mode="HTML")

@bot.message_handler(commands=['setupg'])
def set_upgrade_price(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/setupg 10to20 2,000 Ks</code>", parse_mode="HTML")
        return
    upg_key, new_price = parts[1].strip(), parts[2].strip()
    load_db()
    upgrades = db_data.setdefault("upgrades", {})
    default_labels = {"10to20": "10 မှ 20 Movies တိုး (+10 ကား)", "10to30": "10 မှ 30 Movies တိုး (+20 ကား)"}
    if upg_key not in upgrades:
        upgrades[upg_key] = {"label": default_labels.get(upg_key, upg_key), "price": new_price}
    else:
        upgrades[upg_key]["price"] = new_price
    save_db()
    bot.reply_to(message, f"♻️ <b>{html.escape(upgrades[upg_key]['label'])}</b> ဈေးနှုန်းကို <b>{html.escape(new_price)}</b> သို့ သတ်မှတ်ပြီးပါပြီ!", parse_mode="HTML")

@bot.message_handler(commands=['addlink', 'setlink'])
def add_package_link(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addlink 1 ကားနာမည် | https://t.me/+xxxxx</code>", parse_mode="HTML")
        return
    pkg_key, rest = parts[1], parts[2].strip()
    link_name, link_url = ([x.strip() for x in rest.split("|", 1)] if "|" in rest else ("", rest))
    load_db()
    if pkg_key not in db_data["packages"]:
        label = "1 Movie" if pkg_key == "1" else f"{pkg_key} Movies"
        db_data["packages"][pkg_key] = {"label": label, "price": "မသတ်မှတ်ရသေးပါ", "links": []}
    db_data["packages"][pkg_key]["links"].append({"name": link_name, "url": link_url})
    save_db()
    count = len(db_data["packages"][pkg_key]["links"])
    bot.reply_to(message, f"🔗 <b>{db_data['packages'][pkg_key]['label']}</b> Link ({count}) ထည့်ပြီးပါပြီ!\n{link_url}", parse_mode="HTML", disable_web_page_preview=True)

@bot.message_handler(commands=['editlink'])
def edit_package_link(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split(maxsplit=3)
    if len(parts) < 4 or not parts[1].isdigit() or not parts[2].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/editlink 1 1 ကားနာမည်အသစ် | https://t.me/+xxxxx</code>", parse_mode="HTML")
        return
    pkg_key, idx, rest = parts[1], int(parts[2]) - 1, parts[3].strip()
    link_name, link_url = ([x.strip() for x in rest.split("|", 1)] if "|" in rest else ("", rest))
    load_db()
    if pkg_key not in db_data["packages"]:
        bot.reply_to(message, "❌ Package မရှိပါ။")
        return
    links = db_data["packages"][pkg_key].get("links", [])
    if 0 <= idx < len(links):
        links[idx] = {"name": link_name, "url": link_url}
        save_db()
        bot.reply_to(message, f"✏️ Link ({idx+1}) ကို ပြင်ပြီးပါပြီ!\n{link_url}", parse_mode="HTML", disable_web_page_preview=True)
    else:
        bot.reply_to(message, "❌ Link နံပါတ် မရှိပါ။ /settings နဲ့ စစ်ပါ။")

@bot.message_handler(commands=['dellink'])
def delete_package_link(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split()
    if len(parts) < 3 or parts[1] not in db_data["packages"] or not parts[2].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/dellink 10 1</code>", parse_mode="HTML")
        return
    pkg_key, idx = parts[1], int(parts[2]) - 1
    load_db()
    links = db_data["packages"][pkg_key].get("links", [])
    if 0 <= idx < len(links):
        removed = links.pop(idx)
        save_db()
        bot.reply_to(message, f"🗑 Link ({idx+1}) ဖျက်ပြီးပါပြီ။\n{removed['url']}", parse_mode="HTML", disable_web_page_preview=True)
    else:
        bot.reply_to(message, "❌ Link နံပါတ် မရှိပါ။")

@bot.message_handler(commands=['delpkg'])
def delete_package(message):
    if not is_admin(message.chat.id):
        return
    parts = message.text.split()
    load_db()
    if len(parts) < 2 or parts[1] not in db_data["packages"]:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/delpkg 30</code>", parse_mode="HTML")
        return
    label = db_data["packages"][parts[1]].get("label", f"{parts[1]} Movies")
    del db_data["packages"][parts[1]]
    save_db()
    bot.reply_to(message, f"🗑 <b>{label}</b> ဖျက်ပြီးပါပြီ။", parse_mode="HTML")

@bot.message_handler(commands=['settings', 'links', 'payments'])
def show_settings(message):
    if not is_admin(message.chat.id):
        return
    load_db()
    pay_lines = [f"  {i}. <b>{html.escape(p['type'])}</b> – <code>{html.escape(p['number'])}</code> ({html.escape(p['name'])})" for i, p in enumerate(db_data.get("payments", []), 1)]
    pkg_lines = []
    for k in get_sorted_pkg_keys():
        pkg = db_data["packages"][k]
        l_strs = [f"  {i}. 🔗 {html.escape(item.get('name') or 'Link')}: {item['url']}" for i, item in enumerate(pkg.get("links", []), 1)]
        pkg_lines.append(f"• <b>{pkg.get('label')}:</b> {pkg.get('price')}\n" + ("\n".join(l_strs) if l_strs else "  Link မရှိပါ"))
    upg_lines = [f"• <code>{k}</code> ({v['label']}): <b>{v['price']}</b>" for k, v in db_data.get("upgrades", {}).items()]
    adm_lines = [f"  {i}. {html.escape(str(a))}" for i, a in enumerate(db_data.get("upgrade_admins", []), 1)]
    staff_lines = [f"  {i}. <code>{html.escape(str(s))}</code>" for i, s in enumerate(db_data.get("staff_admins", []), 1)]
    bot.reply_to(
        message,
        f"⚙️ <b>Settings (@{BOT_USERNAME})</b>\n\n"
        f"💳 <b>ငွေလွှဲအကောင့်များ:</b>\n" + ("\n".join(pay_lines) or "  မရှိပါ") + "\n\n"
        f"🎬 <b>Packages:</b>\n" + "\n\n".join(pkg_lines) + "\n\n"
        f"♻️ <b>သက်တမ်းတိုး / Upgrades:</b>\n" + "\n".join(upg_lines) + "\n\n"
        f"👤 <b>သက်တမ်းတိုး Admin (@):</b>\n" + ("\n".join(adm_lines) or "  မရှိပါ") + "\n\n"
        f"👮 <b>Staff Admins (ID):</b>\n" + ("\n".join(staff_lines) or "  မထည့်ရသေးပါ"),
        parse_mode="HTML",
        disable_web_page_preview=True
    )

# ----------------------------------------------------
# ၉။ Callback Handlers
# ----------------------------------------------------
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    data = call.data
    uid = call.from_user.id

    if data == "slip_fallback":
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "📸 ငွေလွှဲပြေစာပုံ (Screenshot) ကို ဤ Chat ထဲသို့ တိုက်ရိုက်ပို့ပေးပါဗျ။")
        return

    if data.startswith("pkg_"):
        pkg_key = data.split("_", 1)[1]
        bot.answer_callback_query(call.id)
        pkg = db_data["packages"].get(pkg_key)
        if not pkg:
            return
        label = pkg.get("label", f"{pkg_key} Movies")
        price = pkg.get("price", "")
        header = (
            f"🎬 <b>{html.escape(label)} – {html.escape(price)}</b> <i>(အထူးကား 2,000 Ks)</i>\n📌 ဇာတ်လမ်းများ စုစည်းထားပါသည်။"
            if pkg_key == "1"
            else f"🎬 <b>{html.escape(label)} – {html.escape(price)}</b>\n📌 ကျေးဇူးပြု၍ Link များကို Join ပေးပါ။"
        )
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(
            InlineKeyboardButton("🔗 Channel Request လုပ်ရန်", callback_data=f"reqlink_{pkg_key}"),
            make_slip_upload_button(uid, label)
        )
        bot.send_message(call.message.chat.id, f"{header}\n\n{format_payments_block()}", parse_mode="HTML", reply_markup=markup)
        return

    if data.startswith("reqlink_"):
        pkg_key = data.split("_", 1)[1]
        bot.answer_callback_query(call.id)
        pkg = db_data["packages"].get(pkg_key)
        if not pkg:
            return
        label = pkg.get("label", f"{pkg_key} Movies")
        links = pkg.get("links", [])
        if not links:
            bot.send_message(call.message.chat.id, f"⏳ <b>{html.escape(label)}</b> အတွက် Channel Link ကို မကြာမီ ထည့်သွင်းပေးပါမည်။", parse_mode="HTML")
            return
        markup = InlineKeyboardMarkup(row_width=1)
        link_lines = []
        for i, item in enumerate(links, 1):
            url = item["url"]
            nm = item.get("name") or (f"Channel {i}" if len(links) > 1 else label)
            link_lines.append(f"🔗 <b>{html.escape(nm)}:</b> {url}")
            if url.startswith("http"):
                markup.add(InlineKeyboardButton(f"🔗 {nm} ဝင်ရောက်ရန်", url=url))
        markup.add(make_slip_upload_button(uid, label))
        bot.send_message(
            call.message.chat.id,
            f"📢 <b>{html.escape(label)} — Channel Link များ</b>\n\n" + "\n".join(link_lines) + "\n\n"
            f"⚠️ Link ကို Join Request နှိပ်ပြီးပါက အောက်ပါ <b>\"🧾 ငွေလွှဲပြေစာ ပို့ရန်\"</b> ခလုတ်ကို နှိပ်ပြီး ပြေစာပုံတင်ပေးပါဗျ။",
            parse_mode="HTML",
            reply_markup=markup,
            disable_web_page_preview=True
        )
        return

    if data == "menu_upgrade":
        bot.answer_callback_query(call.id)
        upg_lines = [f"⚡ {html.escape(v['label'])} – <b>{html.escape(v['price'])}</b>" for _, v in db_data.get("upgrades", {}).items()]
        adm_block = format_upgrade_admins_block()
        adm_section = f"\n\n{adm_block}" if adm_block else ""
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(make_slip_upload_button(uid, "သက်တမ်းတိုး / Upgrade"))
        bot.send_message(
            call.message.chat.id,
            f"♻️ <b>သက်တမ်းတိုး / Upgrade နှုန်းထားများ</b>\n\n"
            + "\n".join(upg_lines) + "\n\n"
            + format_payments_block()
            + adm_section,
            parse_mode="HTML",
            reply_markup=markup
        )
        return

    # Admin-only callbacks (Owner + Staff Admins)
    if not is_admin(call.message.chat.id):
        return

    if data.startswith("jr_acc_"):
        parts = data.split("_")
        chat_id, target_id = int(parts[2]), int(parts[3])
        try:
            bot.approve_chat_join_request(chat_id, target_id)
            ch_title = "VIP Channel"
            try:
                ch_title = bot.get_chat(chat_id).title or ch_title
            except Exception:
                pass
            cust_name = f"User_{target_id}"
            try:
                uinfo = bot.get_chat(target_id)
                cust_name = f"{uinfo.first_name or ''} {uinfo.last_name or ''}".strip() or (f"@{uinfo.username}" if uinfo.username else cust_name)
            except Exception:
                pass
            send_accept_to_report_bot(chat_id, ch_title, target_id, cust_name)
            try:
                bot.send_message(target_id, "🎉 <b>ဂုဏ်ယူပါတယ်ခင်ဗျာ!</b>\n\n✅ VIP Channel Join Request ကို Admin မှ လက်ခံ (Accept) ပေးလိုက်ပါပြီ။ ဝင်ရောက်ကြည့်ရှုနိုင်ပါပြီဗျ 🙏", parse_mode="HTML")
            except Exception:
                pass
            bot.answer_callback_query(call.id, "✅ Channel ထဲ လက်ခံပြီးပါပြီ!")
            append_status_to_msg(call.message, "✅ [Accept လုပ်ပြီးပါပြီ]")
        except Exception as e:
            bot.answer_callback_query(call.id, f"Accept မရပါ: {e}", show_alert=True)
        return

    if data.startswith("jr_dec_"):
        parts = data.split("_")
        chat_id, target_id = int(parts[2]), int(parts[3])
        try:
            bot.decline_chat_join_request(chat_id, target_id)
            try:
                bot.send_message(target_id, "⚠️ <b>Admin မှ အကြောင်းကြားစာ</b>\n\nငွေလွှဲပြေစာ (Payment Slip) ပေးပို့ပြီးမှ ပြန်လည် Join Request နှိပ်ပေးပါခင်ဗျာ 🙏", parse_mode="HTML")
            except Exception:
                pass
            bot.answer_callback_query(call.id, "❌ ငြင်းပယ်ပြီးပါပြီ!")
            append_status_to_msg(call.message, "❌ [Decline လုပ်ပြီးပါပြီ]")
        except Exception as e:
            bot.answer_callback_query(call.id, f"Decline မရပါ: {e}", show_alert=True)
        return

    if data.startswith("reject_"):
        target_id = int(data.split("_")[1])
        try:
            bot.send_message(
                target_id,
                "⚠️ <b>Admin မှ အကြောင်းကြားစာ</b>\n\nလူကြီးမင်း ပေးပို့ထားသော Payment Slip ပုံမရှင်းလင်းပါသဖြင့် <b>ငွေလွှဲပြေစာ (Payment Slip)</b> ကို ပြန်လည်ပေးပို့ပေးပါခင်ဗျာ 🙏",
                parse_mode="HTML"
            )
            bot.answer_callback_query(call.id, "⚠️ ပြေစာပြန်ပို့ခိုင်းပြီးပါပြီ!")
            append_status_to_msg(call.message, "⚠️ [Slip ပြန်ပို့ခိုင်းပြီးပါပြီ]")
        except Exception as e:
            bot.answer_callback_query(call.id, f"ပို့မရပါ: {e}", show_alert=True)

# ----------------------------------------------------
# ၁၀။ /start နှင့် Media/Text Handlers (Reply Fixed)
# ----------------------------------------------------
@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    user = message.from_user
    if not is_admin(message.chat.id):
        for adm in get_all_admins():
            try:
                bot.send_message(adm, f"🔔 <b>Customer အသစ် (@{BOT_USERNAME})</b>\n👤 အမည်: {get_user_display(user)}\n🆔 User ID: <code>{user.id}</code>", parse_mode="HTML")
            except Exception:
                pass
    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

@bot.message_handler(content_types=['photo', 'document', 'video', 'voice', 'audio', 'sticker'])
def handle_media(message):
    user = message.from_user
    if is_admin(message.chat.id):
        if message.reply_to_message:
            target_id = extract_target_user_id(message.reply_to_message)
            if target_id:
                forward_admin_reply_to_customer(message, target_id)
        return

    if message.content_type not in ('photo', 'document'):
        bot.reply_to(message, "📸 ငွေလွှဲပြေစာပုံ (Screenshot) ကို <b>\"🧾 ငွေလွှဲပြေစာ ပို့ရန်\"</b> မှတစ်ဆင့် ပေးပို့ပေးပါခင်ဗျာ။", parse_mode="HTML", reply_markup=get_main_buttons())
        return

    try:
        if message.photo:
            finfo = bot.get_file(message.photo[-1].file_id)
            fname, mime = "slip.jpg", "image/jpeg"
        else:
            finfo = bot.get_file(message.document.file_id)
            fname = message.document.file_name or "slip.jpg"
            mime = message.document.mime_type or "image/jpeg"
        file_bytes = bot.download_file(finfo.file_path)
    except Exception as e:
        print(f"Download media error: {e}")
        bot.reply_to(message, "❌ ပုံဖတ်မရပါ၊ ပြန်လည်ပေးပို့ပေးပါ။")
        return

    display_name = get_user_display(user)
    raw_name = get_raw_name(user)
    is_duplicate = process_payment_slip(
        user.id, display_name, raw_name, file_bytes, fname, mime,
        "Direct Upload", "KPay", message.caption or "", "Direct Chat"
    )

    if is_duplicate:
        bot.reply_to(message, "⚠️ <b>သတိပေးချက်</b>\n\nဤငွေလွှဲပြေစာကို ယခင်က အသုံးပြုပြီးသား ဖြစ်နေပါသည်။", parse_mode="HTML", reply_markup=get_main_buttons())
    else:
        bot.reply_to(message, f"✅ ကျေးဇူးတင်ပါတယ် <b>{display_name}</b> — ပြေစာကို Admin ထံ ပေးပို့ပြီးပါပြီ။", parse_mode="HTML", reply_markup=get_main_buttons())

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user = message.from_user
    if is_admin(message.chat.id):
        if message.reply_to_message:
            target_id = extract_target_user_id(message.reply_to_message)
            if target_id:
                forward_admin_reply_to_customer(message, target_id)
                return
        return

    for adm in get_all_admins():
        try:
            bot.send_message(
                adm,
                f"💬 <b>Customer စာအသစ်</b> (@{BOT_USERNAME})\n"
                f"👤 {get_user_display(user)}\n"
                f"🆔 User ID: <code>{user.id}</code>\n"
                f"✉️ {html.escape(message.text or '')}",
                parse_mode="HTML"
            )
        except Exception:
            pass

    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

# ----------------------------------------------------
# ၁၁။ Bot Start
# ----------------------------------------------------
def start_bot_polling():
    global BOT_USERNAME
    try:
        BOT_USERNAME = bot.get_me().username or "VIP_Bot"
    except Exception:
        BOT_USERNAME = "VIP_Bot"
    load_db()
    while True:
        try:
            bot.remove_webhook()
            time.sleep(2)
            print(f"@{BOT_USERNAME} စတင်အလုပ်လုပ်နေပါပြီ...")
            bot.polling(
                non_stop=True,
                interval=1,
                timeout=20,
                allowed_updates=["message", "callback_query", "chat_join_request", "chat_member"]
            )
        except Exception as e:
            print(f"Polling error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=background_tasks, daemon=True).start()
    start_bot_polling()
