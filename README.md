# 🗑️ ĐỒ ÁN IOT: HỆ THỐNG THÙNG RÁC THÔNG MINH ĐÔ THỊ (SMART BIN IOT)
## TỰ ĐỘNG PHÂN LOẠI, NÉN RÁC, BẢN SAO SỐ 3D DIGITAL TWIN & BẢO MẬT ĐA TẦNG

<div align="center">

![IoT Smart Bin Banner](screenshots/01_tab_overview_3d_twin.png)

[![PlatformIO](https://img.shields.io/badge/PlatformIO-ESP32-orange.svg)](https://platformio.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110.0-009688.svg)](https://fastapi.tiangolo.com/)
[![Three.js](https://img.shields.io/badge/Three.js-3D%20Digital%20Twin-black.svg)](https://threejs.org/)
[![MQTT](https://img.shields.io/badge/MQTT-EMQX%20Broker-660066.svg)](https://www.emqx.io/)
[![Security](https://img.shields.io/badge/Security-HMAC--SHA256%20%7C%20Level%201%2C2%2C4-red.svg)](#-bảo-mật-đa-tầng-defense-in-depth)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

### 🎓 Thông Tin Đề Tài & Nhóm Thực Hiện
- **Đề tài:** Nghiên cứu, thiết kế và chế tạo Thùng rác thông minh ứng dụng công nghệ IoT phục vụ đô thị thông minh.
- **Cơ sở đào tạo:** Trường Đại học Công Thương TP. Hồ Chí Minh (HUIT) - Khoa Công Nghệ Thông Tin.
- **Thành viên Nhóm 13:**
  1. **Võ Minh Cảnh** - MSSV: `2001230065`
  2. **Hồ Thị Thanh Nhã** - MSSV: `2001230592`
- **Mã thiết bị trạm rác:** `BIN_01` (Kiến trúc mở rộng mạng lưới IoT đô thị).

---

## 🌟 Các Tính Năng Đột Phá Nổi Bật

1. **Bản sao số 3D Digital Twin (Three.js):**
   - Mô phỏng 3D thời gian thực góc mở của nắp thùng, khay bập bênh và thân thùng đổi màu theo mức độ đầy (Xanh lá < 70%, Vàng 70-89%, Đỏ ≥ 90%).
2. **Khay bập bênh phân loại rác 2 ngăn tự động (Waste Sorter):**
   - Dẫn động bởi động cơ Servo 2 (GPIO 14) với 3 vị trí chính xác:
     * **45° (Nghiêng Trái):** Rác tái chế (Chai nhựa PET, lon nhôm, vỏ hộp).
     * **135° (Nghiêng Phải):** Rác hữu cơ (Thức ăn thừa, vỏ hoa quả).
     * **90°:** Vị trí cân bằng tiếp nhận.
3. **Cơ chế nén rác tự động (Trash Compactor):**
   - Thuật toán đối chiếu đa biến: Mức rác đầy thể tích ($\ge 80\%$) nhưng khối lượng nhẹ ($\le 5\text{ kg}$) $\rightarrow$ Kích hoạt chu trình nén rác tự động để tiết kiệm dung tích.
   - Cơ chế bảo vệ quá tải và chống kẹt cơ khí an toàn.
4. **Hệ thống PCCC chủ động (Active Fire Protection):**
   - Cảm biến lửa quang học KY-026 phát hiện đám cháy trong vòng $50\text{ms}$.
   - Tự động cưỡng bức đóng nắp 0° để cô lập oxy, kích hoạt Relay bật máy bơm phun sương dập lửa, còi Buzzer hú báo động và gửi tin nhắn cấp cứu qua Telegram Bot.
5. **Bảo mật đa tầng chuyên sâu (Defense-in-Depth):**
   - **Cấp 1 (Web/API):** CORS Whitelist bảo vệ chặt chẽ và Bộ lọc chống DoS/quét lỗ hổng Token Bucket Rate Limiter.
   - **Cấp 2 (Mạng & Phân quyền):** Cô lập kênh MQTT theo tiền tố thiết bị (`bin/BIN_01/#`) và phân quyền vai trò người dùng RBAC (`ADMIN` vs `OPERATOR`).
   - **Cấp 4 (Mật mã phần cứng ESP32):** Xác thực chữ ký số đối xứng **HMAC-SHA256** với thư viện phần cứng `mbedTLS`, kiểm tra Timestamp Freshness (30s) và bộ đệm Nonce Tracking Cache 16 slot triệt tiêu hoàn toàn tấn công Replay Attack.
6. **Quản lý nhiệm vụ thu gom & Xác thực QR Code Check-in:**
   - Khi thùng rác đầy, hệ thống tự sinh mã QR Code. Nhân viên vệ sinh bắt buộc phải quét mã tại hiện trường để ghi nhận thời gian bắt đầu và kết thúc ca làm việc, loại bỏ báo cáo khống.
7. **Biểu đồ viễn trắc Live Charts & Telemetry Logs:**
   - Theo dõi biểu đồ chuỗi thời gian nồng độ khí gas MQ-135, mức rác (%) và khối lượng (kg) với Chart.js, kèm bảng tra cứu nhật ký lịch sử.

---

## 📸 Hình Ảnh Giao Diện & Mô Phỏng Wokwi

| Bản sao số 3D Digital Twin | Sơ đồ nguyên lý Wokwi 20 linh kiện |
| :---: | :---: |
| ![3D Twin](screenshots/01_tab_overview_3d_twin.png) | ![Wokwi](screenshots/08_wokwi_full_circuit_simulation.png) |
| **Phân hệ Khay 2 ngăn & Nén rác** | **PCCC & Kiểm thử Bảo mật đa tầng** |
| ![Sorter](screenshots/04_tab_smart_sorter_compactor.png) | ![Security](screenshots/05_tab_smart_pccc_security.png) |
| **Bảng tra cứu 12 chân GPIO ESP32** | **Quản lý nhiệm vụ & QR Check-in** |
| ![GPIO](screenshots/03_tab_hardware_gpio_pinout.png) | ![QR](screenshots/06_tab_operations_tasks_qr.png) |

---

## 🔌 Sơ Đồ Đấu Nối Phần Cứng ESP32 (12 Chân GPIO)

| STT | Tên Linh Kiện | Chân Tín Hiệu | Chân ESP32 | Chức Năng Hoạt Động |
| :---: | :--- | :--- | :--- | :--- |
| **1** | Cảm biến HC-SR04 (Mặt trước) | Trig / Echo | `GPIO 5` / `GPIO 18` | Phát hiện người tiếp cận ($5 - 20\text{ cm}$) mở nắp |
| **2** | Cảm biến HC-SR04 (Trong nắp) | Trig / Echo | `GPIO 19` / `GPIO 21` | Đo độ cao bề mặt rác và tính % dung tích |
| **3** | Servo SG90 (Nắp thùng) | PWM Data | `GPIO 13` | Mở/đóng nắp chính ($0^\circ$ đóng, $90^\circ$ mở) |
| **4** | Servo SG90 (Phân loại rác) | PWM Data | `GPIO 14` | Lật khay bập bênh ($45^\circ$ Tái chế, $135^\circ$ Hữu cơ) |
| **5** | Cảm biến ngọn lửa KY-026 | Analog Out | `GPIO 35` (ADC1) | Giám sát quang phổ bức xạ nhiệt hồng ngoại |
| **6** | Load Cell + Module HX711 | Analog Out | `GPIO 33` (ADC1) | Giám sát khối lượng rác và lực phản hồi nén |
| **7** | Cảm biến chất lượng khí MQ-135 | Analog Out | `GPIO 34` (ADC1) | Giám sát khí sinh học ($NH_3$, $H_2S$, khói độc) |
| **8** | Màn hình OLED SSD1306 (0.96") | SDA / SCL | `GPIO 22` / `GPIO 23` | Hiển thị thông số đồ họa trực tiếp tại thùng rác |
| **9** | Module Relay 1 kênh kích LOW | Signal IN | `GPIO 32` | Điều khiển máy bơm dập lửa PCCC mini 5V |
| **10** | Còi báo động Buzzer Active | Positive (+) | `GPIO 4` | Phát âm thanh cảnh báo khi đầy hoặc hỏa hoạn |
| **11** | Cụm LED RGB 3 màu | Red / Green / Blue | `GPIO 27` / `25` / `26` | Trực quan hóa trạng thái: NORMAL / NEAR_FULL / FULL |
| **12** | Nút nhấn cơ học Reset | Key Out | `GPIO 15` | Giải tỏa trạng thái khóa PCCC / Xác nhận sau dọn rác |

---

## 🛡️ Bảo Mật Đa Tầng (Defense-in-Depth)

```
[Web Client / Admin / Operator]
       │
       │ (Cấp 1: CORS Whitelist & Rate Limiter 60 req/min)
       ▼
[FastAPI Gateway & Cloud Server]
       │
       │ (Cấp 2: Kênh MQTT cô lập & Phân quyền RBAC qua API Keys)
       ▼
[EMQX MQTT Broker]
       │
       │ Gói tin JSON: {device_id, command, timestamp, nonce, signature}
       ▼
[ESP32 Firmware mbedTLS]
       │
       ├──> 1. Timestamp Freshness (|T_packet - T_now| <= 30s)
       ├──> 2. Nonce Cache (Kiểm tra chống Replay Attack)
       └──> 3. Hardware HMAC-SHA256 (So khớp chữ ký bí mật)
```

---

## 📁 Cấu Trúc Mã Nguồn Dự Án

```
ThungRacThongMinh_iot/
├── .env.example                               # File mẫu cấu hình biến môi trường
├── .gitignore                                 # Khai báo loại bỏ file rác, file nhị phân và bí mật
├── platformio.ini                             # Cấu hình nạp code vi điều khiển ESP32
├── diagram.json                               # Sơ đồ nguyên lý mạch 20 linh kiện trên Wokwi
├── wokwi.toml                                 # Tích hợp bộ giả lập Wokwi trên VS Code
├── requirements.txt                           # Danh sách thư viện Python cần thiết
├── schema.sql                                 # Lược đồ cơ sở dữ liệu nâng cao
├── start_system.bat                           # Script 1-click khởi chạy Backend & Mở Dashboard
├── main.py                                    # Backend máy chủ FastAPI + MQTT Broker + HMAC Gateway
├── index.html                                 # Dashboard Web Tone Trắng: 3D Twin + Wokwi + Gemini AI Upload
├── route_data.py                              # Dữ liệu tọa độ bản đồ GIS và lộ trình VRP
├── esp32_cam_ai/                              # Phân hệ ESP32-CAM AI (Gemini 2.5 Flash + 2 Servo 4 ngăn)
│   ├── esp32_cam_classifier.ino               # Firmware ESP32-CAM AI-Thinker + HC-SR04 + ESP32Servo
│   ├── server.py                              # FastAPI server độc lập cho endpoint POST /classify
│   ├── requirements.txt                       # Thư viện Python cho phân hệ ESP32-CAM AI
│   └── .env.example                           # Mẫu cấu hình GEMINI_API_KEY
├── BaoCao_DoAn_ThungRacThongMinh_Nhom13.docx  # File báo cáo Word chuẩn học thuật HUIT
├── screenshots/                               # Bộ ảnh giao diện các chức năng và mạch Wokwi
│   ├── 01_tab_overview_3d_twin.png
│   ├── 02_tab_hardware_wokwi_modules.png
│   ├── 03_tab_hardware_gpio_pinout.png
│   ├── 04_tab_smart_sorter_compactor.png
│   ├── 05_tab_smart_pccc_security.png
│   ├── 06_tab_operations_tasks_qr.png
│   ├── 07_tab_operations_logs_charts.png
│   └── 08_wokwi_full_circuit_simulation.png
└── src/
    └── main.cpp                               # Firmware C++ ESP32 tích hợp mbedTLS HMAC-SHA256
```

---

## 🚀 Hướng Dẫn Cài Đặt & Khởi Chạy

### 1. Chuẩn bị môi trường
- Cài đặt **Python 3.10+**.
- Cài đặt extension **PlatformIO IDE** và **Wokwi Simulator** trên Visual Studio Code.

### 2. Cấu hình biến môi trường
Sao chép file `.env.example` thành `.env` và điền cấu hình thực tế (thêm `GEMINI_API_KEY` nếu dùng AI Vision nhận diện ảnh):
```bash
cp .env.example .env
```

### 3. Cài đặt thư viện Python
*(Dùng `python -m pip` để tương thích tốt trên Windows có bật Application Control)*
```bash
python -m pip install -r requirements.txt
```

### 4. Khởi chạy hệ thống Backend & D1
Chỉ cần nhấp đúp vào file `start_system.bat` hoặc gõ lệnh:
```bash
python main.py
```
- Máy chủ API & ESP32-CAM Gemini Vision (`POST /classify`): `http://0.0.0.0:8000`
- Giao diện Quản trị Web Dashboard (Tone Trắng): `http://localhost:8000/dashboard`
- Tài liệu API Swagger UI: `http://localhost:8000/docs`

### 5. Chạy mô phỏng ESP32 trên Wokwi
1. Mở file `diagram.json` trong VS Code.
2. Nhấn phím `F1` $\rightarrow$ Nhập `Wokwi: Start Simulator`.
3. Firmware `src/main.cpp` sẽ tự động kết nối Wi-Fi `Wokwi-GUEST` và đồng bộ thời gian thực qua giao thức MQTT với Web Dashboard.

### 6. Phân hệ ESP32-CAM (AI-Thinker) + Gemini 2.5 Flash
- Nạp file `esp32_cam_ai/esp32_cam_classifier.ino` lên bo mạch ESP32-CAM AI-Thinker (cập nhật `WIFI_SSID`, `WIFI_PASS` và `SERVER_URL` theo IP LAN máy tính).
- Hệ thống tự động chụp ảnh khi cảm biến siêu âm (`Trig D12`, `Echo D13`) phát hiện vật `< 15 cm` trong 1 giây, gửi lên Gemini 2.5 Flash phân loại 4 ngăn (`PLASTIC | PAPER | METAL | OTHER`) và gạt 2 tầng Servo (`GPIO 14 & 15`, giữ 3s rồi trả về 90°).

---

## 📄 Báo Cáo Học Thuật Hoàn Chỉnh
Báo cáo toàn văn của Đồ án được biên soạn chi tiết 5 Chương kèm đầy đủ bảng biểu, mã nguồn và sơ đồ kỹ thuật theo chuẩn hình thức của Trường Đại học Công Thương TP.HCM (HUIT):
- Đường dẫn file: [`BaoCao_DoAn_ThungRacThongMinh_Nhom13.docx`](BaoCao_DoAn_ThungRacThongMinh_Nhom13.docx)

---
*© 2026 Nhóm 13 - Khoa Công Nghệ Thông Tin - Đại học Công Thương TP. Hồ Chí Minh (HUIT)*
