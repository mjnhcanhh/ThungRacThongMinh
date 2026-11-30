/**
 * ============================================================================
 * ESP32-CAM (AI-Thinker) - SMART WASTE CLASSIFIER & 2-STAGE SERVO SORTER
 * ============================================================================
 * Chức năng:
 *  1. Kết nối Wi-Fi và in địa chỉ IP ra Serial Monitor.
 *  2. Cảm biến siêu âm HC-SR04 (Trig = GPIO 12, Echo = GPIO 13): phát hiện vật
 *     thể < 15 cm giữ ổn định >= 1 giây -> kích hoạt chụp ảnh.
 *  3. Bật Flash LED (GPIO 4) ở mức sáng vừa phải (PWM), flush frame cũ, chụp
 *     ảnh OV2640 (SVGA 800x600 / VGA 640x480), tắt Flash ngay.
 *  4. Gửi HTTP POST raw binary JPEG tới FastAPI http://<SERVER_IP>:8000/classify.
 *  5. Parse JSON phản hồi bằng ArduinoJson ("category", "confidence", "item_name").
 *  6. Điều khiển 2 động cơ Servo (ESP32Servo) theo cơ chế bập bênh 2 tầng lật
 *     phân loại rác vào 4 ngăn dựa trên `category`:
 *       - PLASTIC : Servo 1 = 45° , Servo 2 = 45°
 *       - PAPER   : Servo 1 = 135°, Servo 2 = 45°
 *       - METAL   : Servo 1 = 45° , Servo 2 = 135°
 *       - OTHER   : Servo 1 = 135°, Servo 2 = 135°
 *     Giữ 3 giây cho rác rơi hẳn -> đưa cả 2 Servo về góc cân bằng 90°.
 *  7. Debounce 5 giây sau mỗi chu trình phân loại để tránh chụp lặp liên tục.
 *
 * Xử lý xung đột PWM (LEDC Timer) trên ESP32-CAM:
 *  - Timer 0 (LEDC_CHANNEL_0): Dành RIÊNG cho xung XCLK 20 MHz của Camera OV2640.
 *  - Timer 1 (LEDC_CHANNEL_2): Dành cho đèn Flash LED (GPIO 4, 5000 Hz).
 *  - Timer 2 & 3 (Ch 4..7)   : Chỉ cấp phát Timer 2 và Timer 3 cho `ESP32Servo`
 *    bằng `ESP32PWM::allocateTimer(2/3)`, TUYỆT ĐỐI KHÔNG cấp Timer 0/1 để
 *    Servo (50 Hz) không phá hỏng xung clock 20 MHz của Camera.
 *
 * Lưu ý phần cứng:
 *  - GPIO 12 (MTDI) là chân strapping boot: không kéo HIGH khi cấp nguồn.
 *  - Nếu HC-SR04 cấp nguồn 5V, dùng cầu chia áp (1k + 2k) cho chân Echo (GPIO 13).
 *  - 2 Servo SG90/MG90S nên cấp nguồn 5V riêng (chung GND với ESP32-CAM) để
 *    tránh sụt áp làm reset ESP32-CAM. Không dùng SD_MMC (nhường GPIO 4,12,13,14,15).
 * ============================================================================
 */

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include "esp_camera.h"
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"

// ============================================================================
// 1. CẤU HÌNH MẠNG WI-FI & SERVER FASTAPI
// ============================================================================
const char* WIFI_SSID  = "YOUR_WIFI_SSID";
const char* WIFI_PASS  = "YOUR_WIFI_PASSWORD";

// Thay <SERVER_IP> bằng IP LAN máy tính đang chạy uvicorn (cổng 8000)
const char* SERVER_URL = "http://192.168.1.100:8000/classify";

// ============================================================================
// 2. ĐỊNH NGHĨA CHÂN AI-THINKER ESP32-CAM (OV2640)
// ============================================================================
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27

#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

// ============================================================================
// 3. CẤU HÌNH NGOẠI VI: HC-SR04, FLASH LED & 2 SERVO PHÂN LOẠI 4 NGĂN
// ============================================================================
#define PIN_TRIG           12
#define PIN_ECHO           13
#define PIN_FLASH_LED       4
#define PIN_SERVO_1        14   // Nắp gạt tầng 1 (Trái / Phải)
#define PIN_SERVO_2        15   // Nắp gạt tầng 2 (Trước / Sau)

// Flash LED dùng LEDC Channel 2 (Timer 1 trên Arduino-ESP32), tách biệt hoàn toàn
// khỏi Camera (Timer 0 / Ch 0) và ESP32Servo (Timer 2 & 3).
#define FLASH_PWM_CHANNEL   2
#define FLASH_PWM_FREQ      5000
#define FLASH_PWM_RES       8     // 8-bit: 0 - 255
#define FLASH_BRIGHTNESS    75    // Mức sáng vừa phải (~29% công suất)

// Góc cân bằng và thời gian giữ cơ cấu gạt
const int           SERVO_CENTER_ANGLE = 90;
const unsigned long SORT_HOLD_MS       = 3000; // Giữ 3 giây cho rác rơi hẳn

// Cấu hình phát hiện vật thể & Debounce
const float         DETECT_MAX_CM      = 15.0f; // Phát hiện < 15 cm
const float         DETECT_MIN_CM      = 1.0f;  // Lọc nhiễu sát cảm biến
const unsigned long STABLE_HOLD_MS     = 1000;  // Giữ ổn định >= 1 giây
const unsigned long COOLDOWN_MS        = 5000;  // Debounce 5 giây sau phân loại
const unsigned long SENSOR_POLL_MS     = 100;   // Chu kỳ đọc siêu âm 100ms

Servo servoLeftRight; // Servo 1 - GPIO 14
Servo servoFrontBack; // Servo 2 - GPIO 15

struct SortAngles {
    int servo1;
    int servo2;
};

// Biến trạng thái non-blocking
unsigned long lastSensorReadMs   = 0;
unsigned long detectStartMs      = 0;
unsigned long lastClassifyDoneMs = 0;
bool          inCooldown         = false;

// ============================================================================
// 4. ĐÈN FLASH LED (CỐ ĐỊNH TIMER 1 / CHANNEL 2 ĐỂ TRÁNH XUNG ĐỘT)
// ============================================================================
void initFlashLed() {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
    ledcAttachChannel(PIN_FLASH_LED, FLASH_PWM_FREQ, FLASH_PWM_RES, FLASH_PWM_CHANNEL);
    ledcWrite(PIN_FLASH_LED, 0);
#else
    ledcSetup(FLASH_PWM_CHANNEL, FLASH_PWM_FREQ, FLASH_PWM_RES);
    ledcAttachPin(PIN_FLASH_LED, FLASH_PWM_CHANNEL);
    ledcWrite(FLASH_PWM_CHANNEL, 0);
#endif
}

void setFlashLed(uint8_t duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
    ledcWrite(PIN_FLASH_LED, duty);
#else
    ledcWrite(FLASH_PWM_CHANNEL, duty);
#endif
}

// ============================================================================
// 5. KHỞI TẠO 2 SERVO (CHỈ DÙNG TIMER 2 & 3, TRÁNH ĐỤNG TIMER 0 CỦA CAMERA)
// ============================================================================
void initServos() {
    // Khóa chỉ cấp phát Timer 2 và Timer 3 cho ESP32Servo; Timer 0 (Camera) & Timer 1 (Flash)
    // không bị ghi đè tần số 50Hz.
    ESP32PWM::allocateTimer(2);
    ESP32PWM::allocateTimer(3);

    servoLeftRight.setPeriodHertz(50);
    servoFrontBack.setPeriodHertz(50);

    servoLeftRight.attach(PIN_SERVO_1, 500, 2400);
    servoFrontBack.attach(PIN_SERVO_2, 500, 2400);

    // Đưa cả 2 tầng gạt về góc cân bằng 90° khi khởi động
    servoLeftRight.write(SERVO_CENTER_ANGLE);
    servoFrontBack.write(SERVO_CENTER_ANGLE);
    delay(400);

    Serial.println("[SERVO] Khởi tạo Servo 1 (GPIO 14) & Servo 2 (GPIO 15) ở góc 90° (Timer 2 & 3).");
}

SortAngles resolveSortAngles(const String& category) {
    if (category == "PLASTIC") return {45, 45};
    if (category == "PAPER")   return {135, 45};
    if (category == "METAL")   return {45, 135};
    return {135, 135}; // "OTHER" hoặc nhãn mặc định
}

void sortWasteByCategory(const String& category) {
    SortAngles target = resolveSortAngles(category);

    Serial.printf("[SORTER] Phân loại '%s' -> Servo1 (D14)=%d°, Servo2 (D15)=%d°\n",
                  category.c_str(), target.servo1, target.servo2);

    servoLeftRight.write(target.servo1);
    servoFrontBack.write(target.servo2);

    // Giữ nguyên 3 giây để rác rơi hẳn xuống ngăn chứa
    delay(SORT_HOLD_MS);

    // Đưa cả 2 Servo về vị trí cân bằng ban đầu (90°)
    servoLeftRight.write(SERVO_CENTER_ANGLE);
    servoFrontBack.write(SERVO_CENTER_ANGLE);
    delay(400);

    Serial.println("[SORTER] Đã trả cả 2 Servo về góc cân bằng 90°.");
}

// ============================================================================
// 6. KHỞI TẠO CAMERA OV2640 (AI-THINKER - DÙNG LEDC_TIMER_0 / LEDC_CHANNEL_0)
// ============================================================================
bool initCamera() {
    camera_config_t config;
    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer   = LEDC_TIMER_0; // Khóa Timer 0 cho xung XCLK Camera
    config.pin_d0       = Y2_GPIO_NUM;
    config.pin_d1       = Y3_GPIO_NUM;
    config.pin_d2       = Y4_GPIO_NUM;
    config.pin_d3       = Y5_GPIO_NUM;
    config.pin_d4       = Y6_GPIO_NUM;
    config.pin_d5       = Y7_GPIO_NUM;
    config.pin_d6       = Y8_GPIO_NUM;
    config.pin_d7       = Y9_GPIO_NUM;
    config.pin_xclk     = XCLK_GPIO_NUM;
    config.pin_pclk     = PCLK_GPIO_NUM;
    config.pin_vsync    = VSYNC_GPIO_NUM;
    config.pin_href     = HREF_GPIO_NUM;
    config.pin_sccb_sda = SIOD_GPIO_NUM;
    config.pin_sccb_scl = SIOC_GPIO_NUM;
    config.pin_pwdn     = PWDN_GPIO_NUM;
    config.pin_reset    = RESET_GPIO_NUM;
    config.xclk_freq_hz = 20000000;
    config.pixel_format = PIXFORMAT_JPEG;

    if (psramFound()) {
        config.frame_size   = FRAMESIZE_SVGA; // 800x600 (hoặc FRAMESIZE_VGA 640x480)
        config.jpeg_quality = 12;
        config.fb_count     = 2;
        config.grab_mode    = CAMERA_GRAB_LATEST;
        config.fb_location  = CAMERA_FB_IN_PSRAM;
    } else {
        config.frame_size   = FRAMESIZE_VGA;  // 640x480 fallback khi không có PSRAM
        config.jpeg_quality = 14;
        config.fb_count     = 1;
        config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
        config.fb_location  = CAMERA_FB_IN_DRAM;
    }

    esp_err_t err = esp_camera_init(&config);
    if (err != ESP_OK) {
        Serial.printf("[CAM] Lỗi khởi tạo camera OV2640: 0x%x\n", err);
        return false;
    }

    sensor_t* s = esp_camera_sensor_get();
    if (s != nullptr) {
        s->set_brightness(s, 0);
        s->set_contrast(s, 0);
        s->set_saturation(s, 0);
        s->set_whitebal(s, 1);
        s->set_awb_gain(s, 1);
        s->set_exposure_ctrl(s, 1);
        s->set_aec2(s, 1);
    }

    Serial.printf("[CAM] Khởi tạo OV2640 thành công (PSRAM: %s, Độ phân giải: %s)\n",
                  psramFound() ? "CÓ" : "KHÔNG",
                  psramFound() ? "SVGA 800x600" : "VGA 640x480");
    return true;
}

// ============================================================================
// 7. KẾT NỐI WI-FI
// ============================================================================
void connectWiFi() {
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.begin(WIFI_SSID, WIFI_PASS);

    Serial.printf("[WIFI] Đang kết nối tới '%s'", WIFI_SSID);
    unsigned long startAttempt = millis();
    while (WiFi.status() != WL_CONNECTED) {
        delay(400);
        Serial.print(".");
        if (millis() - startAttempt > 20000) {
            Serial.println("\n[WIFI] Quá thời gian chờ, thử kết nối lại...");
            WiFi.disconnect();
            WiFi.begin(WIFI_SSID, WIFI_PASS);
            startAttempt = millis();
        }
    }

    Serial.println("\n[WIFI] Kết nối thành công!");
    Serial.print("[WIFI] Địa chỉ IP ESP32-CAM: ");
    Serial.println(WiFi.localIP());
}

// ============================================================================
// 8. ĐO KHOẢNG CÁCH SIÊU ÂM HC-SR04 (CM)
// ============================================================================
float readDistanceCm() {
    digitalWrite(PIN_TRIG, LOW);
    delayMicroseconds(2);
    digitalWrite(PIN_TRIG, HIGH);
    delayMicroseconds(10);
    digitalWrite(PIN_TRIG, LOW);

    unsigned long duration = pulseIn(PIN_ECHO, HIGH, 15000);
    if (duration == 0) {
        return -1.0f;
    }
    return (float)duration * 0.0343f / 2.0f;
}

// ============================================================================
// 9. CHỤP ẢNH VỚI FLASH LED, GỬI API & ĐIỀU KHIỂN 2 SERVO PHÂN LOẠI
// ============================================================================
void captureClassifyAndSort() {
    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("[HTTP] Mất kết nối Wi-Fi, đang kết nối lại trước khi gửi...");
        connectWiFi();
    }

    Serial.println("\n[ACTION] >>> Phát hiện rác ổn định -> Bật Flash & Chụp ảnh...");

    // 1. Bật Flash LED mức sáng vừa phải & chờ 180ms cho AE/AWB ổn định
    setFlashLed(FLASH_BRIGHTNESS);
    delay(180);

    // 2. Xả 1 frame cũ trong DMA buffer trước khi lấy frame chính thức
    camera_fb_t* staleFb = esp_camera_fb_get();
    if (staleFb != nullptr) {
        esp_camera_fb_return(staleFb);
    }

    // 3. Chụp frame chính thức & tắt Flash ngay lập tức
    camera_fb_t* fb = esp_camera_fb_get();
    setFlashLed(0);

    if (fb == nullptr) {
        Serial.println("[CAM] Lỗi: Không lấy được buffer ảnh từ OV2640!");
        return;
    }

    Serial.printf("[CAM] Đã chụp ảnh JPEG: %zu bytes (%zux%zu)\n",
                  fb->len, fb->width, fb->height);

    // 4. Gửi HTTP POST raw binary JPEG tới FastAPI /classify
    WiFiClient client;
    HTTPClient http;
    http.setTimeout(15000);

    if (!http.begin(client, SERVER_URL)) {
        Serial.println("[HTTP] Lỗi khởi tạo kết nối tới SERVER_URL!");
        esp_camera_fb_return(fb);
        return;
    }

    http.addHeader("Content-Type", "image/jpeg");

    unsigned long tStart = millis();
    int httpCode = http.POST(fb->buf, fb->len);
    unsigned long latency = millis() - tStart;

    esp_camera_fb_return(fb);

    // 5. Đọc JSON phản hồi, parse bằng ArduinoJson và gạt Servo phân loại
    if (httpCode > 0) {
        String payload = http.getString();
        Serial.printf("[HTTP] Mã phản hồi: %d | Thời gian: %lu ms\n", httpCode, latency);
        Serial.printf("[HTTP] Raw JSON: %s\n", payload.c_str());

        if (httpCode == HTTP_CODE_OK) {
            JsonDocument doc; // ArduinoJson v7 (nếu dùng v6: StaticJsonDocument<512> doc;)
            DeserializationError jsonErr = deserializeJson(doc, payload);

            if (jsonErr) {
                Serial.printf("[JSON] Lỗi parse JSON: %s\n", jsonErr.c_str());
            } else {
                String category   = doc["category"] | "OTHER";
                float  confidence = doc["confidence"] | 0.0f;
                String itemName   = doc["item_name"] | "Không rõ";

                Serial.println("==================================================");
                Serial.printf("  PHÂN LOẠI RÁC : %s\n", category.c_str());
                Serial.printf("  ĐỘ TIN CẬY    : %.1f%%\n", confidence * 100.0f);
                Serial.printf("  TÊN VẬT THỂ   : %s\n", itemName.c_str());
                Serial.println("==================================================");

                // Điều khiển 2 Servo gạt rác vào đúng 1 trong 4 ngăn rồi trả về 90°
                sortWasteByCategory(category);
            }
        }
    } else {
        Serial.printf("[HTTP] Lỗi gửi request: %s\n", http.errorToString(httpCode).c_str());
    }

    http.end();
}

// ============================================================================
// 10. SETUP & LOOP
// ============================================================================
void setup() {
    // Tắt Brownout detector tránh reset sụt áp khi bật WiFi + Flash / Servo
    WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);

    Serial.begin(115200);
    delay(300);
    Serial.println("\n=== KHỞI ĐỘNG ESP32-CAM PHÂN LOẠI RÁC 4 NGĂN (GEMINI AI) ===");

    pinMode(PIN_TRIG, OUTPUT);
    digitalWrite(PIN_TRIG, LOW);
    pinMode(PIN_ECHO, INPUT);

    // Thứ tự khởi tạo an toàn tránh xung đột LEDC Timer:
    //  1) Camera chiếm Timer 0 (Ch 0)
    //  2) Flash LED chiếm Timer 1 (Ch 2)
    //  3) 2 Servo chỉ cấp phát Timer 2 & 3
    if (!initCamera()) {
        Serial.println("[SYSTEM] Dừng hoạt động do lỗi Camera. Kiểm tra lại cáp OV2640!");
        while (true) {
            delay(1000);
        }
    }

    initFlashLed();
    initServos();
    connectWiFi();

    Serial.printf("[SYSTEM] Sẵn sàng! Đưa vật < %.0f cm trước cảm biến trong 1 giây...\n", DETECT_MAX_CM);
}

void loop() {
    unsigned long now = millis();

    if (now - lastSensorReadMs < SENSOR_POLL_MS) {
        return;
    }
    lastSensorReadMs = now;

    // 1. Cơ chế Debounce: Đang trong thời gian chờ 5 giây sau lần phân loại trước
    if (inCooldown) {
        if (now - lastClassifyDoneMs < COOLDOWN_MS) {
            detectStartMs = 0;
            return;
        }
        inCooldown = false;
        Serial.println("[DEBOUNCE] Hết 5 giây chờ -> Sẵn sàng đo lượt tiếp theo.");
    }

    // 2. Đo khoảng cách HC-SR04
    float dist = readDistanceCm();
    bool objectDetected = (dist >= DETECT_MIN_CM && dist < DETECT_MAX_CM);

    if (objectDetected) {
        if (detectStartMs == 0) {
            detectStartMs = now;
            Serial.printf("[SENSOR] Phát hiện vật thể (%.1f cm) -> Đang giữ ổn định 1s...\n", dist);
        } else if (now - detectStartMs >= STABLE_HOLD_MS) {
            captureClassifyAndSort();

            // Kích hoạt Debounce 5 giây sau khi phân loại & gạt Servo xong
            detectStartMs      = 0;
            lastClassifyDoneMs = millis();
            inCooldown         = true;
            Serial.println("[DEBOUNCE] Đang nghỉ 5 giây tránh chụp lặp...");
        }
    } else {
        if (detectStartMs != 0) {
            Serial.println("[SENSOR] Vật thể rời đi trước 1 giây -> Hủy kích hoạt.");
        }
        detectStartMs = 0;
    }
}
