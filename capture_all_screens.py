import os
import sys
import time
import shutil

if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

print(f"[INFO] Bắt đầu chụp toàn bộ các tính năng Web và Wokwi tại: {SCREENSHOT_DIR}")

options = Options()
options.add_argument('--headless=new')
options.add_argument('--window-size=1680,1050')
options.add_argument('--disable-gpu')
options.add_argument('--no-sandbox')
options.add_argument('--hide-scrollbars')

driver = webdriver.Chrome(options=options)

try:
    driver.get("http://localhost:8000/dashboard")
    time.sleep(3) # Chờ Three.js, Canvas và DOM sẵn sàng

    # 1. TAB 1: TỔNG QUAN & BẢN SAO SỐ 3D DIGITAL TWIN
    print("[1/7] Chụp Tab Tổng quan & 3D Digital Twin...")
    driver.execute_script("switchTab('tab-overview'); window.scrollTo(0, 0);")
    time.sleep(1.5)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "01_tab_overview_3d_twin.png"))

    # 2. TAB 2: PHẦN CỨNG & SƠ ĐỒ WOKWI SIMULATION (PHẦN TRÊN)
    print("[2/7] Chụp Tab Phần cứng & Mô phỏng Wokwi (3 cụm thiết bị)...")
    driver.execute_script("switchTab('tab-hardware'); window.scrollTo(0, 0);")
    time.sleep(1.5)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "02_tab_hardware_wokwi_modules.png"))

    # 3. TAB 2: BẢNG TRA CỨU ĐẤU NỐI CHÂN GPIO ESP32 (PHẦN DƯỚI)
    print("[3/7] Chụp Bảng tra cứu chân GPIO ESP32...")
    driver.execute_script("window.scrollTo(0, 550);")
    time.sleep(1.0)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "03_tab_hardware_gpio_pinout.png"))

    # 4. TAB 3: PHÂN HỆ THÔNG MINH (PHÂN LOẠI RÁC & NÉN RÁC)
    print("[4/7] Chụp Phân hệ Phân loại rác 2 ngăn & Nén rác tự động...")
    driver.execute_script("switchTab('tab-smart'); window.scrollTo(0, 0);")
    time.sleep(1.5)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "04_tab_smart_sorter_compactor.png"))

    # 5. TAB 3: HỆ THỐNG PCCC CHỦ ĐỘNG & BẢO MẬT ĐA TẦNG (HMAC-SHA256)
    print("[5/7] Chụp Hệ thống PCCC chủ động & Bảo mật đa tầng...")
    driver.execute_script("window.scrollTo(0, 500);")
    time.sleep(1.0)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "05_tab_smart_pccc_security.png"))

    # 6. TAB 4: VẬN HÀNH & NHIỆM VỤ THU GOM + QUÉT MÃ QR CHECK-IN
    print("[6/7] Chụp Quản lý nhiệm vụ thu gom & Quét mã QR...")
    driver.execute_script("switchTab('tab-operations'); window.scrollTo(0, 0);")
    time.sleep(1.5)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "06_tab_operations_tasks_qr.png"))

    # 7. TAB 4: BIỂU ĐỒ LIVE CHARTS & NHẬT KÝ VIỄN TRẮC (TELEMETRY LOGS)
    print("[7/7] Chụp Biểu đồ Live Charts & Bảng nhật ký viễn trắc...")
    driver.execute_script("window.scrollTo(0, 480);")
    time.sleep(1.5)
    driver.save_screenshot(os.path.join(SCREENSHOT_DIR, "07_tab_operations_logs_charts.png"))

    print("[SUCCESS] Đã hoàn thành chụp ảnh toàn bộ 7 phân hệ giao diện Web!")

finally:
    driver.quit()

# 8. Sơ đồ Wokwi Circuit Simulation gốc
wokwi_src = r"C:\Users\Admin\.gemini\antigravity\brain\8a43408d-48bf-4380-b9ed-4530410a45e2\.user_uploaded\media_1792222029378_54a66f9e.png"
if os.path.exists(wokwi_src):
    wokwi_dst = os.path.join(SCREENSHOT_DIR, "08_wokwi_full_circuit_simulation.png")
    shutil.copy2(wokwi_src, wokwi_dst)
    print(f"[SUCCESS] Đã sao chép ảnh sơ đồ Wokwi mạch điện tử gốc: {wokwi_dst}")

# 9. Màn hình OLED SSD1306 và cụm cảm biến ngoại vi
oled_src = r"C:\Users\Admin\.gemini\antigravity\brain\8a43408d-48bf-4380-b9ed-4530410a45e2\.user_uploaded\media_1792323092544_b3dab85a.png"
if os.path.exists(oled_src):
    oled_dst = os.path.join(SCREENSHOT_DIR, "09_oled_display_sensors.png")
    shutil.copy2(oled_src, oled_dst)
    print(f"[SUCCESS] Đã sao chép ảnh OLED & Cảm biến: {oled_dst}")

print("\n--- DANH MỤC ẢNH ĐÃ CHỤP HOÀN CHỈNH ---")
for f in sorted(os.listdir(SCREENSHOT_DIR)):
    fp = os.path.join(SCREENSHOT_DIR, f)
    sz = os.path.getsize(fp) / 1024
    print(f"  + {f} ({sz:.1f} KB)")

