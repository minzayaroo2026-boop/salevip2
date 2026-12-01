import os
import io
import re
import json
import time
import html
import hashlib
import threading
import urllib.parse
import urllib.request
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = os.environ.get("ADMIN_ID")
DB_CHANNEL_ID = os.environ.get("DB_CHANNEL_ID")        # Private DB Channel ID (-100xxxxxxxxxx)
REPORT_BOT_TOKEN = os.environ.get("REPORT_BOT_TOKEN")  # @translatemoviesken_bot Token
REPORT_ADMIN_ID = os.environ.get("REPORT_ADMIN_ID") or ADMIN_ID

bot = telebot.TeleBot(BOT_TOKEN)
report_bot = telebot.TeleBot(REPORT_BOT_TOKEN.strip()) if (REPORT_BOT_TOKEN and REPORT_BOT_TOKEN.strip()) else None
app = Flask(__name__)

# ====================================================
# ဆက်သွယ်ရန် Bot Links
# ====================================================
BOT_LINK_1 = "https://t.me/TranslateMovies2vip_bot"
BOT_LINK_2 = "https://t.me/Oursource2_bot"

BOT_USERNAME = ""
db_message_id = None
pending_approvals = {}    # Admin မှ Approve ငွေပမာဏ ထည့်ရန် စောင့်နေသည့်စာရင်း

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
    "used_slips": {}
}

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
# ၂။ Flask Routes (Mini App & Upload API)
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

    load_db()
    slip_hash = hashlib.sha256(file_bytes).hexdigest()[:16]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    used_slips = db_data.setdefault("used_slips", {})
    prev_record = used_slips.get(slip_hash)
    is_duplicate = bool(prev_record)
    safe_note = html.escape(note) if note else "မှတ်ချက်မပါပါ"

    if not is_duplicate:
        used_slips[slip_hash] = f"{raw_name} ({now_str})"
        save_db()

    if ADMIN_ID:
        photo_io = io.BytesIO(file_bytes)
        photo_io.name = file.filename or "slip.jpg"
        if is_duplicate:
            caption_text = (
                f"🚨 <b>DUPLICATE SLIP (ပြေစာထပ်နေပါသည်)!</b> (@{BOT_USERNAME})\n\n"
                f"👤 လက်ရှိပို့သူ: {display_name} (ID: <code>{uid}</code>)\n"
                f"📌 ယခင်မှတ်တမ်း: {html.escape(str(prev_record))}\n"
                f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
                f"💳 ငွေလွှဲသည့် Pay: <b>{html.escape(pay_type)}</b>\n"
                f"📝 မှတ်ချက်: {safe_note}"
            )
        else:
            caption_text = (
                f"🧾 <b>Payment Slip အသစ်! (Mini App Upload)</b> (@{BOT_USERNAME})\n"
                f"👤 ပေးပို့သူ: {display_name}\n"
                f"🆔 User ID: <code>{uid}</code>\n"
                f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
                f"💳 ငွေလွှဲသည့် Pay: <b>{html.escape(pay_type)}</b>\n"
                f"🕒 အချိန်: {now_str}\n"
                f"📝 မှတ်ချက်: {safe_note}"
            )
        try:
            bot.send_photo(ADMIN_ID, photo_io, caption=caption_text, parse_mode="HTML", reply_markup=get_admin_slip_buttons(uid))
        except Exception as e:
            print(f"Admin send_photo error: {e}")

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
                urllib.request.urlopen(url, timeout=10)
            except Exception as e:
                print(f"Ping error: {e}")
        load_db()

# ----------------------------------------------------
# ၃။ Private Channel Database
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
    try:
        chat = bot.get_chat(DB_CHANNEL_ID)
        if chat.pinned_message and chat.pinned_message.text:
            db_message_id = chat.pinned_message.message_id
            loaded = json.loads(chat.pinned_message.text)
            if isinstance(loaded, dict):
                if "packages" in loaded and isinstance(loaded["packages"], dict):
                    db_data["packages"] = normalize_packages(loaded["packages"])
                if "payments" in loaded and isinstance(loaded["payments"], list):
                    db_data["payments"] = loaded["payments"]
                if "upgrades" in loaded and isinstance(loaded["upgrades"], dict):
                    db_data["upgrades"] = loaded["upgrades"]
                if "upgrade_admins" in loaded and isinstance(loaded["upgrade_admins"], list):
                    db_data["upgrade_admins"] = loaded["upgrade_admins"]
                if "used_slips" in loaded and isinstance(loaded["used_slips"], dict):
                    db_data["used_slips"] = loaded["used_slips"]
    except Exception as e:
        print(f"DB Load error: {e}")

def save_db():
    global db_message_id
    if not DB_CHANNEL_ID:
        return False
    used = db_data.get("used_slips", {})
    if len(used) > 45:
        for old_k in list(used.keys())[:-45]:
            del used[old_k]

    json_text = json.dumps(db_data, ensure_ascii=False)
    try:
        if db_message_id:
            bot.edit_message_text(json_text, chat_id=DB_CHANNEL_ID, message_id=db_message_id)
        else:
            msg = bot.send_message(DB_CHANNEL_ID, json_text)
            bot.pin_chat_message(DB_CHANNEL_ID, msg.message_id, disable_notification=True)
            db_message_id = msg.message_id
        return True
    except Exception as e:
        print(f"DB Save error: {e}")
        try:
            msg = bot.send_message(DB_CHANNEL_ID, json_text)
            bot.pin_chat_message(DB_CHANNEL_ID, msg.message_id, disable_notification=True)
            db_message_id = msg.message_id
            return True
        except Exception as e2:
            print(f"DB Fallback Save error: {e2}")
            return False

def compute_media_hash(message):
    try:
        if message.photo:
            file_info = bot.get_file(message.photo[-1].file_id)
        elif message.document:
            file_info = bot.get_file(message.document.file_id)
        else:
            return None
        file_bytes = bot.download_file(file_info.file_path)
        return hashlib.sha256(file_bytes).hexdigest()[:16]
    except Exception as e:
        print(f"Hash error: {e}")
        return None

def parse_money_amount(text):
    if not text:
        return 0
    cleaned = re.sub(r"[^\d]", "", str(text))
    return int(cleaned) if cleaned else 0

def send_income_to_report_bot(customer_name, item_label, amount_str, money_num):
    if not report_bot or not REPORT_ADMIN_ID:
        return False
    payload = {
        "type": "INCOME_RECORD",
        "bot": f"@{BOT_USERNAME}",
        "customer": customer_name,
        "item": item_label,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M"),
        "money_text": amount_str,
        "money": money_num
    }
    try:
        report_bot.send_message(REPORT_ADMIN_ID, json.dumps(payload, ensure_ascii=False))
        return True
    except Exception as e:
        print(f"Report bot send error: {e}")
        return False

# ----------------------------------------------------
# ၄။ UI Helpers & Mini App Button Builder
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
    if not seen:
        seen = ["KPay", "Wave"]
    return seen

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
        p_type = html.escape(p.get("type", "Payment"))
        p_num = html.escape(p.get("number", ""))
        p_name = html.escape(p.get("name", ""))
        lines.append(f"📱 <b>{p_type}</b> – <code>{p_num}</code> ({p_name})")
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
        label = pkg.get("label", f"{k} Movies")
        price = pkg.get("price", "")
        markup.add(InlineKeyboardButton(f"🎥 {label} – {price}", callback_data=f"pkg_{k}"))
    markup.add(InlineKeyboardButton("♻️ သက်တမ်းတိုး / Upgrade (10->20 / 10->30)", callback_data="menu_upgrade"))
    return markup

def get_admin_slip_buttons(user_id):
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("✅ Approve (ဝင်ငွေမှတ်မည်)", callback_data=f"app_ask_{user_id}"),
        InlineKeyboardButton("⚠️ Slip ပြန်ပို့ခိုင်းမည်", callback_data=f"reject_{user_id}")
    )
    return markup

def build_start_message(user):
    display_name = get_user_display(user)

    pkg_lines = []
    for k in get_sorted_pkg_keys():
        pkg = db_data["packages"][k]
        label = html.escape(pkg.get("label", f"{k} Movies"))
        price = html.escape(pkg.get("price", ""))
        extra = " <i>(အထူးကား 2,000 Ks)</i>" if k == "1" else ""
        pkg_lines.append(f"🎥 {label} – <b>{price}</b>{extra}")

    upg_lines = []
    for _, item in db_data.get("upgrades", {}).items():
        upg_lines.append(f"⚡ {html.escape(item['label'])} – <b>{html.escape(item['price'])}</b>")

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
    if reply_msg.forward_from:
        return reply_msg.forward_from.id
    text_to_search = reply_msg.text or reply_msg.caption or ""
    match = re.search(r"User ID:\s*(\d+)", text_to_search)
    return int(match.group(1)) if match else None

# ----------------------------------------------------
# ၅။ Channel Join Request Auto-DM + Admin Accept/Decline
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

    if ADMIN_ID:
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            InlineKeyboardButton("✅ Accept (လက်ခံမည်)", callback_data=f"jr_acc_{chat.id}_{user.id}"),
            InlineKeyboardButton("❌ Decline (ငြင်းမည်)", callback_data=f"jr_dec_{chat.id}_{user.id}")
        )
        try:
            bot.send_message(
                ADMIN_ID,
                f"🚪 <b>Channel Join Request အသစ်!</b> (@{BOT_USERNAME})\n\n"
                f"📢 Channel: <b>{channel_title}</b>\n"
                f"👤 Customer: {display_name}\n"
                f"🆔 User ID: <code>{user.id}</code>",
                parse_mode="HTML",
                reply_markup=markup
            )
        except Exception as e:
            print(f"Admin notify error: {e}")

# ----------------------------------------------------
# ၆။ Admin Commands
# ----------------------------------------------------
@bot.message_handler(commands=['admin'])
def set_admin(message):
    global ADMIN_ID
    ADMIN_ID = str(message.chat.id)
    db_status = "✅ ချိတ်ဆက်ပြီး" if DB_CHANNEL_ID else "⚠️ DB_CHANNEL_ID မထည့်ရသေးပါ"
    rep_status = "✅ ချိတ်ဆက်ပြီး" if report_bot else "⚠️ REPORT_BOT_TOKEN မထည့်ရသေးပါ"
    webapp_url = os.environ.get("WEBAPP_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "မရှိသေးပါ"
    bot.reply_to(
        message,
        f"✅ <b>Admin အဖြစ် သတ်မှတ်ပြီးပါပြီ!</b> (@{BOT_USERNAME})\n"
        f"🆔 Admin ID: <code>{ADMIN_ID}</code>\n"
        f"🗄 DB Channel: {db_status}\n"
        f"📊 Report Bot: {rep_status}\n"
        f"🌐 Mini App URL: {html.escape(webapp_url)}\n\n"
        f"⚙️ <b>Admin Commands -</b>\n"
        f"• <code>/addpay Wave | 09xxxxxxxxx | Min Zayar Oo</code> / <code>/delpay 1</code>\n"
        f"• <code>/addlink 10 Channel 1 | https://t.me/+xxxxx</code> / <code>/dellink 10 1</code>\n"
        f"• <code>/setprice 10 5,000 Ks</code> / <code>/delpkg 30</code>\n"
        f"• <code>/setupg 10to20 2,000 Ks</code>\n"
        f"• <code>/addupgadmin @username</code> / <code>/delupgadmin 1</code>\n"
        f"• /settings | /sync",
        parse_mode="HTML",
        disable_web_page_preview=True
    )

@bot.message_handler(commands=['sync'])
def sync_db_cmd(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        return
    load_db()
    bot.reply_to(message, "🔄 Database မှ Data အသစ်များကို Sync လုပ်ပြီးပါပြီ!")

@bot.message_handler(commands=['addupgadmin'])
def add_upgrade_admin(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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
        bot.reply_to(message, f"👤 သက်တမ်းတိုး Admin အကောင့် <b>{html.escape(acc)}</b> ကို ထည့်ပြီးပါပြီ!", parse_mode="HTML")
    else:
        bot.reply_to(message, f"ℹ️ <b>{html.escape(acc)}</b> က ရှိပြီးသားပါ။", parse_mode="HTML")

@bot.message_handler(commands=['delupgadmin'])
def del_upgrade_admin(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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

@bot.message_handler(commands=['addpay'])
def add_payment(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        return
    parts = [x.strip() for x in message.text[7:].strip().split("|")]
    if len(parts) < 3 or not parts[0] or not parts[1]:
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addpay Wave | 09764199664 | Min Zayar Oo</code>", parse_mode="HTML")
        return
    load_db()
    db_data.setdefault("payments", []).append({"type": parts[0], "number": parts[1], "name": parts[2]})
    save_db()
    bot.reply_to(message, f"💳 <b>{html.escape(parts[0])}</b> – <code>{html.escape(parts[1])}</code> ထည့်ပြီးပါပြီ!", parse_mode="HTML")

@bot.message_handler(commands=['delpay'])
def delete_payment(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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

@bot.message_handler(commands=['setprice'])
def set_price(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "⚠️ ဥပမာ - <code>/addlink 10 Channel 1 | https://t.me/+xxxxx</code>", parse_mode="HTML")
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

@bot.message_handler(commands=['dellink'])
def delete_package_link(message):
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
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
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        return
    load_db()
    pay_lines = [f"  {i}. <b>{html.escape(p['type'])}</b> – <code>{html.escape(p['number'])}</code> ({html.escape(p['name'])})" for i, p in enumerate(db_data.get("payments", []), 1)]
    pkg_lines = []
    for k in get_sorted_pkg_keys():
        pkg = db_data["packages"][k]
        l_strs = [f"  {i}. 🔗 {item['url']}" for i, item in enumerate(pkg.get("links", []), 1)]
        pkg_lines.append(f"• <b>{pkg.get('label')}:</b> {pkg.get('price')}\n" + ("\n".join(l_strs) if l_strs else "  Link မရှိပါ"))
    upg_lines = [f"• <code>{k}</code> ({v['label']}): <b>{v['price']}</b>" for k, v in db_data.get("upgrades", {}).items()]
    adm_lines = [f"  {i}. {html.escape(str(a))}" for i, a in enumerate(db_data.get("upgrade_admins", []), 1)]
    bot.reply_to(
        message,
        f"⚙️ <b>Settings (@{BOT_USERNAME})</b>\n\n"
        f"💳 <b>ငွေလွှဲအကောင့်များ:</b>\n" + ("\n".join(pay_lines) or "  မရှိပါ") + "\n\n"
        f"🎬 <b>Packages:</b>\n" + "\n\n".join(pkg_lines) + "\n\n"
        f"♻️ <b>သက်တမ်းတိုး / Upgrades:</b>\n" + "\n".join(upg_lines) + "\n\n"
        f"👤 <b>သက်တမ်းတိုး Admin အကောင့်များ:</b>\n" + ("\n".join(adm_lines) or "  မရှိပါ"),
        parse_mode="HTML",
        disable_web_page_preview=True
    )

# ----------------------------------------------------
# ၇။ Callback Handlers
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

    if ADMIN_ID and str(call.message.chat.id) != str(ADMIN_ID):
        return

    if data.startswith("jr_acc_"):
        parts = data.split("_")
        chat_id, target_id = int(parts[2]), int(parts[3])
        try:
            bot.approve_chat_join_request(chat_id, target_id)
            try:
                bot.send_message(target_id, "🎉 <b>ဂုဏ်ယူပါတယ်ခင်ဗျာ!</b>\n\n✅ VIP Channel Join Request ကို Admin မှ လက်ခံ (Accept) ပေးလိုက်ပါပြီ။ ဝင်ရောက်ကြည့်ရှုနိုင်ပါပြီဗျ 🙏", parse_mode="HTML")
            except Exception:
                pass
            bot.answer_callback_query(call.id, "✅ Channel ထဲ လက်ခံပြီးပါပြီ!")
            bot.edit_message_text(call.message.text + "\n\n✅ [Channel ထဲ Accept လုပ်ပြီးပါပြီ]", chat_id=call.message.chat.id, message_id=call.message.message_id)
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
            bot.edit_message_text(call.message.text + "\n\n❌ [Decline လုပ်ပြီးပါပြီ]", chat_id=call.message.chat.id, message_id=call.message.message_id)
        except Exception as e:
            bot.answer_callback_query(call.id, f"Decline မရပါ: {e}", show_alert=True)
        return

    if data.startswith("app_ask_"):
        target_id = int(data.split("_")[2])
        bot.answer_callback_query(call.id)
        pending_approvals[str(call.message.chat.id)] = {"target_id": target_id}
        bot.send_message(
            call.message.chat.id,
            f"✅ <b>Customer ID:</b> <code>{target_id}</code> အတွက် ဝင်ငွေမှတ်တမ်း ထည့်ရန်—\n\n"
            f"<code>အမျိုးအစား/ဇာတ်ကား | ငွေပမာဏ</code> ပုံစံဖြင့် ရိုက်ပို့ပါ—\n"
            f"• <code>1 Movie - ကားနာမည် | 1000</code>\n"
            f"• <code>10 Movies | 5000</code>\n"
            f"• <code>10 to 20 | 2000</code>\n"
            f"• <code>10 to 30 | 4000</code>",
            parse_mode="HTML"
        )
        return

    elif data.startswith("reject_"):
        target_id = int(data.split("_")[1])
        try:
            bot.send_message(
                target_id,
                "⚠️ <b>Admin မှ အကြောင်းကြားစာ</b>\n\nလူကြီးမင်း ပေးပို့ထားသော Payment Slip ပုံမရှင်းလင်းပါသဖြင့် <b>ငွေလွှဲပြေစာ (Payment Slip)</b> ကို ပြန်လည်ပေးပို့ပေးပါခင်ဗျာ 🙏",
                parse_mode="HTML"
            )
            bot.answer_callback_query(call.id, "⚠️ ပြေစာပြန်ပို့ခိုင်းသည့်စာ ပို့ပြီးပါပြီ!")
            bot.edit_message_caption(call.message.caption + "\n\n⚠️ [Slip ပြန်ပို့ခိုင်းပြီးပါပြီ]", chat_id=call.message.chat.id, message_id=call.message.message_id)
        except Exception:
            try:
                bot.edit_message_text(call.message.text + "\n\n⚠️ [Slip ပြန်ပို့ခိုင်းပြီးပါပြီ]", chat_id=call.message.chat.id, message_id=call.message.message_id)
            except Exception:
                pass

# ----------------------------------------------------
# ၈။ /start နှင့် Direct Photo Fallback
# ----------------------------------------------------
@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    user = message.from_user
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        bot.send_message(ADMIN_ID, f"🔔 <b>Customer အသစ် (@{BOT_USERNAME})</b>\n👤 အမည်: {get_user_display(user)}\n🆔 User ID: <code>{user.id}</code>", parse_mode="HTML")
    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

@bot.message_handler(content_types=['photo', 'document'])
def handle_media(message):
    user = message.from_user
    if ADMIN_ID and str(message.chat.id) == str(ADMIN_ID):
        return
    display_name = get_user_display(user)
    raw_name = get_raw_name(user)
    caption = html.escape(message.caption or "မှတ်ချက်မပါပါ")

    load_db()
    slip_hash = compute_media_hash(message)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    used_slips = db_data.setdefault("used_slips", {})
    prev_record = used_slips.get(slip_hash) if slip_hash else None

    if prev_record:
        if ADMIN_ID:
            warn_text = (
                f"🚨 <b>DUPLICATE SLIP (ပြေစာထပ်နေပါသည်)!</b> (@{BOT_USERNAME})\n\n"
                f"👤 လက်ရှိပို့သူ: {display_name} (ID: <code>{user.id}</code>)\n"
                f"📌 ယခင်မှတ်တမ်း: {html.escape(str(prev_record))}\n"
                f"📝 Caption: {caption}"
            )
            bot.forward_message(ADMIN_ID, message.chat.id, message.message_id)
            bot.send_message(ADMIN_ID, warn_text, parse_mode="HTML", reply_markup=get_admin_slip_buttons(user.id))
        bot.reply_to(message, "⚠️ <b>သတိပေးချက်</b>\n\nဤငွေလွှဲပြေစာကို ယခင်က အသုံးပြုပြီးသား ဖြစ်နေပါသည်။", parse_mode="HTML", reply_markup=get_main_buttons())
        return

    if slip_hash:
        used_slips[slip_hash] = f"{raw_name} ({now_str})"
        save_db()

    if ADMIN_ID:
        info_text = f"🧾 <b>Payment Slip (Direct)</b> (@{BOT_USERNAME})\n👤 {display_name}\n🆔 User ID: <code>{user.id}</code>\n🕒 {now_str}\n📝 {caption}"
        bot.forward_message(ADMIN_ID, message.chat.id, message.message_id)
        bot.send_message(ADMIN_ID, info_text, parse_mode="HTML", reply_markup=get_admin_slip_buttons(user.id))

    bot.reply_to(message, f"✅ ကျေးဇူးတင်ပါတယ် <b>{display_name}</b> — ပြေစာကို Admin ထံ ပေးပို့ပြီးပါပြီ။", parse_mode="HTML", reply_markup=get_main_buttons())

# ----------------------------------------------------
# ၉။ Admin Approve Entry + Reply + Customer Menu
# ----------------------------------------------------
@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user = message.from_user
    admin_key = str(message.chat.id)

    if ADMIN_ID and admin_key == str(ADMIN_ID):
        if admin_key in pending_approvals and not message.text.startswith("/"):
            target_id = pending_approvals.pop(admin_key)["target_id"]
            parts = [x.strip() for x in message.text.split("|", 1)]
            item_label = parts[0] if parts and parts[0] else "VIP Package"
            money_num = parse_money_amount(parts[1] if len(parts) > 1 else message.text)
            money_str = f"{money_num:,} Ks"

            try:
                bot.send_message(
                    target_id,
                    f"🎉 <b>ဂုဏ်ယူပါတယ်ခင်ဗျာ!</b>\n\n"
                    f"✅ လူကြီးမင်း၏ Payment Slip ကို Admin မှ အတည်ပြုပြီးပါပြီ (<b>{html.escape(item_label)}</b>)။\n"
                    f"📢 သက်ဆိုင်ရာ Channel Link တွင် Join Request နှိပ်ထားပေးပါဗျ 🙏",
                    parse_mode="HTML"
                )
            except Exception:
                pass

            cust_name = f"User_{target_id}"
            try:
                chat_info = bot.get_chat(target_id)
                cust_name = f"{chat_info.first_name or ''} {chat_info.last_name or ''}".strip() or (f"@{chat_info.username}" if chat_info.username else cust_name)
            except Exception:
                pass

            sent_rep = send_income_to_report_bot(cust_name, item_label, money_str, money_num)
            rep_note = "📊 @translatemoviesken_bot ဝင်ငွေစာရင်းထဲ ပို့ပြီးပါပြီ!" if sent_rep else "⚠️ REPORT_BOT_TOKEN စစ်ဆေးပါ"
            bot.reply_to(
                message,
                f"✅ <b>Approve ပြီးပါပြီ!</b>\n👤 Customer: <b>{html.escape(cust_name)}</b>\n🎬 Item: <b>{html.escape(item_label)}</b>\n💰 Money: <b>{money_str}</b>\n{rep_note}",
                parse_mode="HTML"
            )
            return

        if message.reply_to_message:
            target_id = extract_target_user_id(message.reply_to_message)
            if target_id:
                try:
                    bot.send_message(target_id, f"📩 <b>Admin မှ စာ -</b>\n\n{html.escape(message.text)}", parse_mode="HTML")
                    bot.reply_to(message, "✅ Customer ဆီ စာပို့ပြီးပါပြီ။")
                    return
                except Exception as e:
                    bot.reply_to(message, f"❌ ပို့မရပါ: {e}")
                    return

    if ADMIN_ID and admin_key != str(ADMIN_ID):
        bot.send_message(
            ADMIN_ID,
            f"💬 <b>Customer စာအသစ်</b> (@{BOT_USERNAME})\n👤 {get_user_display(user)}\n🆔 <code>{user.id}</code>\n✉️ {html.escape(message.text)}",
            parse_mode="HTML"
        )

    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

# ----------------------------------------------------
# ၁၀။ Bot Start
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
            bot.polling(non_stop=True, interval=1, timeout=20, allowed_updates=["message", "callback_query", "chat_join_request"])
        except Exception as e:
            print(f"Polling error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=background_tasks, daemon=True).start()
    start_bot_polling()
