"""
Script kiểm tra và đồng bộ kết nối Telegram Bot cho thiết bị BIN_01
Bot: @Mjnhhcanhh_bot
"""

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8910054495:AAFGSaQ-AywdEmmobO7hpI6ywpohNGW3xtM")
ENV_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

print("=" * 65)
print("  KIỂM TRA & KẾT NỐI TELEGRAM BOT CẢNH BÁO - SMART BIN (BIN_01)")
print("=" * 65)

# 1. Kiểm tra thông tin Bot
try:
    res = requests.get(f"https://api.telegram.org/bot{TOKEN}/getMe", timeout=8).json()
    if not res.get("ok"):
        print("❌ Token không hợp lệ:", res)
        exit(1)
    bot_info = res["result"]
    print(f"✅ Bot Name: {bot_info['first_name']} (@{bot_info['username']})")
except Exception as e:
    print(f"❌ Không thể kết nối tới máy chủ Telegram API: {e}")
    exit(1)

# 2. Kiểm tra và tự động gỡ Webhook nếu đang bị chiếm dụng
try:
    wh_info = requests.get(f"https://api.telegram.org/bot{TOKEN}/getWebhookInfo", timeout=5).json()
    if wh_info.get("ok") and wh_info.get("result", {}).get("url"):
        old_url = wh_info['result']['url']
        print(f"⚠️ Phát hiện Webhook đang chiếm quyền ({old_url}) -> Đang tự động gỡ bỏ...")
        requests.post(f"https://api.telegram.org/bot{TOKEN}/deleteWebhook", timeout=5)
        print("✅ Đã giải phóng Webhook! Bot sẵn sàng nhận tin nhắn trực tiếp.")
except Exception:
    pass

# 3. Dò tìm Chat ID
chat_id = ENV_CHAT_ID if ENV_CHAT_ID else None
user_name = "Quản trị viên"

if not chat_id:
    print("\n👉 Đang dò tìm tin nhắn kích hoạt từ Telegram của bạn...")
    print("   Vui lòng mở ứng dụng Telegram trên điện thoại/máy tính:")
    print(f"   1. Tìm kiếm bot: @{bot_info['username']} (hoặc link: https://t.me/{bot_info['username']})")
    print("   2. Nhấn nút 'START' (hoặc gửi tin nhắn bất kỳ như: /start, hi, test)")
    print("-" * 65)

    for attempt in range(1, 15):
        try:
            updates = requests.get(f"https://api.telegram.org/bot{TOKEN}/getUpdates", timeout=5).json()
            if updates.get("ok") and updates.get("result"):
                for upd in reversed(updates["result"]):
                    if "message" in upd and "chat" in upd["message"]:
                        chat_id = str(upd["message"]["chat"]["id"])
                        user_name = upd["message"]["chat"].get("first_name", "User")
                        break
            if chat_id:
                break
        except Exception:
            pass

        print(f"   [Chờ {attempt * 2}s] Chưa thấy tin nhắn mới... Hãy vào @{bot_info['username']} bấm /start!")
        time.sleep(2)

if not chat_id:
    print("\n⚠️ Chưa tìm thấy Chat ID sau 30 giây!")
    print("👉 Hãy chắc chắn bạn đã vào Telegram tìm @Mjnhhcanhh_bot và bấm START.")
    print("👉 Sau đó chạy lại lệnh: python test_telegram.py")
    exit(0)

print(f"\n🎉 ĐÃ XÁC ĐỊNH CHAT ID THÀNH CÔNG: {chat_id} (Người dùng: {user_name})")

# 4. Tự động lưu Chat ID vào .env để ghi nhớ vĩnh viễn
for env_file in [".env", os.path.join("backend", ".env")]:
    if os.path.exists(env_file):
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                content = f.read()
            lines = content.splitlines()
            new_lines = []
            for line in lines:
                if line.startswith("TELEGRAM_CHAT_ID="):
                    new_lines.append(f"TELEGRAM_CHAT_ID={chat_id}")
                else:
                    new_lines.append(line)
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("\n".join(new_lines) + "\n")
            print(f"💾 Đã lưu TELEGRAM_CHAT_ID vào {env_file}")
        except Exception as e:
            print(f"Không thể lưu {env_file}: {e}")

# 5. Gửi tin nhắn kiểm thử trực tiếp vào Telegram
msg = (
    "🎉 <b>KẾT NỐI TELEGRAM BOT THÀNH CÔNG!</b>\n"
    "━━━━━━━━━━━━━━━━━━━\n"
    f"Xin chào <b>{user_name}</b>,\n"
    "Hệ thống Thùng Rác Thông Minh <b>BIN_01</b> đã kết nối thành công với tài khoản Telegram của bạn.\n\n"
    "🔔 <b>Các kênh cảnh báo tự động:</b>\n"
    "• 🚨 Cảnh báo Rác Đầy (đạt từ 90% trở lên)\n"
    "• 🔥 Báo động Hỏa hoạn & Nhiệt độ cao (trên 50°C)\n"
    "• 💨 Nồng độ khí độc MQ-135 vượt ngưỡng (trên 500 PPM)\n"
    "• 🔋 Cảnh báo Pin yếu (dưới 20%)\n"
    "• 🌐 Cảnh báo Mất mạng / Khôi phục kết nối (LWT)"
)

send_res = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", json={
    "chat_id": chat_id,
    "text": msg,
    "parse_mode": "HTML"
}, timeout=8).json()

if send_res.get("ok"):
    print("✅ ĐÃ GỬI THÀNH CÔNG TIN NHẮN VÀO TELEGRAM CỦA BẠN!")
    print("👉 Hãy mở điện thoại kiểm tra tin nhắn từ @Mjnhhcanhh_bot nhé.")
else:
    print("❌ Lỗi khi gửi tin nhắn:", send_res)
