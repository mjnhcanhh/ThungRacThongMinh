/**
 * ============================================================================
 * ESP32-CAM (AI-Thinker) - MODULE THỊ GIÁC AI GIAO TIẾP UART VỚI ESP32 CHÍNH
 * Hệ thống Thùng rác thông minh 2 ngăn (ORGANIC | INORGANIC)
 * Framework: Arduino (ESP32)
 *
 * Kết nối phần cứng (UART0 - 115200 bps):
 *  - ESP32-CAM GPIO 1  (U0TXD) ---> ESP32 chính GPIO 16 (RX2)
 *  - ESP32-CAM GPIO 3  (U0RXD) <--- ESP32 chính GPIO 17 (TX2)
 *  - Chung GND giữa ESP32-CAM, ESP32 chính và nguồn 5V >= 2A
 *    (Tháo dây RX/TX khi nạp code qua USB-TTL cho ESP32-CAM).
 *
 * Giao thức UART0 (ngắt dòng '\n'):
 *  - Nhận từ ESP32 chính : "CAPTURE\n"
 *  - Trả về ESP32 chính  : DUY NHẤT "ORGANIC\n" hoặc "INORGANIC\n" hoặc "ERROR\n"
 * ============================================================================
 */

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "esp_camera.h"
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"

// ============================================================================
// 1. CẤU HÌNH WI-FI, BACKEND FASTAPI & CHẾ ĐỘ DEBUG UART
// ============================================================================
const char* WIFI_SSID     = "TEN_WIFI_CUA_BAN";
const char* WIFI_PASSWORD = "MAT_KHAU_WIFI_CUA_BAN";
const char* CLASSIFY_URL  = "http://192.168.1.100:8000/classify"; // Đổi <SERVER_IP> thành IP máy chạy uvicorn

// 0 (KHUYÊN DÙNG khi nối ESP32 chính): Chỉ xuất đúng "ORGANIC\n" / "INORGANIC\n" / "ERROR\n" ra UART0
// 1 (Khi cắm USB test riêng trên PC): In thêm log debug Wi-Fi, Camera, HTTP ra Serial Monitor
#define DEBUG_SERIAL_LOGS   0

#if DEBUG_SERIAL_LOGS
  #define DBG_PRINTF(...)   Serial.printf(__VA_ARGS__)
  #define DBG_PRINTLN(msg)  Serial.println(msg)
#else
  #define DBG_PRINTF(...)   do {} while (0)
  #define DBG_PRINTLN(msg)  do {} while (0)
#endif

// ============================================================================
// 2. BẢNG CHÂN CAMERA OV2640 (CHUẨN AI-THINKER ESP32-CAM) & ĐÈN FLASH
// ============================================================================
#define PWDN_GPIO_NUM       32
#define RESET_GPIO_NUM      -1
#define XCLK_GPIO_NUM        0
#define SIOD_GPIO_NUM       26
#define SIOC_GPIO_NUM       27

#define Y9_GPIO_NUM         35
#define Y8_GPIO_NUM         34
#define Y7_GPIO_NUM         39
#define Y6_GPIO_NUM         36
#define Y5_GPIO_NUM         21
#define Y4_GPIO_NUM         19
#define Y3_GPIO_NUM         18
#define Y2_GPIO_NUM          5
#define VSYNC_GPIO_NUM      25
#define HREF_GPIO_NUM       23
#define PCLK_GPIO_NUM       22

// Đèn Flash LED công suất lớn mặt trước (GPIO 4) & LED đỏ báo trạng thái (GPIO 33, active LOW)
#define PIN_FLASH_LED        4
#define PIN_STATUS_LED      33

// PWM riêng cho Flash LED (Timer 1 / Channel 2), không đụng Timer 0 của Camera XCLK
#define FLASH_PWM_CHANNEL    2
#define FLASH_PWM_FREQ       5000
#define FLASH_PWM_RES        8      // 8-bit: 0..255
#define FLASH_BRIGHTNESS     70     // Mức sáng vừa đủ (~27%), không gây chói lóa ảnh cận cảnh

// Thông số UART & Timeout
#define UART_BAUD_RATE       115200
#define HTTP_TIMEOUT_MS      15000
#define WIFI_CONNECT_WAIT_MS 15000

String uartCommandBuffer = "";

// ============================================================================
// 3. ĐIỀU KHIỂN ĐÈN FLASH & LED TRẠNG THÁI
// ============================================================================
void initLeds() {
    pinMode(PIN_STATUS_LED, OUTPUT);
    digitalWrite(PIN_STATUS_LED, HIGH); // Tắt LED trạng thái (active LOW)

#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
    ledcAttachChannel(PIN_FLASH_LED, FLASH_PWM_FREQ, FLASH_PWM_RES, FLASH_PWM_CHANNEL);
    ledcWrite(PIN_FLASH_LED, 0);
#else
    ledcSetup(FLASH_PWM_CHANNEL, FLASH_PWM_FREQ, FLASH_PWM_RES);
    ledcAttachPin(PIN_FLASH_LED, FLASH_PWM_CHANNEL);
    ledcWrite(FLASH_PWM_CHANNEL, 0);
#endif
}

void setFlashBrightness(uint8_t duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0))
    ledcWrite(PIN_FLASH_LED, duty);
#else
    ledcWrite(FLASH_PWM_CHANNEL, duty);
#endif
}

void blinkStatusLed(int times, int durationMs) {
    for (int i = 0; i < times; i++) {
        digitalWrite(PIN_STATUS_LED, LOW);
        delay(durationMs);
        digitalWrite(PIN_STATUS_LED, HIGH);
        if (i + 1 < times) delay(durationMs);
    }
}

// ============================================================================
// 4. KHỞI TẠO CAMERA OV2640 (ĐỘ PHÂN GIẢI VGA 640x480)
// ============================================================================
bool initCamera() {
    camera_config_t config;
    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer   = LEDC_TIMER_0; // Dành riêng Timer 0 cho xung XCLK Camera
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

    // Độ phân giải VGA (640x480) gửi ảnh nhanh & rõ nét cho Gemini Vision
    config.frame_size   = FRAMESIZE_VGA;

    if (psramFound()) {
        config.jpeg_quality = 12;
        config.fb_count     = 2;
        config.grab_mode    = CAMERA_GRAB_LATEST;
        config.fb_location  = CAMERA_FB_IN_PSRAM;
    } else {
        config.jpeg_quality = 14;
        config.fb_count     = 1;
        config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
        config.fb_location  = CAMERA_FB_IN_DRAM;
    }

    esp_err_t err = esp_camera_init(&config);
    if (err != ESP_OK) {
        DBG_PRINTF("[CAM] Khoi tao OV2640 that bai: 0x%x\n", err);
        return false;
    }

    sensor_t* sensor = esp_camera_sensor_get();
    if (sensor != nullptr) {
        sensor->set_whitebal(sensor, 1);
        sensor->set_awb_gain(sensor, 1);
        sensor->set_exposure_ctrl(sensor, 1);
        sensor->set_aec2(sensor, 1);
    }

    DBG_PRINTLN("[CAM] OV2640 VGA (640x480) san sang.");
    return true;
}

// ============================================================================
// 5. KẾT NỐI WI-FI KHI KHỞI ĐỘNG & TỰ PHỤC HỒI KHI CẦN
// ============================================================================
bool ensureWiFiConnected() {
    if (WiFi.status() == WL_CONNECTED) {
        return true;
    }

    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    DBG_PRINTF("[WIFI] Dang ket noi toi %s...\n", WIFI_SSID);

    unsigned long startMs = millis();
    while (WiFi.status() != WL_CONNECTED && (millis() - startMs < WIFI_CONNECT_WAIT_MS)) {
        digitalWrite(PIN_STATUS_LED, LOW);
        delay(120);
        digitalWrite(PIN_STATUS_LED, HIGH);
        delay(280);
    }

    if (WiFi.status() == WL_CONNECTED) {
        DBG_PRINTF("[WIFI] Ket noi thanh cong! IP: %s\n", WiFi.localIP().toString().c_str());
        return true;
    }

    DBG_PRINTLN("[WIFI] Khong the ket noi Wi-Fi!");
    return false;
}

// ============================================================================
// 6. CHỤP ẢNH FLASH, GỬI POST /classify & TRẢ KẾT QUẢ QUA UART0
// ============================================================================
void sendUartResponse(const char* resultLine) {
    Serial.print(resultLine);
    Serial.print('\n');
    Serial.flush();
}

String classifyCapturedWaste() {
    if (!ensureWiFiConnected()) {
        return "ERROR";
    }

    // 1. Bật Flash LED sáng vừa đủ & chờ cảm biến phơi sáng ổn định
    setFlashBrightness(FLASH_BRIGHTNESS);
    delay(150);

    // 2. Xả 1 frame cũ trong buffer (nếu có) trước khi chụp frame mới nhất
    camera_fb_t* staleFb = esp_camera_fb_get();
    if (staleFb != nullptr) {
        esp_camera_fb_return(staleFb);
    }

    // 3. Chụp 1 ảnh JPEG VGA (640x480) và tắt Flash ngay lập tức
    camera_fb_t* fb = esp_camera_fb_get();
    setFlashBrightness(0);

    if (fb == nullptr || fb->len == 0) {
        if (fb != nullptr) esp_camera_fb_return(fb);
        DBG_PRINTLN("[CAM] Loi khong lay duoc buffer JPEG!");
        return "ERROR";
    }

    DBG_PRINTF("[CAM] Chup JPEG %zux%zu (%zu bytes)\n", fb->width, fb->height, fb->len);

    // 4. Gửi HTTP POST raw image/jpeg tới Backend FastAPI (/classify)
    WiFiClient client;
    HTTPClient http;
    http.setTimeout(HTTP_TIMEOUT_MS);

    if (!http.begin(client, CLASSIFY_URL)) {
        esp_camera_fb_return(fb);
        DBG_PRINTLN("[HTTP] Loi khoi tao HTTPClient!");
        return "ERROR";
    }

    http.addHeader("Content-Type", "image/jpeg");
    http.addHeader("X-Bin-Mode", "2bin");
    int httpCode = http.POST(fb->buf, fb->len);
    esp_camera_fb_return(fb); // Giải phóng buffer DMA/PSRAM ngay sau khi gửi xong

    if (httpCode != HTTP_CODE_OK) {
        DBG_PRINTF("[HTTP] Loi API/Mang (httpCode=%d)\n", httpCode);
        http.end();
        return "ERROR";
    }

    String responseBody = http.getString();
    http.end();
    DBG_PRINTF("[HTTP 200] Body: %s\n", responseBody.c_str());

    // 5. Parse JSON phản hồi bằng ArduinoJson để lấy trường "category"
    JsonDocument doc;
    DeserializationError jsonErr = deserializeJson(doc, responseBody);
    if (jsonErr) {
        DBG_PRINTF("[JSON] Loi parse JSON: %s\n", jsonErr.c_str());
        return "ERROR";
    }

    String category = doc["category"] | "";
    category.trim();
    category.toUpperCase();

    if (category == "ORGANIC" || category == "INORGANIC") {
        return category;
    }

    DBG_PRINTF("[AI] Truong category khong hop le: '%s'\n", category.c_str());
    return "ERROR";
}

void handleCaptureCommand() {
    digitalWrite(PIN_STATUS_LED, LOW); // Báo LED đỏ đang xử lý ảnh
    String result = classifyCapturedWaste();
    digitalWrite(PIN_STATUS_LED, HIGH);

    if (result == "ERROR") {
        blinkStatusLed(2, 80);
    }

    // Gửi duy nhất "ORGANIC\n", "INORGANIC\n" hoặc "ERROR\n" ra UART0
    sendUartResponse(result.c_str());

    // Dọn đệm RX tránh xử lý lặp nếu ESP32 chính gửi thêm trong lúc đang chụp
    while (Serial.available() > 0) {
        Serial.read();
    }
    uartCommandBuffer = "";
}

// ============================================================================
// 7. LẮNG NGHE LỆNH UART0 LIÊN TỤC (SETUP & LOOP)
// ============================================================================
void pollUartCommands() {
    while (Serial.available() > 0) {
        char c = (char)Serial.read();
        if (c == '\r') continue;

        if (c == '\n') {
            uartCommandBuffer.trim();
            uartCommandBuffer.toUpperCase();

            if (uartCommandBuffer == "CAPTURE") {
                handleCaptureCommand();
            }
            uartCommandBuffer = "";
        } else if (uartCommandBuffer.length() < 64) {
            uartCommandBuffer += c;
        } else {
            // Tránh tràn chuỗi nếu nhiễu khởi động trước '\n'
            uartCommandBuffer = "";
        }
    }
}

void setup() {
    // Tắt Brownout detector tránh reset sụt áp đột ngột khi bật Wi-Fi + Flash
    WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);

    Serial.begin(UART_BAUD_RATE);
    uartCommandBuffer.reserve(64);

    initLeds();

    if (!initCamera()) {
        // Nháy LED trạng thái liên tục báo lỗi phần cứng camera
        while (true) {
            blinkStatusLed(1, 200);
            delay(800);
        }
    }

    if (ensureWiFiConnected()) {
        blinkStatusLed(2, 120); // Nháy đôi báo sẵn sàng nhận lệnh CAPTURE
    } else {
        blinkStatusLed(4, 80);  // Nháy nhanh báo chưa có Wi-Fi (sẽ tự thử lại khi CAPTURE)
    }
}

void loop() {
    pollUartCommands();
}
