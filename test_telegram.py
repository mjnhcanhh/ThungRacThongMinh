"""
Script kiểm tra kết nối Telegram Bot cho thiết bị BIN_01
Bot: @Mjnhhcanhh_bot
"""

import time
import requests

TOKEN = "8910054495:AAFGSaQ-AywdEmmobO7hpI6ywpohNGW3xtM"

print("=" * 60)
print("  KIỂM TRA KẾT NỐI TELEGRAM BOT - @Mjnhhcanhh_bot")
print("=" * 60)

# 1. Kiểm tra thông tin Bot
res = requests.get(f"https://api.telegram.org/bot{TOKEN}/getMe").json()
if not res.get("ok"):
    print("❌ Token không hợp lệ:", res)
    exit(1)

bot_info = res["result"]
print(f"✅ Bot Name: {bot_info['first_name']} (@{bot_info['username']})")

# 2. Dò tìm Chat ID
print("\n👉 Đang dò tìm Chat ID...")
chat_id = None
user_name = None

for attempt in range(1, 10):
    updates = requests.get(f"https://api.telegram.org/bot{TOKEN}/getUpdates").json()
    if updates.get("ok") and updates.get("result"):
        for upd in reversed(updates["result"]):
            if "message" in upd and "chat" in upd["message"]:
                chat_id = upd["message"]["chat"]["id"]
                user_name = upd["message"]["chat"].get("first_name", "User")
                break
        if chat_id:
            break
    print(f"   [Lần {attempt}] Chưa nhận được tin nhắn... Vui lòng mở Telegram, tìm bot @{bot_info['username']} và bấm '/start'!")
    time.sleep(3)

if not chat_id:
    print("\n⚠️ Chưa tìm thấy Chat ID. Vui lòng mở Telegram, tìm @Mjnhhcanhh_bot, bấm /start rồi chạy lại file này!")
    exit(0)

print(f"\n🎉 ĐÃ KẾT NỐI THÀNH CÔNG VỚI BẠN ({user_name})! Chat ID: {chat_id}")

# 3. Gửi tin nhắn thử nghiệm
msg = (
    "🎉 <b>KẾT NỐI THÀNH CÔNG!</b>\n"
    "━━━━━━━━━━━━━━━━━━━\n"
    "Bot <b>@Mjnhhcanhh_bot</b> đã được tích hợp thành công vào Hệ thống Thùng rác thông minh <b>BIN_01</b>.\n"
    "🔔 Bạn sẽ nhận được cảnh báo ngay lập tức khi thùng đạt trạng thái <b>FULL (>= 90%)</b> và các thông báo nghiệm thu thu gom."
)
send_res = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", json={
    "chat_id": chat_id,
    "text": msg,
    "parse_mode": "HTML"
}).json()

if send_res.get("ok"):
    print("✅ Đã gửi tin nhắn thông báo thử nghiệm vào Telegram của bạn! Hãy mở điện thoại kiểm tra nhé.")
else:
    print("❌ Lỗi gửi tin nhắn:", send_res)

