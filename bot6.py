import os
import io
import re
import json
import time
import html
import uuid
import base64
import hashlib
import threading
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests
from flask import Flask, request, jsonify, render_template_string
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = os.environ.get("ADMIN_ID")
DB_CHANNEL_ID = os.environ.get("DB_CHANNEL_ID")          # Private DB Channel ID (-100xxxxxxxxxx)
GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
GEMINI_MODEL = (os.environ.get("GEMINI_MODEL") or "").strip()
REPORT_URL = (os.environ.get("REPORT_URL") or "").strip().rstrip("/")  # @translatemoviesken_bot Render URL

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
pending_approvals = {}  # { admin_id_str: {"target_id": int, "prompt_msg_id": int, "pay_type": str, "ctx": str} }
slip_cache = {}         # { short_id: {"target_id": int, "ctx": str, "pay_type": str, "amount": int, "txn": str, "cust_name": str} }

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
    "used_slips": {},
    "used_txns": {}
}

def now_mm():
    return datetime.now(MM_TZ)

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
      submitBtn.textContent = "⏳ စစ်ဆေးပြီး ပေးပို့နေပါသည်...";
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
# ၂။ Gemini API ဖြင့် Slip ပုံထဲမှ ငွေပမာဏနှင့် Transaction No. ဖတ်ခြင်း
# ----------------------------------------------------
def analyze_slip_with_gemini(image_bytes, mime_type="image/jpeg"):
    if not GEMINI_API_KEY:
        return None
    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    prompt = (
        "Analyze this Myanmar mobile payment slip screenshot (KPay, WavePay, CB Pay, AYA Pay, etc.). "
        "Return ONLY valid JSON with these exact keys:\n"
        '{"amount": 0, "transaction_no": "", "pay_type": "", "date_time": "", "receiver": ""}\n'
        "Rules:\n"
        "- amount: positive integer in MMK (Kyats) only, without commas or currency symbols (e.g. 5000). Use 0 if unreadable.\n"
        "- transaction_no: exact transaction ID/reference number string without spaces. Empty string if not found.\n"
        "- pay_type: e.g. KPay, WavePay, etc.\n"
        "- date_time: transfer date and time shown on slip.\n"
        "- receiver: recipient name and/or phone number shown on slip."
    )
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type or "image/jpeg", "data": b64_img}}
            ]
        }],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }

    candidates = []
    if GEMINI_MODEL:
        candidates.append(GEMINI_MODEL)
    for m in ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-flash-latest"]:
        if m not in candidates:
            candidates.append(m)

    for model_name in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
        try:
            resp = requests.post(url, json=payload, timeout=25)
            if resp.status_code == 200:
                body = resp.json()
                text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
                parsed = json.loads(text)
                amt = parse_money_amount(parsed.get("amount", 0))
                txn = re.sub(r"\s+", "", str(parsed.get("transaction_no") or "")).strip()
                return {
                    "amount": amt,
                    "transaction_no": txn,
                    "pay_type": str(parsed.get("pay_type") or "").strip(),
                    "date_time": str(parsed.get("date_time") or "").strip(),
                    "receiver": str(parsed.get("receiver") or "").strip(),
                    "model": model_name
                }
            elif resp.status_code in (404, 400):
                print(f"Gemini model {model_name} unavailable ({resp.status_code}), trying next...")
                continue
            else:
                print(f"Gemini API error ({model_name}): {resp.status_code} {resp.text[:200]}")
        except Exception as e:
            print(f"Gemini request error ({model_name}): {e}")
    return None

# ----------------------------------------------------
# ၃။ Report Bot (@translatemoviesken_bot) ဆီ HTTP API ဖြင့် ပို့ခြင်း
# ----------------------------------------------------
def post_to_report_bot(endpoint, payload):
    if not REPORT_URL:
        return False
    url = f"{REPORT_URL}{endpoint}"
    payload["admin_id"] = str(ADMIN_ID or "")
    for attempt in range(2):
        try:
            r = requests.post(url, json=payload, timeout=25)
            if r.status_code == 200 and r.json().get("ok"):
                return True
            print(f"Report API error ({endpoint}): {r.status_code} {r.text[:200]}")
        except Exception as e:
            print(f"Report API request error (try {attempt+1}): {e}")
            time.sleep(2)
    return False

def send_income_to_report_bot(customer_name, item_label, pay_type, money_num, txn_no=""):
    dt = now_mm()
    payload = {
        "bot": f"@{BOT_USERNAME}",
        "customer": customer_name,
        "item": item_label,
        "pay_type": pay_type or "KPay",
        "txn_no": txn_no or "",
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M"),
        "money": int(money_num)
    }
    return post_to_report_bot("/api/add_income", payload)

def send_accept_to_report_bot(channel_id, channel_title, user_id, customer_name):
    dt = now_mm()
    payload = {
        "bot": f"@{BOT_USERNAME}",
        "channel_id": str(channel_id),
        "channel": channel_title or "VIP Channel",
        "user_id": str(user_id),
        "customer": customer_name,
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M")
    }
    threading.Thread(target=post_to_report_bot, args=("/api/add_accept", payload), daemon=True).start()

# ----------------------------------------------------
# ၄။ Slip Processing (Mini App + Direct Photo နှစ်မျိုးလုံးအတွက်)
# ----------------------------------------------------
def process_payment_slip(uid, display_name, raw_name, file_bytes, filename, mime_type, ctx_label, chosen_pay, note, source_label):
    load_db()
    slip_hash = hashlib.sha256(file_bytes).hexdigest()[:16]
    now_str = now_mm().strftime("%Y-%m-%d %H:%M")

    # Gemini API ဖြင့် ပုံထဲက အချက်အလက် ဖတ်ခြင်း
    ai_info = analyze_slip_with_gemini(file_bytes, mime_type)
    ai_amount = ai_info["amount"] if ai_info else 0
    ai_txn = ai_info["transaction_no"] if ai_info else ""
    ai_pay = (ai_info["pay_type"] if (ai_info and ai_info["pay_type"]) else chosen_pay) or "KPay"
    ai_time = ai_info["date_time"] if ai_info else ""
    ai_receiver = ai_info["receiver"] if ai_info else ""

    used_slips = db_data.setdefault("used_slips", {})
    used_txns = db_data.setdefault("used_txns", {})

    prev_by_hash = used_slips.get(slip_hash)
    prev_by_txn = used_txns.get(ai_txn) if (ai_txn and len(ai_txn) >= 6) else None
    prev_record = prev_by_txn or prev_by_hash
    is_duplicate = bool(prev_record)
    dup_reason = "Transaction No. ထပ်နေသည်" if prev_by_txn else ("ပြေစာပုံ ထပ်နေသည်" if prev_by_hash else "")

    if not is_duplicate:
        used_slips[slip_hash] = f"{raw_name} ({now_str})"
        if ai_txn and len(ai_txn) >= 6:
            used_txns[ai_txn] = f"{raw_name} ({now_str})"
        save_db()

    # 1-Click Approve အတွက် Cache သိမ်းခြင်း
    short_id = uuid.uuid4().hex[:8]
    final_item = f"{ctx_label} - {note}" if note else ctx_label
    slip_cache[short_id] = {
        "target_id": uid,
        "ctx": final_item,
        "pay_type": ai_pay,
        "amount": ai_amount,
        "txn": ai_txn,
        "cust_name": raw_name
    }
    if len(slip_cache) > 200:
        for old_k in list(slip_cache.keys())[:-200]:
            del slip_cache[old_k]

    safe_note = html.escape(note) if note else "မှတ်ချက်မပါပါ"
    ai_lines = []
    if ai_info:
        ai_lines.append(f"🤖 <b>AI ဖတ်ချက်:</b>")
        ai_lines.append(f"• 💰 ငွေပမာဏ: <b>{ai_amount:,} Ks</b>" if ai_amount > 0 else "• 💰 ငွေပမာဏ: <i>ဖတ်မရပါ</i>")
        if ai_txn:
            ai_lines.append(f"• 🔢 Txn No: <code>{html.escape(ai_txn)}</code>")
        if ai_time:
            ai_lines.append(f"• 🕒 Slip အချိန်: {html.escape(ai_time)}")
        if ai_receiver:
            ai_lines.append(f"• 👤 လက်ခံသူ: {html.escape(ai_receiver)}")
    else:
        ai_lines.append("🤖 <b>AI ဖတ်ချက်:</b> <i>မဖတ်နိုင်ပါ (GEMINI_API_KEY စစ်ပါ)</i>")
    ai_block = "\n".join(ai_lines)

    if ADMIN_ID:
        photo_io = io.BytesIO(file_bytes)
        photo_io.name = filename or "slip.jpg"
        if is_duplicate:
            caption_text = (
                f"🚨 <b>DUPLICATE SLIP ({html.escape(dup_reason)})!</b> (@{BOT_USERNAME})\n\n"
                f"👤 လက်ရှိပို့သူ: {display_name}\n"
                f"🆔 User ID: <code>{uid}</code>\n"
                f"📌 ယခင်မှတ်တမ်း: {html.escape(str(prev_record))}\n"
                f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
                f"💳 Pay: <b>{html.escape(ai_pay)}</b>\n"
                f"📝 မှတ်ချက်: {safe_note}\n\n"
                f"{ai_block}"
            )
        else:
            caption_text = (
                f"🧾 <b>Payment Slip အသစ်! ({html.escape(source_label)})</b> (@{BOT_USERNAME})\n"
                f"👤 ပေးပို့သူ: {display_name}\n"
                f"🆔 User ID: <code>{uid}</code>\n"
                f"🎬 အမျိုးအစား: <b>{html.escape(ctx_label)}</b>\n"
                f"💳 Pay: <b>{html.escape(ai_pay)}</b>\n"
                f"🕒 အချိန်: {now_str}\n"
                f"📝 မှတ်ချက်: {safe_note}\n\n"
                f"{ai_block}"
            )
        try:
            bot.send_photo(
                ADMIN_ID,
                photo_io,
                caption=caption_text[:1020],
                parse_mode="HTML",
                reply_markup=get_admin_slip_buttons(short_id, uid, ai_amount)
            )
        except Exception as e:
            print(f"Admin send_photo error: {e}")

    return is_duplicate, ai_pay

# ----------------------------------------------------
# ၅။ Flask Routes (Mini App & Upload API)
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

    mime_type = file.mimetype or "image/jpeg"
    is_duplicate, ai_pay = process_payment_slip(
        uid, display_name, raw_name, file_bytes, file.filename or "slip.jpg",
        mime_type, ctx_label, pay_type, note, "Mini App"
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
                    f"✅ <b>{html.escape(ctx_label)} ({html.escape(ai_pay)})</b> အတွက် ငွေလွှဲပြေစာပုံကို Admin ထံ ပေးပို့ပြီးပါပြီ။ ခေတ္တစောင့်ဆိုင်းပေးပါဗျ။",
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
# ၆။ Private Channel Database (Document + Text Backward Compatible)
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
                    if isinstance(loaded.get("used_slips"), dict):
                        db_data["used_slips"] = loaded["used_slips"]
                    if isinstance(loaded.get("used_txns"), dict):
                        db_data["used_txns"] = loaded["used_txns"]
        except Exception as e:
            print(f"DB Load error: {e}")

def save_db():
    global db_message_id
    if not DB_CHANNEL_ID:
        return False
    with db_lock:
        for key in ("used_slips", "used_txns"):
            d = db_data.setdefault(key, {})
            if len(d) > 2000:
                for old_k in list(d.keys())[:-2000]:
                    del d[old_k]

        json_bytes = json.dumps(db_data, ensure_ascii=False, indent=2).encode("utf-8")
        bio = io.BytesIO(json_bytes)
        bio.name = "vip_db.json"
        old_id = db_message_id
        try:
            msg = bot.send_document(DB_CHANNEL_ID, bio, caption=f"VIP DB Backup ({now_mm().strftime('%Y-%m-%d %H:%M')})")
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

def parse_money_amount(text):
    if text is None:
        return 0
    cleaned = re.sub(r"[^\d]", "", str(text))
    return int(cleaned) if cleaned else 0

# ----------------------------------------------------
# ၇။ UI Helpers & Buttons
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

def get_admin_slip_buttons(short_id, user_id, ai_amount=0):
    markup = InlineKeyboardMarkup(row_width=1)
    if ai_amount and ai_amount > 0:
        markup.add(InlineKeyboardButton(f"✅ Approve ({ai_amount:,} Ks မှတ်မည်)", callback_data=f"qapp_{short_id}"))
    markup.add(InlineKeyboardButton("✏️ ပြင်ပြီး Approve မည် (Item | Amount)", callback_data=f"mapp_{short_id}_{user_id}"))
    markup.add(InlineKeyboardButton("⚠️ Slip ပြန်ပို့ခိုင်းမည်", callback_data=f"reject_{user_id}"))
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
    # 🆔 123456, User ID: 123456, ID: 123456 အကုန်ဖမ်းမိအောင် စစ်ခြင်း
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
        bot.reply_to(message, f"✅ Customer (<code>{target_id}</code>) ဆီ ပြန်ပို့ပြီးပါပြီ။", parse_mode="HTML")
    except Exception as e:
        bot.reply_to(message, f"❌ Customer ဆီ ပို့မရပါ: {e}")

# ----------------------------------------------------
# ၈။ Channel Join Request & Manual Accept Tracking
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

@bot.chat_member_handler()
def handle_chat_member_update(update):
    # Channel ထဲမှာ ကိုယ်တိုင်ဝင် Accept လုပ်လိုက်ရင်လည်း Auto စာရင်းမှတ်ပေးမည်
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
# ၉။ Admin Commands
# ----------------------------------------------------
@bot.message_handler(commands=['admin'])
def set_admin(message):
    global ADMIN_ID
    ADMIN_ID = str(message.chat.id)
    db_status = "✅ ချိတ်ဆက်ပြီး" if DB_CHANNEL_ID else "⚠️ DB_CHANNEL_ID မထည့်ရသေးပါ"
    rep_status = f"✅ {REPORT_URL}" if REPORT_URL else "⚠️ REPORT_URL မထည့်ရသေးပါ"
    ai_status = "✅ ချိတ်ဆက်ပြီး" if GEMINI_API_KEY else "⚠️ GEMINI_API_KEY မထည့်ရသေးပါ"
    webapp_url = os.environ.get("WEBAPP_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "မရှိသေးပါ"
    bot.reply_to(
        message,
        f"✅ <b>Admin အဖြစ် သတ်မှတ်ပြီးပါပြီ!</b> (@{BOT_USERNAME})\n"
        f"🆔 Admin ID: <code>{ADMIN_ID}</code>\n"
        f"🗄 DB Channel: {db_status}\n"
        f"🤖 Gemini OCR: {ai_status}\n"
        f"📊 Report API: {html.escape(rep_status)}\n"
        f"🌐 Mini App: {html.escape(webapp_url)}\n\n"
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
# ၁၀။ Callback Handlers
# ----------------------------------------------------
def finalize_approval(admin_chat_id, target_id, item_label, pay_type, money_num, txn_no="", cust_name=None, source_msg=None):
    if not cust_name:
        cust_name = f"User_{target_id}"
        try:
            chat_info = bot.get_chat(target_id)
            cust_name = f"{chat_info.first_name or ''} {chat_info.last_name or ''}".strip() or (f"@{chat_info.username}" if chat_info.username else cust_name)
        except Exception:
            pass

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

    sent_rep = send_income_to_report_bot(cust_name, item_label, pay_type, money_num, txn_no)
    rep_note = "📊 @translatemoviesken_bot ဝင်ငွေစာရင်းထဲ ပို့ပြီးပါပြီ!" if sent_rep else "⚠️ REPORT_URL စစ်ဆေးပါ (စာရင်းမရောက်သေးပါ)"

    if source_msg:
        append_status_to_msg(source_msg, f"✅ [Approved: {item_label} | {money_num:,} Ks]")

    bot.send_message(
        admin_chat_id,
        f"✅ <b>Approve ပြီးပါပြီ!</b>\n"
        f"👤 Customer: <b>{html.escape(cust_name)}</b>\n"
        f"🎬 Item: <b>{html.escape(item_label)}</b>\n"
        f"💳 Pay: <b>{html.escape(pay_type)}</b>\n"
        f"💰 Money: <b>{money_num:,} Ks</b>\n"
        f"{rep_note}",
        parse_mode="HTML"
    )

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

    # Admin-only callbacks
    if ADMIN_ID and str(call.message.chat.id) != str(ADMIN_ID):
        return

    if data == "cancel_app":
        pending_approvals.pop(str(call.message.chat.id), None)
        bot.answer_callback_query(call.id, "ပယ်ဖျက်ပြီးပါပြီ")
        append_status_to_msg(call.message, "❌ [ပယ်ဖျက်ပြီး]")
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
            bot.answer_callback_query(call.id, "✅ Channel ထဲ လက်ခံပြီး စာရင်းမှတ်ပြီးပါပြီ!")
            append_status_to_msg(call.message, "✅ [Channel ထဲ Accept လုပ်ပြီး စာရင်းမှတ်ပြီး]")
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

    # 1-Click AI Approve
    if data.startswith("qapp_"):
        short_id = data.split("_", 1)[1]
        info = slip_cache.pop(short_id, None)
        if not info:
            bot.answer_callback_query(call.id, "⚠️ Bot Restart ဖြစ်သွား၍ ✏️ ပြင်ပြီး Approve ကို နှိပ်ပေးပါ။", show_alert=True)
            return
        bot.answer_callback_query(call.id, "✅ Approve လုပ်နေပါသည်...")
        finalize_approval(
            call.message.chat.id,
            info["target_id"],
            info["ctx"],
            info["pay_type"],
            info["amount"],
            info["txn"],
            info["cust_name"],
            source_msg=call.message
        )
        return

    # Manual Approve
    if data.startswith("mapp_"):
        parts = data.split("_")
        short_id = parts[1]
        target_id = int(parts[2])
        info = slip_cache.get(short_id, {})
        bot.answer_callback_query(call.id)
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("❌ ပယ်ဖျက်ရန်", callback_data="cancel_app"))
        pmsg = bot.send_message(
            call.message.chat.id,
            f"✏️ <b>Approve ငွေပမာဏ ထည့်ရန်</b> (Customer: <code>{target_id}</code>)\n\n"
            f"<code>အမျိုးအစား/ဇာတ်ကား | ငွေပမာဏ</code> ပုံစံဖြင့် ရိုက်ပို့ပါ—\n"
            f"• <code>1 Movie - ကားနာမည် | 1000</code>\n"
            f"• <code>10 Movies | 5000</code>\n"
            f"• <code>10 to 20 | 2000</code>\n"
            f"• <code>10 to 30 | 4000</code>",
            parse_mode="HTML",
            reply_markup=markup
        )
        pending_approvals[str(call.message.chat.id)] = {
            "target_id": target_id,
            "prompt_msg_id": pmsg.message_id,
            "pay_type": info.get("pay_type", "KPay"),
            "txn": info.get("txn", ""),
            "cust_name": info.get("cust_name"),
            "source_msg": call.message
        }
        return

    if data.startswith("reject_"):
        target_id = int(data.split("_")[1])
        try:
            bot.send_message(
                target_id,
                "⚠️ <b>Admin မှ အကြောင်းကြားစာ</b>\n\nလူကြီးမင်း ပေးပို့ထားသော Payment Slip ပုံမရှင်းလင်းပါသဖြင့် <b>ငွေလွှဲပြေစာ (Payment Slip)</b> ကို ပြန်လည်ပေးပို့ပေးပါခင်ဗျာ 🙏",
                parse_mode="HTML"
            )
            bot.answer_callback_query(call.id, "⚠️ ပြေစာပြန်ပို့ခိုင်းသည့်စာ ပို့ပြီးပါပြီ!")
            append_status_to_msg(call.message, "⚠️ [Slip ပြန်ပို့ခိုင်းပြီးပါပြီ]")
        except Exception as e:
            bot.answer_callback_query(call.id, f"ပို့မရပါ: {e}", show_alert=True)

# ----------------------------------------------------
# ၁၁။ /start နှင့် Media Handlers (Admin Reply + Customer Slip)
# ----------------------------------------------------
@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    user = message.from_user
    if ADMIN_ID and str(message.chat.id) != str(ADMIN_ID):
        bot.send_message(ADMIN_ID, f"🔔 <b>Customer အသစ် (@{BOT_USERNAME})</b>\n👤 အမည်: {get_user_display(user)}\n🆔 User ID: <code>{user.id}</code>", parse_mode="HTML")
    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

@bot.message_handler(content_types=['photo', 'document', 'video', 'voice', 'audio', 'sticker'])
def handle_media(message):
    user = message.from_user
    # Admin က Customer စာကို ပုံ/ဖိုင်/အသံဖြင့် Reply ပြန်ခြင်း
    if ADMIN_ID and str(message.chat.id) == str(ADMIN_ID):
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
    is_duplicate, ai_pay = process_payment_slip(
        user.id, display_name, raw_name, file_bytes, fname, mime,
        "Direct Upload", "KPay", message.caption or "", "Direct Chat"
    )

    if is_duplicate:
        bot.reply_to(message, "⚠️ <b>သတိပေးချက်</b>\n\nဤငွေလွှဲပြေစာကို ယခင်က အသုံးပြုပြီးသား ဖြစ်နေပါသည်။", parse_mode="HTML", reply_markup=get_main_buttons())
    else:
        bot.reply_to(message, f"✅ ကျေးဇူးတင်ပါတယ် <b>{display_name}</b> — ပြေစာ ({html.escape(ai_pay)}) ကို Admin ထံ ပေးပို့ပြီးပါပြီ။", parse_mode="HTML", reply_markup=get_main_buttons())

# ----------------------------------------------------
# ၁၂။ Text Handler (Admin Reply + Manual Approve + Customer Chat)
# ----------------------------------------------------
@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user = message.from_user
    admin_key = str(message.chat.id)

    if ADMIN_ID and admin_key == str(ADMIN_ID):
        # ၁။ Admin က Customer စာကို Swipe လုပ်ပြီး Reply ပြန်နေလျှင် ဦးစားပေး ပို့မည်
        if message.reply_to_message:
            pending = pending_approvals.get(admin_key)
            is_approve_prompt = pending and message.reply_to_message.message_id == pending.get("prompt_msg_id")
            if not is_approve_prompt:
                target_id = extract_target_user_id(message.reply_to_message)
                if target_id:
                    forward_admin_reply_to_customer(message, target_id)
                    return

        # ၂။ Manual Approve စောင့်နေလျှင် ဝင်ငွေမှတ်မည်
        if admin_key in pending_approvals and not (message.text or "").startswith("/"):
            p = pending_approvals.pop(admin_key)
            parts = [x.strip() for x in (message.text or "").split("|", 1)]
            item_label = parts[0] if parts and parts[0] else "VIP Package"
            money_num = parse_money_amount(parts[1] if len(parts) > 1 else message.text)
            finalize_approval(
                message.chat.id,
                p["target_id"],
                item_label,
                p.get("pay_type", "KPay"),
                money_num,
                p.get("txn", ""),
                p.get("cust_name"),
                source_msg=p.get("source_msg")
            )
            return
        return

    # Customer ဘက်မှ စာပို့လာလျှင် Admin ဆီ User ID အပြည့်အစုံဖြင့် ပို့မည်
    if ADMIN_ID and admin_key != str(ADMIN_ID):
        bot.send_message(
            ADMIN_ID,
            f"💬 <b>Customer စာအသစ်</b> (@{BOT_USERNAME})\n"
            f"👤 {get_user_display(user)}\n"
            f"🆔 User ID: <code>{user.id}</code>\n"
            f"✉️ {html.escape(message.text or '')}",
            parse_mode="HTML"
        )

    bot.reply_to(message, build_start_message(user), parse_mode="HTML", reply_markup=get_main_buttons(), disable_web_page_preview=True)

# ----------------------------------------------------
# ၁၃။ Bot Start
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
