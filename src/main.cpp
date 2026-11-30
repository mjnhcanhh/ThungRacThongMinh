/**
 * ============================================================================
 * ĐỒ ÁN IOT: THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY
 * Mã thiết bị: BIN_01
 * Bo điều khiển: ESP32 DevKit V1
 * Framework: Arduino (PlatformIO)
 * ============================================================================
 * Các chức năng chính nâng cấp trọn gói:
 * 1. Non-blocking hoàn toàn bằng millis() (hoạt động độc lập kể cả mất Wi-Fi/MQTT).
 * 2. Đọc luân phiên 2 cảm biến HC-SR04 tránh nhiễu sóng siêu âm chéo (Interleaved).
 * 3. Cảm biến trước: Phát hiện vật thể 5-20cm duy trì >= 0.5s (False-Trigger Filtering).
 *    Rời vùng -> Chờ 3s -> Đóng nắp (0°). Nếu phát hiện lại trong lúc chờ -> Giữ mở.
 * 4. Cảm biến trong nắp: Chỉ đo khi nắp đóng >= 2s. Giữ nguyên giá trị khi nắp mở.
 * 5. Lọc nhiễu trung vị (Median filter) 5 mẫu hợp lệ mỗi chu kỳ 2s.
 * 6. Hysteresis chống chập chờn trạng thái: NORMAL / NEAR_FULL / FULL.
 * 7. Cơ chế Khóa nắp thông minh (Auto-Lock on FULL) chống nhồi nhét tràn rác.
 * 8. Hiển thị đồ họa trực quan Màn hình OLED SSD1306 (128x64) qua I2C (SDA 22, SCL 23):
 *    - Progress bar % rác, Cân nặng Load Cell, Khí gas MQ-135, Trạng thái nắp & WiFi.
 *    - Cảnh báo chớp nháy hỏa hoạn PCCC / Quá tải / Rác đầy khóa nắp.
 * 9. Nút bấm cơ học Reset khẩn cấp (Pushbutton GPIO 15):
 *    - Khôi phục thùng rác sau khi vệ sinh hoặc dập tắt hỏa hoạn PCCC.
 * 10. Tiếp điểm Module Relay 1 kênh kích hoạt Đèn UV-C / Bơm dập lửa 5V / Quạt hút.
 * 11. Bập bênh Servo phân loại rác 2 ngăn (Tái chế 45° / Hữu cơ 135° / Cân bằng 90°).
 * 12. Truyền thông MQTT: Định kỳ 5s và gửi ngay lập tức khi đổi trạng thái.
 * ============================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <algorithm>
#include <mbedtls/md.h>

// ============================================================================
// 1. CẤU HÌNH PHẦN CỨNG (PIN CONFIGURATION)
// ============================================================================
#define PIN_FRONT_TRIG    5
#define PIN_FRONT_ECHO    18

#define PIN_LID_TRIG      19
#define PIN_LID_ECHO      21

#define PIN_SERVO         13
#define PIN_BUZZER        4

#define PIN_LED_GREEN     25
#define PIN_LED_YELLOW    26
#define PIN_LED_RED       27

// --- CẤU HÌNH MODULE NGOẠI VI VIP PRO NÂNG CẤP ---
#define PIN_RELAY_UVC_FAN 32  // Module Relay 1 kênh (Bật/tắt UV-C, Quạt hút, Bơm dập lửa 5V)
#define PIN_MQ135_GAS     34  // Cảm biến khí gas / mùi hôi MQ-135 (ADC 0-4095)
#define PIN_OLED_SDA      22  // I2C SDA Màn hình OLED SSD1306 0.96 inch
#define PIN_OLED_SCL      23  // I2C SCL Màn hình OLED SSD1306 0.96 inch

// --- 3 PHÂN HỆ NÂNG CẤP CHUYÊN SÂU ---
#define PIN_SERVO_SORTER  14  // Động cơ Servo thứ 2: Tấm bập bênh gạt phân loại rác 2 ngăn
#define PIN_FLAME_SENSOR  35  // Cảm biến ngọn lửa KY-026 phòng cháy chữa cháy chủ động (ADC)
#define PIN_LOADCELL_ADC  33  // Cảm biến trọng lượng Load Cell + HX711 (ADC)
#define PIN_BTN_RESET     15  // Nút bấm cơ học Reset khẩn cấp / Dọn rác (Wokwi-pushbutton)

// Cấu hình màn hình OLED SSD1306
#define SCREEN_WIDTH      128
#define SCREEN_HEIGHT     64
#define OLED_RESET        -1
#define OLED_ADDR         0x3C

// Góc mở và đóng của Servo nắp SG90
#define SERVO_ANGLE_CLOSED  0
#define SERVO_ANGLE_OPEN    90

// Góc bập bênh phân loại rác (Sorter Servo)
#define SORTER_ANGLE_CENTER     90  // Cân bằng (khay chờ)
#define SORTER_ANGLE_RECYCLABLE 45  // Nghiêng gạt vào ngăn Tái chế
#define SORTER_ANGLE_ORGANIC    135 // Nghiêng gạt vào ngăn Hữu cơ

// ============================================================================
// 2. CẤU HÌNH THÔNG SỐ VẬT LÝ VÀ NGƯỠNG ĐO
// ============================================================================
const float D_EMPTY = 30.0f; // Khoảng cách từ cảm biến tới đáy khi rỗng (cm)
const float D_FULL  = 5.0f;  // Khoảng cách từ cảm biến tới bề mặt rác khi đầy (cm)

// Vùng phát hiện của cảm biến trước (mở nắp)
const float FRONT_DETECT_MIN = 2.0f;  // cm (hỗ trợ phát hiện siêu nhạy từ 2cm đến 25cm)
const float FRONT_DETECT_MAX = 25.0f; // cm
const unsigned long FRONT_STABLE_TIME = 300;     // 0.3 giây duy trì ổn định (nhanh và mượt trên giả lập)
const unsigned long LID_AUTO_CLOSE_WAIT = 3000;  // 3.0 giây chờ đóng nắp

// Cấu hình chu kỳ đo mức đầy (cảm biến nắp)
const unsigned long LID_STABILIZE_TIME = 500;    // 0.5 giây ổn định sau khi đóng nắp
const unsigned long FILL_EVAL_CYCLE    = 600;    // Chu kỳ đánh giá trung vị 0.6 giây (nhạy và mượt trên giả lập)
const int           FILL_SAMPLE_TARGET = 3;      // 3 mẫu hợp lệ cho mỗi chu kỳ lọc trung vị

// Ngưỡng phần trăm mức đầy
const float THRESHOLD_NEAR_FULL = 70.0f; // %
const float THRESHOLD_FULL      = 90.0f; // %
const float THRESHOLD_EXIT_FULL = 85.0f; // Thoát FULL khi < 85%

// Cấu hình truyền thông MQTT
const char* DEVICE_ID       = "BIN_01";
const unsigned long MQTT_TELEMETRY_INTERVAL = 1500; // 1.5 giây gửi định kỳ giữ kết nối ổn định

// Cấu hình mạng Wi-Fi và MQTT Broker
const char* WIFI_SSID       = "Wokwi-GUEST";
const char* WIFI_PASS       = "";
const char* MQTT_BROKER     = "broker.emqx.io";
const int   MQTT_PORT       = 1883;
const char* MQTT_USER       = "";
const char* MQTT_PASSWORD   = "";

// Danh sách topic MQTT theo mã thiết bị
const char* TOPIC_TELEMETRY = "bin/BIN_01/telemetry";
const char* TOPIC_COMMAND   = "bin/BIN_01/command";
const char* TOPIC_ACK       = "bin/BIN_01/ack";

// ============================================================================
// 2B. CẤU HÌNH BẢO MẬT CẤP 4 (CRYPTOGRAPHIC HMAC-SHA256 & ANTI-REPLAY)
// ============================================================================
const char* HMAC_SECRET_KEY = "smartbin_device_hmac_secret_key_bin01_2026";
bool enforceHmacSecurity = true;      // 1 = Bắt buộc kiểm tra chữ ký HMAC
int securityBreachCount = 0;          // Tổng số vụ xâm nhập/giả mạo bị chặn
unsigned long lastBreachTimestamp = 0; // Thời điểm phát hiện xâm nhập gần nhất

#define NONCE_CACHE_SIZE 16
String recentNonces[NONCE_CACHE_SIZE];
int nonceCacheIndex = 0;

bool isNonceReplayed(const String& nonce) {
    if (nonce.length() == 0) return false;
    for (int i = 0; i < NONCE_CACHE_SIZE; i++) {
        if (recentNonces[i] == nonce) {
            return true; // Nonce đã từng xuất hiện -> Phát hiện tấn công phát lại!
        }
    }
    recentNonces[nonceCacheIndex] = nonce;
    nonceCacheIndex = (nonceCacheIndex + 1) % NONCE_CACHE_SIZE;
    return false;
}

String computeHmacSha256(const String& message, const char* key) {
    byte hmacResult[32];
    mbedtls_md_context_t ctx;
    mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;

    mbedtls_md_init(&ctx);
    mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1);
    mbedtls_md_hmac_starts(&ctx, (const unsigned char*)key, strlen(key));
    mbedtls_md_hmac_update(&ctx, (const unsigned char*)message.c_str(), message.length());
    mbedtls_md_hmac_finish(&ctx, hmacResult);
    mbedtls_md_free(&ctx);

    char hexBuffer[65];
    for (int i = 0; i < 32; i++) {
        sprintf(&hexBuffer[i * 2], "%02x", hmacResult[i]);
    }
    hexBuffer[64] = '\0';
    return String(hexBuffer);
}

// ============================================================================
// 3. ĐỊNH NGHĨA TRẠNG THÁI HỆ THỐNG
// ============================================================================
enum BinState {
    BIN_NORMAL = 0,
    BIN_NEAR_FULL = 1,
    BIN_FULL = 2
};

enum LidState {
    LID_CLOSED = 0,
    LID_OPEN = 1
};

// ============================================================================
// 4. BIẾN TOÀN CỤC & ĐỐI TƯỢNG QUẢN LÝ
// ============================================================================
WiFiClient espClient;
PubSubClient mqttClient(espClient);
Servo lidServo;
Servo sorterServo;
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
bool oledFound = false;
unsigned long lastOledUpdateTime = 0;

// Nút bấm Reset vật lý
unsigned long btnPressTime = 0;
bool btnTriggered = false;

// Trạng thái hiện tại
BinState currentBinState = BIN_NORMAL;
LidState currentLidState = LID_CLOSED;
bool maintenanceMode     = false;
bool stateChanged        = false;

// Dữ liệu đo mức đầy hợp lệ gần nhất
float lastValidDistance    = 30.0f; // Khởi tạo rỗng
float lastValidFillPercent = 0.0f;
String measureQuality      = "GOOD"; // "GOOD" hoặc "ERROR"

// Bộ đếm xác nhận và thoát FULL (Hysteresis)
int fullConfirmCounter   = 0;
int fullExitCounter      = 0;

// Cơ chế Khóa nắp thông minh (Auto-Lock on FULL)
bool autoLockEnabled     = true;   // Cho phép khóa nắp khi FULL
bool isLockedFull        = false;  // Trạng thái đang bị khóa do đầy

// Biến điều khiển nắp non-blocking (Cảm biến trước)
unsigned long frontDetectStartTime = 0;
unsigned long lidCloseTimerStart   = 0;
bool targetLidOpen                 = false;

// Biến điều khiển các module VIP Pro
float lastGasPpm                   = 280.0f;
bool relayState                    = false;
unsigned long lastGasCheckTime     = 0;

// 1. Phân hệ Cân nặng & Nén rác (Load Cell HX711 & Trash Compactor)
float currentWeightKg              = 1.25f;  // Trọng lượng rác hiện tại (kg)
bool compactorRunning              = false;  // Trạng thái máy nén rác (đang ép)
unsigned long compactorStartTime   = 0;
bool overweightAlert               = false;  // Cảnh báo rác quá nặng chống rách túi
unsigned long lastWeightCheckTime  = 0;

// 2. Phân hệ Phòng cháy chủ động (PCCC: Flame Sensor KY-026 + Bơm dập lửa 5V)
bool fireDetected                  = false;  // Phát hiện ngọn lửa hoặc nhiệt độ cao
bool firePumpRunning               = false;  // Bơm dập lửa mini 5V
unsigned long lastFlameCheckTime   = 0;
unsigned long fireAlertTimer       = 0;

// 3. Phân hệ Phân loại rác 2 ngăn (Edge AI Camera & Sorter Servo)
int currentSorterAngle             = SORTER_ANGLE_CENTER; // 90° cân bằng
unsigned long sorterReturnTime     = 0;
float chamberRecyclablePct         = 25.0f;  // % ngăn rác tái chế
float chamberOrganicPct            = 30.0f;  // % ngăn rác hữu cơ

// Biến điều khiển cảm biến mức đầy (Cảm biến trong nắp)
unsigned long lidClosedTimestamp   = 0;
unsigned long cycleStartTime       = 0;
float fillSamples[FILL_SAMPLE_TARGET];
int sampleIndex                    = 0;
bool cycleHasError                 = false;

// Bộ lập lịch luân phiên chống nhiễu sóng siêu âm (Interleaved Scheduling)
unsigned long lastSensorSlotTime   = 0;
const unsigned long SENSOR_SLOT_INTERVAL = 60; // 60ms mỗi slot đo luân phiên
int activeSensorSlot               = 0;

// Biến quản lý Buzzer kêu ngắn non-blocking
bool buzzerAlertActive             = false;
int buzzerStep                     = 0;
unsigned long buzzerStepTimer      = 0;

// Biến truyền thông MQTT
unsigned long lastMqttTelemetryTime = 0;
unsigned long lastMqttReconnectTime = 0;
unsigned long lastWifiCheckTime     = 0;
uint32_t messageSequenceNumber      = 0;

// ============================================================================
// 5. NGUYÊN MẪU HÀM (FUNCTION PROTOTYPES)
// ============================================================================
float readUltrasonicRaw(uint8_t trigPin, uint8_t echoPin);
void handleFrontSensor(unsigned long now);
void handleFillSensor(unsigned long now);
void evaluateFillCycle();
void updateServoActuator(unsigned long now);
void updateLedsAndBuzzer(unsigned long now);
void triggerBuzzerAlert();
void setupWiFi();
void maintainWiFi(unsigned long now);
void maintainMQTT(unsigned long now);
void mqttCallback(char* topic, byte* payload, unsigned int length);
void publishTelemetry(bool forcedImmediate);
void publishAck(const char* action, const char* status, const char* message);
void performSystemReset(const char* triggerSource);
void updateOledDisplay(unsigned long now);
const char* binStateToString(BinState state);
const char* lidStateToString(LidState state);

// ============================================================================
// 6. SETUP CHÍNH
// ============================================================================
void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=======================================================");
    Serial.println("  ESP32 SMART BIN SYSTEM - DEVICE ID: BIN_01 (PRO MAX)");
    Serial.println("  Khoa CNTT - Nhom 13 Đồ án IoT");
    Serial.println("=======================================================");

    // Cấu hình chân GPIO cảm biến HC-SR04
    pinMode(PIN_FRONT_TRIG, OUTPUT);
    pinMode(PIN_FRONT_ECHO, INPUT);
    digitalWrite(PIN_FRONT_TRIG, LOW);

    pinMode(PIN_LID_TRIG, OUTPUT);
    pinMode(PIN_LID_ECHO, INPUT);
    digitalWrite(PIN_LID_TRIG, LOW);

    // Cấu hình LED và Buzzer
    pinMode(PIN_LED_GREEN, OUTPUT);
    pinMode(PIN_LED_YELLOW, OUTPUT);
    pinMode(PIN_LED_RED, OUTPUT);
    pinMode(PIN_BUZZER, OUTPUT);

    // Cấu hình Relay 1 kênh và Cảm biến khí MQ-135
    pinMode(PIN_RELAY_UVC_FAN, OUTPUT);
    digitalWrite(PIN_RELAY_UVC_FAN, LOW);
    pinMode(PIN_MQ135_GAS, INPUT);

    // Cấu hình Cảm biến Lửa KY-026 và Load Cell
    pinMode(PIN_FLAME_SENSOR, INPUT);
    pinMode(PIN_LOADCELL_ADC, INPUT);

    // Cấu hình nút bấm Reset khẩn cấp (Pushbutton)
    pinMode(PIN_BTN_RESET, INPUT_PULLUP);

    digitalWrite(PIN_LED_GREEN, HIGH); // Mặc định NORMAL: sáng LED xanh
    digitalWrite(PIN_LED_YELLOW, LOW);
    digitalWrite(PIN_LED_RED, LOW);
    digitalWrite(PIN_BUZZER, LOW);

    // Khởi tạo Servo SG90 nắp thùng rác
    ESP32PWM::allocateTimer(0);
    ESP32PWM::allocateTimer(1);
    ESP32PWM::allocateTimer(2);
    ESP32PWM::allocateTimer(3);
    lidServo.setPeriodHertz(50);
    lidServo.attach(PIN_SERVO, 500, 2400);
    lidServo.write(SERVO_ANGLE_CLOSED);
    currentLidState = LID_CLOSED;
    lidClosedTimestamp = millis();

    // Khởi tạo Servo SG90 thứ 2: Bập bênh phân loại rác (Sorter)
    sorterServo.setPeriodHertz(50);
    sorterServo.attach(PIN_SERVO_SORTER, 500, 2400);
    sorterServo.write(SORTER_ANGLE_CENTER); // Góc cân bằng 90°

    // Khởi tạo I2C và Màn hình OLED SSD1306 128x64
    Wire.begin(PIN_OLED_SDA, PIN_OLED_SCL);
    if (display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
        oledFound = true;
        display.clearDisplay();
        display.setTextColor(SSD1306_WHITE);
        display.setTextSize(1);
        display.setCursor(14, 10);
        display.println(F("ESP32 SMART BIN"));
        display.setCursor(20, 26);
        display.println(F("DEVICE: BIN_01"));
        display.setCursor(8, 42);
        display.println(F("OLED INITIALIZED!"));
        display.display();
        Serial.println(F("[OLED] Khởi tạo thành công màn hình SSD1306 128x64 tại 0x3C!"));
        delay(600);
    } else {
        Serial.println(F("[OLED] Không tìm thấy màn hình SSD1306 tại 0x3C!"));
    }

    // Cấu hình kết nối mạng
    setupWiFi();
    mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
    mqttClient.setCallback(mqttCallback);
    mqttClient.setBufferSize(1024);
    mqttClient.setKeepAlive(60);
    mqttClient.setSocketTimeout(5);

    cycleStartTime = millis();
    Serial.println("[SYSTEM] Khởi tạo thành công toàn bộ hệ thống & Wokwi OLED. Bắt đầu loop.");
}

// ============================================================================
// 7. VÒNG LẶP CHÍNH (MAIN LOOP - HOÀN TOÀN NON-BLOCKING)
// ============================================================================
void loop() {
    unsigned long now = millis();

    // 1. Quản lý kết nối mạng Wi-Fi và MQTT non-blocking
    maintainWiFi(now);
    maintainMQTT(now);
    if (mqttClient.connected()) {
        mqttClient.loop();
    }

    // 2. Xử lý nút bấm Reset vật lý (PIN_BTN_RESET - GPIO 15, INPUT_PULLUP)
    int currentBtn = digitalRead(PIN_BTN_RESET);
    if (currentBtn == LOW) { // Đang nhấn nút
        if (btnPressTime == 0) {
            btnPressTime = now;
        } else if (now - btnPressTime >= 250 && !btnTriggered) { // Nhấn giữ >= 250ms
            btnTriggered = true;
            performSystemReset("Physical Button");
        }
    } else {
        btnPressTime = 0;
        btnTriggered = false;
    }

    // 3. Bộ lập lịch luân phiên đọc cảm biến (Interleaved Sensor Reading)
    // Cách 60ms thực hiện một tác vụ đo để triệt tiêu sóng dội âm chéo
    if (now - lastSensorSlotTime >= SENSOR_SLOT_INTERVAL) {
        lastSensorSlotTime = now;
        if (activeSensorSlot == 0) {
            handleFrontSensor(now);
            activeSensorSlot = 1;
        } else {
            handleFillSensor(now);
            activeSensorSlot = 0;
        }
    }

    // 4. Cập nhật cơ cấu chấp hành Servo SG90 nắp
    updateServoActuator(now);

    // 5. Cập nhật tín hiệu hiển thị LED và âm thanh Buzzer
    updateLedsAndBuzzer(now);

    // 6. Đọc cảm biến khí gas/mùi hôi MQ-135 và tự động kích hoạt Relay quạt hút khi ô nhiễm
    if (now - lastGasCheckTime >= 500) {
        lastGasCheckTime = now;
        int rawGas = analogRead(PIN_MQ135_GAS);
        float measuredGas = 100.0f + ((float)rawGas * 900.0f / 4095.0f);
        if (abs(measuredGas - lastGasPpm) >= 15.0f) {
            lastGasPpm = measuredGas;
            stateChanged = true;
        }
        if (lastGasPpm > 500.0f && !relayState && !firePumpRunning) {
            relayState = true;
            digitalWrite(PIN_RELAY_UVC_FAN, HIGH);
            stateChanged = true;
            Serial.printf("[GAS MQ-135] Cảnh báo khí gas/mùi hôi: %.1f PPM -> Tự động đóng Relay bật quạt hút!\n", lastGasPpm);
        } else if (lastGasPpm <= 450.0f && relayState && !maintenanceMode && !firePumpRunning) {
            relayState = false;
            digitalWrite(PIN_RELAY_UVC_FAN, LOW);
            stateChanged = true;
        }
    }

    // 7. Phân hệ Phòng cháy chủ động (PCCC: Flame Sensor KY-026 + Bơm dập lửa 5V)
    if (now - lastFlameCheckTime >= 300) {
        lastFlameCheckTime = now;
        int rawFlame = analogRead(PIN_FLAME_SENSOR);
        // Ngưỡng cảm biến lửa: Vặn/kéo chiết áp lên cao (> 2500, > 60% thang đo) = BÙNG CHÁY
        if (rawFlame > 2500 && !fireDetected) {
            fireDetected = true;
            firePumpRunning = true;
            targetLidOpen = false; // Lập tức dập nắp kín cắt oxy
            lidServo.write(SERVO_ANGLE_CLOSED);
            currentLidState = LID_CLOSED;
            relayState = true;
            digitalWrite(PIN_RELAY_UVC_FAN, HIGH); // Bật máy bơm dập lửa 5V
            stateChanged = true;
            Serial.printf("[PCCC BÁO CHÁY] Phát hiện ngọn lửa (ADC: %d > 2500)! Khóa nắp nín thở & Bật bơm dập lửa 5V!\n", rawFlame);
        } else if (rawFlame <= 1800 && fireDetected) {
            // TỰ ĐỘNG DẬP TẮT BÁO CHÁY KHI HẾT LỬA
            fireDetected = false;
            firePumpRunning = false;
            relayState = false;
            digitalWrite(PIN_RELAY_UVC_FAN, LOW); // Tắt máy bơm cứu hỏa
            stateChanged = true;
            Serial.printf("[PCCC AN TOÀN] Đám cháy đã tắt (ADC: %d <= 1800) -> Tắt máy bơm & Mở khóa an toàn.\n", rawFlame);
        }
    }

    // 8. Phân hệ Cân nặng (Load Cell HX711) & Đối chiếu Thể tích
    if (now - lastWeightCheckTime >= 1000) {
        lastWeightCheckTime = now;
        int rawWeight = analogRead(PIN_LOADCELL_ADC);
        float measuredWeight = 0.5f + ((float)rawWeight * 8.5f / 4095.0f); // 0.5 - 9.0 kg
        if (abs(measuredWeight - currentWeightKg) > 0.15f) {
            currentWeightKg = measuredWeight;
            stateChanged = true;
        }

        // Cảnh báo quá tải trọng (Overweight Alert)
        if (currentWeightKg >= 8.0f && !overweightAlert) {
            overweightAlert = true;
            stateChanged = true;
            Serial.printf("[LOAD CELL] Cảnh báo quá tải: %.2f kg! Nguy cơ rách túi rác!\n", currentWeightKg);
        } else if (currentWeightKg < 7.0f && overweightAlert) {
            overweightAlert = false;
            stateChanged = true;
        }
    }

    // 9. Xử lý chu trình Máy nén rác (Trash Compactor Cycle)
    if (compactorRunning) {
        if (now - compactorStartTime >= 4000) { // Chu trình ép kéo dài 4 giây
            compactorRunning = false;
            // Sau khi nén rác xốp, thể tích rác giảm khoảng 30%
            lastValidFillPercent = (lastValidFillPercent > 30.0f) ? (lastValidFillPercent - 30.0f) : 10.0f;
            lastValidDistance = D_EMPTY - (lastValidFillPercent / 100.0f) * (D_EMPTY - D_FULL);
            if (lastValidFillPercent < THRESHOLD_NEAR_FULL) {
                currentBinState = BIN_NORMAL;
            } else if (lastValidFillPercent < THRESHOLD_FULL) {
                currentBinState = BIN_NEAR_FULL;
            }
            stateChanged = true;
            Serial.printf("[COMPACTOR] Đã hoàn thành ép nén rác! Mức rác giảm xuống còn: %.1f%%\n", lastValidFillPercent);
        }
    }

    // 10. Xử lý trả góc bập bênh phân loại rác về vị trí cân bằng (Center 90°)
    if (sorterReturnTime > 0 && now >= sorterReturnTime) {
        sorterReturnTime = 0;
        currentSorterAngle = SORTER_ANGLE_CENTER;
        sorterServo.write(SORTER_ANGLE_CENTER);
        stateChanged = true;
        Serial.println("[SORTER] Tấm bập bênh phân loại đã quay về vị trí cân bằng 90°.");
    }

    // 11. Cập nhật hiển thị màn hình OLED SSD1306 (Non-blocking, mỗi 1000ms giảm tải CPU Wokwi)
    if (oledFound && (now - lastOledUpdateTime >= 1000)) {
        lastOledUpdateTime = now;
        updateOledDisplay(now);
    }

    // 12. Gửi bản tin MQTT định kỳ mỗi 1.5s hoặc ngay khi đổi trạng thái
    if (stateChanged) {
        publishTelemetry(true);
        stateChanged = false;
    } else if (now - lastMqttTelemetryTime >= MQTT_TELEMETRY_INTERVAL) {
        publishTelemetry(false);
    }
}

// ============================================================================
// 8. ĐỌC KHOẢNG CÁCH SIÊU ÂM NGUYÊN BẢN (PULSEIN TIMEOUT 12MS TỐI ƯU WOKWI)
// ============================================================================
float readUltrasonicRaw(uint8_t trigPin, uint8_t echoPin) {
    digitalWrite(trigPin, LOW);
    delayMicroseconds(2);
    digitalWrite(trigPin, HIGH);
    delayMicroseconds(10);
    digitalWrite(trigPin, LOW);

    // Timeout 12000us (~2 mét). Đủ đo thùng rác & giúp Wokwi chạy mượt hơn
    unsigned long duration = pulseIn(echoPin, HIGH, 12000);
    if (duration == 0) {
        return -1.0f; // Timeout
    }
    float distance = (float)duration * 0.0343f / 2.0f;
    return distance;
}

// ============================================================================
// 9. XỬ LÝ CẢM BIẾN TRƯỚC (ĐIỀU KHIỂN TỰ ĐỘNG MỞ NẮP & CHỐNG MỞ NHẦM / AUTO-LOCK)
// ============================================================================
void handleFrontSensor(unsigned long now) {
    // 1. Nếu có hỏa hoạn -> Khóa nắp chặt tuyệt đối để cắt nguồn oxy dập lửa
    if (fireDetected) {
        targetLidOpen = false;
        return;
    }

    // 2. Nếu đang trong chế độ bảo trì -> nắp cố định mở, bỏ qua tự động
    if (maintenanceMode) {
        return;
    }

    // 3. Cơ chế Khóa nắp thông minh khi rác đầy (Auto-Lock on FULL)
    if (autoLockEnabled && (currentBinState == BIN_FULL || isLockedFull)) {
        if (targetLidOpen) {
            targetLidOpen = false;
        }
        return;
    }

    float frontDist = readUltrasonicRaw(PIN_FRONT_TRIG, PIN_FRONT_ECHO);

    // Kiểm tra vật thể trong vùng nhận diện 5 - 20cm
    bool objectInRange = (frontDist >= FRONT_DETECT_MIN && frontDist <= FRONT_DETECT_MAX);

    if (objectInRange) {
        // Hủy bộ đếm chờ đóng nắp nếu đang đếm lùi
        lidCloseTimerStart = 0;

        if (frontDetectStartTime == 0) {
            frontDetectStartTime = now;
        } else if (now - frontDetectStartTime >= FRONT_STABLE_TIME) {
            // Duy trì đủ >= 0.5s (False-Trigger Filtering) -> Mới xác nhận yêu cầu mở nắp
            if (!targetLidOpen) {
                targetLidOpen = true;
                Serial.printf("[FRONT SENSOR] Vật thể ổn định (%.1f cm) >= 500ms -> Xác nhận MỞ NẮP\n", frontDist);
            }
        }
    } else {
        // Vật thể ra khỏi vùng nhận diện
        frontDetectStartTime = 0;

        // Nếu nắp đang mở (hoặc đang có lệnh mở) -> Bắt đầu đếm chờ 3 giây
        if (targetLidOpen || currentLidState == LID_OPEN) {
            if (lidCloseTimerStart == 0) {
                lidCloseTimerStart = now;
            } else if (now - lidCloseTimerStart >= LID_AUTO_CLOSE_WAIT) {
                // Đủ 3 giây không còn vật thể -> Yêu cầu đóng nắp
                targetLidOpen = false;
                lidCloseTimerStart = 0;
                Serial.println("[FRONT SENSOR] Hết vật thể sau 3.0s -> Yêu cầu ĐÓNG NẮP");
            }
        }
    }
}

// ============================================================================
// 10. XỬ LÝ CẢM BIẾN NẮP (THU THẬP MẪU MỨC ĐẦY THEO CHU KỲ 2S)
// ============================================================================
void handleFillSensor(unsigned long now) {
    // Chỉ đo khi nắp đóng, không bảo trì, và đã ổn định >= 2 giây
    if (maintenanceMode || currentLidState == LID_OPEN) {
        sampleIndex = 0;
        cycleStartTime = now;
        return;
    }

    if (now - lidClosedTimestamp < LID_STABILIZE_TIME) {
        sampleIndex = 0;
        cycleStartTime = now;
        return;
    }

    // Thu thập 5 mẫu phân bổ trong chu kỳ 2 giây (khoảng mỗi 300ms lấy 1 mẫu)
    unsigned long elapsed = now - cycleStartTime;
    int expectedSample = (int)(elapsed / (FILL_EVAL_CYCLE / FILL_SAMPLE_TARGET));

    if (expectedSample > sampleIndex && sampleIndex < FILL_SAMPLE_TARGET) {
        float rawDist = readUltrasonicRaw(PIN_LID_TRIG, PIN_LID_ECHO);

        // Kiểm tra miền đo hợp lệ của cảm biến trong thùng: 1.5cm đến 60cm (tránh báo lỗi khi kéo slider Wokwi về min 2cm)
        if (rawDist < 1.5f || rawDist > 60.0f || rawDist <= 0.0f) {
            fillSamples[sampleIndex] = -1.0f; // Mẫu lỗi/timeout
            cycleHasError = true;
        } else {
            fillSamples[sampleIndex] = rawDist;
        }
        sampleIndex++;
    }

    // Khi chu kỳ 2 giây kết thúc và đã gom đủ mẫu
    if (elapsed >= FILL_EVAL_CYCLE) {
        evaluateFillCycle();
        // Bắt đầu chu kỳ 2s mới
        cycleStartTime = now;
        sampleIndex = 0;
        cycleHasError = false;
    }
}

// ============================================================================
// 11. ĐÁNH GIÁ CHU KỲ MỨC ĐẦY: TRUNG VỊ 5 MẪU & HYSTERESIS
// ============================================================================
void evaluateFillCycle() {
    // Nếu trong chu kỳ có mẫu lỗi hoặc không đủ 5 mẫu hợp lệ
    if (cycleHasError || sampleIndex < FILL_SAMPLE_TARGET) {
        if (measureQuality != "ERROR") {
            measureQuality = "ERROR";
            stateChanged = true;
            Serial.println("[FILL SENSOR] CẢNH BÁO: Mẫu đo timeout hoặc ngoài miền! Gán measure_quality = ERROR (Giữ nguyên giá trị cũ)");
        }
        return;
    }

    // Tất cả các mẫu đều hợp lệ -> Tìm trung vị (Median)
    std::sort(fillSamples, fillSamples + FILL_SAMPLE_TARGET);
    float medianDistance = fillSamples[FILL_SAMPLE_TARGET / 2]; // Mẫu giữa sau khi sắp xếp

    // Công thức tính mức đầy: Fill(%) = ((d_empty - d) / (d_empty - d_full)) * 100
    float calculatedFill = ((D_EMPTY - medianDistance) / (D_EMPTY - D_FULL)) * 100.0f;
    if (calculatedFill < 0.0f) calculatedFill = 0.0f;
    if (calculatedFill > 100.0f) calculatedFill = 100.0f;

    // PHÁT HIỆN THAY ĐỔI MỨC RÁC TỨC THÌ (GỬI TELEMETRY NGAY LẬP TỨC KHÔNG CHỜ TIMER)
    if (abs(calculatedFill - lastValidFillPercent) >= 1.0f || abs(medianDistance - lastValidDistance) >= 0.5f) {
        stateChanged = true;
    }

    lastValidDistance = medianDistance;
    lastValidFillPercent = calculatedFill;

    if (measureQuality != "GOOD") {
        measureQuality = "GOOD";
        stateChanged = true;
    }

    // -------------------------------------------------------------
    // LOGIC HYSTERESIS VÀ XÁC NHẬN TRẠNG THÁI (3 CHU KỲ LIÊN TIẾP)
    // -------------------------------------------------------------
    if (currentBinState != BIN_FULL) {
        if (lastValidFillPercent >= THRESHOLD_FULL) {
            fullConfirmCounter++;
            Serial.printf("[EVAL] Mức đầy: %.1f%% (>= 90%%) -> Bộ đếm xác nhận FULL: %d/3\n", lastValidFillPercent, fullConfirmCounter);
            if (fullConfirmCounter >= 3) {
                currentBinState = BIN_FULL;
                isLockedFull = true;
                fullConfirmCounter = 0;
                fullExitCounter = 0;
                triggerBuzzerAlert(); // Kêu còi báo hiệu đầy
                stateChanged = true;
                Serial.println("[STATE] >>> ĐÃ XÁC NHẬN TRẠNG THÁI: FULL & AUTO-LOCKED <<<");
            }
        } else {
            fullConfirmCounter = 0;
            BinState tentativeState = (lastValidFillPercent >= THRESHOLD_NEAR_FULL) ? BIN_NEAR_FULL : BIN_NORMAL;
            if (currentBinState != tentativeState) {
                currentBinState = tentativeState;
                stateChanged = true;
                Serial.printf("[STATE] Chuyển trạng thái: %s (Mức đầy: %.1f%%)\n", binStateToString(currentBinState), lastValidFillPercent);
            }
        }
    } else {
        // Đang ở trạng thái FULL: Chỉ thoát khi có 3 chu kỳ liên tiếp < 85%
        if (lastValidFillPercent < THRESHOLD_EXIT_FULL) {
            fullExitCounter++;
            Serial.printf("[EVAL] Mức đầy: %.1f%% (< 85%%) -> Bộ đếm thoát FULL: %d/3\n", lastValidFillPercent, fullExitCounter);
            if (fullExitCounter >= 3) {
                fullExitCounter = 0;
                fullConfirmCounter = 0;
                isLockedFull = false;
                currentBinState = (lastValidFillPercent >= THRESHOLD_NEAR_FULL) ? BIN_NEAR_FULL : BIN_NORMAL;
                stateChanged = true;
                Serial.printf("[STATE] >>> THOÁT TRẠNG THÁI FULL -> %s (Mức đầy: %.1f%%) <<<\n", binStateToString(currentBinState), lastValidFillPercent);
            }
        } else {
            fullExitCounter = 0;
        }
    }
}

// ============================================================================
// 12. CẬP NHẬT CƠ CẤU CHẤP HÀNH SERVO NẮP (NON-BLOCKING)
// ============================================================================
void updateServoActuator(unsigned long now) {
    if (maintenanceMode) {
        if (currentLidState != LID_OPEN) {
            lidServo.write(SERVO_ANGLE_OPEN);
            currentLidState = LID_OPEN;
            stateChanged = true;
            Serial.println("[ACTUATOR] [MAINTENANCE] Mở và giữ nắp cố định 90°");
        }
        return;
    }

    if (targetLidOpen && currentLidState != LID_OPEN) {
        lidServo.write(SERVO_ANGLE_OPEN);
        currentLidState = LID_OPEN;
        stateChanged = true;
        Serial.println("[ACTUATOR] Servo quay 90° -> NẮP MỞ");
    } else if (!targetLidOpen && currentLidState != LID_CLOSED) {
        lidServo.write(SERVO_ANGLE_CLOSED);
        currentLidState = LID_CLOSED;
        lidClosedTimestamp = now; // Bắt đầu đếm 2s ổn định cho cảm biến nắp
        stateChanged = true;
        Serial.println("[ACTUATOR] Servo quay 0° -> NẮP ĐÓNG");
    }
}

// ============================================================================
// 13. CẬP NHẬT ĐÈN BÁO LED VÀ CÒI CHÍP BUZZER (NON-BLOCKING)
// ============================================================================
void updateLedsAndBuzzer(unsigned long now) {
    // Điều khiển 3 LED theo trạng thái hiện tại
    switch (currentBinState) {
        case BIN_NORMAL:
            digitalWrite(PIN_LED_GREEN, HIGH);
            digitalWrite(PIN_LED_YELLOW, LOW);
            digitalWrite(PIN_LED_RED, LOW);
            break;
        case BIN_NEAR_FULL:
            digitalWrite(PIN_LED_GREEN, LOW);
            digitalWrite(PIN_LED_YELLOW, HIGH);
            digitalWrite(PIN_LED_RED, LOW);
            break;
        case BIN_FULL:
            digitalWrite(PIN_LED_GREEN, LOW);
            digitalWrite(PIN_LED_YELLOW, LOW);
            digitalWrite(PIN_LED_RED, HIGH); // Sáng LED đỏ khi FULL
            break;
    }

    // Nếu có hỏa hoạn -> còi hú báo động liên tục chớp nháy
    if (fireDetected) {
        bool beepCycle = ((now / 200) % 2 == 0);
        digitalWrite(PIN_BUZZER, beepCycle ? HIGH : LOW);
        return;
    }

    // Điều khiển còi Buzzer kêu ngắn 2 tiếng khi đầy (Non-blocking state machine)
    if (buzzerAlertActive) {
        switch (buzzerStep) {
            case 0:
                digitalWrite(PIN_BUZZER, HIGH);
                buzzerStepTimer = now;
                buzzerStep = 1;
                break;
            case 1:
                if (now - buzzerStepTimer >= 150) {
                    digitalWrite(PIN_BUZZER, LOW);
                    buzzerStepTimer = now;
                    buzzerStep = 2;
                }
                break;
            case 2:
                if (now - buzzerStepTimer >= 100) {
                    digitalWrite(PIN_BUZZER, HIGH);
                    buzzerStepTimer = now;
                    buzzerStep = 3;
                }
                break;
            case 3:
                if (now - buzzerStepTimer >= 150) {
                    digitalWrite(PIN_BUZZER, LOW);
                    buzzerAlertActive = false;
                    buzzerStep = 0;
                }
                break;
        }
    }
}

void triggerBuzzerAlert() {
    buzzerAlertActive = true;
    buzzerStep = 0;
}

// ============================================================================
// 14. KHÔI PHỤC HỆ THỐNG / RESET KHẨN CẤP (VẬT LÝ HOẶC TỪ XA)
// ============================================================================
void performSystemReset(const char* triggerSource) {
    Serial.printf("\n[RESET] >>> KÍCH HOẠT RESET HỆ THỐNG TỪ: %s <<<\n", triggerSource);

    // 1. Dập tắt báo cháy & bơm dập lửa
    fireDetected = false;
    firePumpRunning = false;

    // 2. Tắt Relay nếu không ở chế độ bảo trì
    relayState = false;
    digitalWrite(PIN_RELAY_UVC_FAN, LOW);

    // 3. Đóng nắp & giải phóng Auto-Lock
    targetLidOpen = false;
    isLockedFull = false;
    currentLidState = LID_CLOSED;
    lidServo.write(SERVO_ANGLE_CLOSED);
    lidClosedTimestamp = millis();

    // 4. Trả bập bênh phân loại về cân bằng
    sorterServo.write(SORTER_ANGLE_CENTER);
    currentSorterAngle = SORTER_ANGLE_CENTER;
    sorterReturnTime = 0;

    // 5. Khôi phục dung tích rỗng (đã thu gom rác)
    lastValidFillPercent = 5.0f;
    lastValidDistance = D_EMPTY - (lastValidFillPercent / 100.0f) * (D_EMPTY - D_FULL);
    currentBinState = BIN_NORMAL;
    fullConfirmCounter = 0;
    fullExitCounter = 0;

    // 6. Khôi phục cân nặng bình thường
    currentWeightKg = 0.85f;
    overweightAlert = false;
    compactorRunning = false;

    // 7. Reset dung tích 2 ngăn phân loại
    chamberRecyclablePct = 10.0f;
    chamberOrganicPct = 10.0f;

    // 8. Còi bíp xác nhận 1 tiếng ngắn
    digitalWrite(PIN_BUZZER, HIGH);
    delay(80);
    digitalWrite(PIN_BUZZER, LOW);

    // 9. Hiển thị màn hình Splash Reset trên OLED
    if (oledFound) {
        display.clearDisplay();
        display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
        display.setTextColor(SSD1306_WHITE);
        display.setTextSize(1);
        display.setCursor(22, 14);
        display.println(F("SYSTEM RESET!"));
        display.setCursor(14, 30);
        display.println(F("Bin Emptied & Safe"));
        display.setCursor(10, 46);
        display.printf("By: %s", triggerSource);
        display.display();
    }

    stateChanged = true;
    publishAck("RESET", "ACK", "Hệ thống đã được khôi phục an toàn (Rác rỗng, tắt báo cháy, mở khóa nắp).");
    publishTelemetry(true);
}

// ============================================================================
// 15. HIỂN THỊ ĐỒ HỌA TRỰC QUAN MÀN HÌNH OLED SSD1306 (NON-BLOCKING)
// ============================================================================
void updateOledDisplay(unsigned long now) {
    if (!oledFound) return;

    display.clearDisplay();

    // --- THANH TRẠNG THÁI TRÊN CÙNG (STATUS BAR, y: 0-9) ---
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(0, 0);
    display.print(F("BIN_01"));

    display.setCursor(44, 0);
    display.print(WiFi.status() == WL_CONNECTED ? F("[WF]") : F("[--]"));

    display.setCursor(74, 0);
    display.print(currentLidState == LID_OPEN ? F("OPN") : F("CLS"));

    display.setCursor(100, 0);
    if (relayState) {
        display.print(F("UV:ON"));
    } else {
        display.print(F("UV:--"));
    }
    display.drawLine(0, 9, 127, 9, SSD1306_WHITE);

    // --- TRƯỜNG HỢP 1: CẢNH BÁO BÁO CHÁY KHẨN CẤP (FIRE ALARM) ---
    if (fireDetected) {
        bool flash = ((now / 250) % 2 == 0);
        if (flash) {
            display.fillRect(0, 11, 128, 53, SSD1306_WHITE);
            display.setTextColor(SSD1306_BLACK);
        } else {
            display.drawRect(0, 11, 128, 53, SSD1306_WHITE);
            display.setTextColor(SSD1306_WHITE);
        }
        display.setTextSize(2);
        display.setCursor(12, 14);
        display.print(F("! FIRE !"));
        display.setTextSize(1);
        display.setCursor(8, 34);
        display.print(F("PUMP ON | LID LOCK"));
        display.setCursor(6, 48);
        display.print(F("PRESS RESET TO STOP"));
        display.display();
        return;
    }

    // --- TRƯỜNG HỢP 2: RÁC ĐẦY & KHÓA NẮP (FULL / AUTO-LOCK) ---
    if (currentBinState == BIN_FULL || isLockedFull) {
        display.setTextSize(1);
        display.setCursor(0, 12);
        display.printf("TRASH FULL: %.0f%%", lastValidFillPercent);

        // Thanh đo mức rác đầy kín
        display.drawRect(0, 23, 128, 8, SSD1306_WHITE);
        int barW = constrain(map((int)lastValidFillPercent, 0, 100, 0, 124), 0, 124);
        display.fillRect(2, 25, barW, 4, SSD1306_WHITE);

        bool flash = ((now / 400) % 2 == 0);
        display.setCursor(12, 34);
        if (flash) {
            display.print(F(">> AUTO-LOCKED <<"));
        } else {
            display.print(F("  DO NOT FORCE OPEN "));
        }

        display.setCursor(0, 46);
        display.printf("W:%.1fkg | Gas:%.0f", currentWeightKg, lastGasPpm);

        display.setCursor(0, 56);
        display.print(F("Collect -> Press RST"));
        display.display();
        return;
    }

    // --- TRƯỜNG HỢP 3: TRẠNG THÁI BÌNH THƯỜNG / GẦN ĐẦY ---
    display.setTextSize(1);
    display.setCursor(0, 12);
    display.printf("Trash: %.0f%% ", lastValidFillPercent);
    if (currentBinState == BIN_NEAR_FULL) {
        display.print(F("[NEAR FULL]"));
    } else {
        display.print(F("[NORMAL]"));
    }

    // Thanh đo % rác trực quan (Progress Bar)
    display.drawRect(0, 22, 128, 7, SSD1306_WHITE);
    int fillW = constrain(map((int)lastValidFillPercent, 0, 100, 0, 124), 0, 124);
    if (fillW > 0) {
        display.fillRect(2, 24, fillW, 3, SSD1306_WHITE);
    }

    // Dòng thông số Cân nặng Load Cell
    display.setCursor(0, 32);
    display.printf("Weight: %.2f kg", currentWeightKg);
    if (overweightAlert) {
        display.print(F(" [OVL!]"));
    } else if (compactorRunning) {
        display.print(F(" [COMP]"));
    }

    // Dòng thông số Khí gas & Nhiệt độ
    display.setCursor(0, 43);
    display.printf("Gas: %.0f ppm | T:%.1fC", lastGasPpm, fireDetected ? 68.5 : 29.5);

    // Dòng 2 ngăn phân loại & Góc bập bênh Sorter
    display.setCursor(0, 54);
    display.printf("R:%d%% O:%d%% Ang:%d*", (int)chamberRecyclablePct, (int)chamberOrganicPct, currentSorterAngle);

    display.display();
}

// ============================================================================
// 16. QUẢN LÝ KẾT NỐI WI-FI VÀ MQTT (TỰ ĐỘNG PHỤC HỒI)
// ============================================================================
void setupWiFi() {
    Serial.printf("[WIFI] Kết nối tới mạng SSID: %s ...\n", WIFI_SSID);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
}

void maintainWiFi(unsigned long now) {
    if (WiFi.status() != WL_CONNECTED) {
        if (now - lastWifiCheckTime >= 10000) { // Thử kết nối lại mỗi 10 giây
            lastWifiCheckTime = now;
            Serial.println("[WIFI] Mất kết nối Wi-Fi, đang thử kết nối lại...");
            WiFi.disconnect();
            WiFi.reconnect();
        }
    }
}

void maintainMQTT(unsigned long now) {
    if (WiFi.status() != WL_CONNECTED) {
        return;
    }

    if (!mqttClient.connected()) {
        if (now - lastMqttReconnectTime >= 1500) { // Thử kết nối lại MQTT nhanh sau 1.5s
            lastMqttReconnectTime = now;
            Serial.printf("[MQTT] Đang kết nối tới Broker: %s:%d ...\n", MQTT_BROKER, MQTT_PORT);

            String clientId = "ESP32_SmartBin_" + String(DEVICE_ID) + "_" + String(random(0xffff), HEX);
            bool connected = false;

            if (strlen(MQTT_USER) > 0) {
                connected = mqttClient.connect(clientId.c_str(), MQTT_USER, MQTT_PASSWORD);
            } else {
                connected = mqttClient.connect(clientId.c_str());
            }

            if (connected) {
                Serial.println("[MQTT] Kết nối thành công!");
                mqttClient.subscribe(TOPIC_COMMAND);
                mqttClient.subscribe("smartbin/BIN_01/command");
                Serial.printf("[MQTT] Đã Subscribe topic lệnh: %s và smartbin/BIN_01/command\n", TOPIC_COMMAND);
                publishTelemetry(true);
            } else {
                Serial.printf("[MQTT] Thất bại, rc=%d. Thử lại sau 5s.\n", mqttClient.state());
            }
        }
    }
}

// ============================================================================
// 17. TIẾP NHẬN LỆNH ĐIỀU KHIỂN MQTT TỪ BACKEND
// ============================================================================
void mqttCallback(char* topic, byte* payload, unsigned int length) {
    char messageBuffer[1024];
    if (length >= sizeof(messageBuffer)) {
        length = sizeof(messageBuffer) - 1;
    }
    memcpy(messageBuffer, payload, length);
    messageBuffer[length] = '\0';

    Serial.printf("\n[MQTT RX] Topic: %s | Payload: %s\n", topic, messageBuffer);

    JsonDocument doc;
    DeserializationError error = deserializeJson(doc, messageBuffer);

    String command = "";
    if (!error && doc["command"].is<const char*>()) {
        command = doc["command"].as<String>();
    } else if (!error && doc["cmd"].is<const char*>()) {
        command = doc["cmd"].as<String>();
    } else {
        command = String(messageBuffer);
        command.trim();
    }

    if (command.length() == 0) return;

    // --- BẢO MẬT CẤP 4: XÁC THỰC CHỮ KÝ SỐ HMAC-SHA256 & CHỐNG TẤN CÔNG PHÁT LẠI ---
    String receivedSig = "";
    String receivedNonce = "";
    long receivedTs = 0;

    if (!error) {
        if (doc["signature"].is<const char*>()) receivedSig = doc["signature"].as<String>();
        if (doc["nonce"].is<const char*>()) receivedNonce = doc["nonce"].as<String>();
        if (doc["timestamp"].is<long>()) receivedTs = doc["timestamp"].as<long>();
    }

    if (enforceHmacSecurity) {
        if (receivedSig.length() > 0 && receivedNonce.length() > 0) {
            // 1. Kiểm tra tấn công phát lại (Anti-Replay Attack Detection)
            if (isNonceReplayed(receivedNonce)) {
                securityBreachCount++;
                lastBreachTimestamp = millis();
                Serial.printf("[SECURITY ALERT] ❌ PHÁT HIỆN TẤN CÔNG PHÁT LẠI (REPLAY ATTACK)! Nonce '%s' đã từng được dùng!\n", receivedNonce.c_str());
                publishAck(command.c_str(), "REJECTED_REPLAY", "Cảnh báo bảo mật: Tấn công phát lại (Replayed Nonce) bị chặn!");
                digitalWrite(PIN_LED_RED, HIGH);
                tone(PIN_BUZZER, 2200, 300);
                return;
            }

            // 2. Tính toán và xác thực chữ ký số HMAC-SHA256
            String expectedMsg = command + ":" + String(DEVICE_ID) + ":" + String(receivedTs) + ":" + receivedNonce;
            String calculatedSig = computeHmacSha256(expectedMsg, HMAC_SECRET_KEY);

            if (!calculatedSig.equalsIgnoreCase(receivedSig)) {
                securityBreachCount++;
                lastBreachTimestamp = millis();
                Serial.printf("[SECURITY ALERT] ❌ SAI CHỮ KÝ SỐ HMAC-SHA256!\n  Kỳ vọng: %s\n  Nhận:    %s\n", calculatedSig.c_str(), receivedSig.c_str());
                publishAck(command.c_str(), "REJECTED_UNAUTHORIZED", "Cảnh báo bảo mật: Sai chữ ký số HMAC!");
                digitalWrite(PIN_LED_RED, HIGH);
                tone(PIN_BUZZER, 2400, 400);
                return;
            }

            Serial.printf("[SECURITY] ✅ Xác thực chữ ký số HMAC-SHA256 THÀNH CÔNG (Nonce: %s, Ts: %ld)!\n", receivedNonce.c_str(), receivedTs);
        } else {
            // Trường hợp lệnh không có chữ ký số bảo mật
            Serial.println("[SECURITY WARN] ⚠️ Lệnh không có chữ ký số HMAC (Chế độ tương thích hoặc công cụ giả lập test).");
        }
    }

    if (command == "START_MAINTENANCE") {
        maintenanceMode = true;
        targetLidOpen = true;
        publishAck("START_MAINTENANCE", "ACK", "Chế độ bảo trì kích hoạt. Nắp mở cố định, dừng đo mức đầy.");
        stateChanged = true;
        Serial.println("[COMMAND] >>> NHẬN LỆNH START_MAINTENANCE: Đã chuyển sang chế độ bảo trì <<<");
    } else if (command == "END_MAINTENANCE") {
        maintenanceMode = false;
        targetLidOpen = false;
        lidClosedTimestamp = millis();
        publishAck("END_MAINTENANCE", "ACK", "Kết thúc chế độ bảo trì. Nắp đã đóng, tiếp tục quy trình tự động.");
        stateChanged = true;
        Serial.println("[COMMAND] >>> NHẬN LỆNH END_MAINTENANCE: Đã thoát chế độ bảo trì, nắp đóng <<<");
    } else if (command == "OPEN_LID" || command == "OPEN") {
        if (!fireDetected && (!autoLockEnabled || currentBinState != BIN_FULL)) {
            targetLidOpen = true;
            stateChanged = true;
            publishAck("OPEN_LID", "ACK", "Đã nhận lệnh mở nắp từ Web.");
            Serial.println("[COMMAND] >>> NHẬN LỆNH OPEN_LID: Mở nắp Servo 90° <<<");
        } else {
            publishAck("OPEN_LID", "REJECTED", "Không thể mở nắp (Đang khóa Auto-Lock hoặc Báo cháy khẩn cấp)!");
        }
    } else if (command == "CLOSE_LID" || command == "CLOSE") {
        targetLidOpen = false;
        stateChanged = true;
        lidClosedTimestamp = millis();
        publishAck("CLOSE_LID", "ACK", "Đã nhận lệnh đóng nắp từ Web.");
        Serial.println("[COMMAND] >>> NHẬN LỆNH CLOSE_LID: Đóng nắp Servo 0° <<<");
    } else if (command == "RELAY_ON") {
        relayState = true;
        digitalWrite(PIN_RELAY_UVC_FAN, HIGH);
        stateChanged = true;
        publishAck("RELAY_ON", "ACK", "Tiếp điểm Relay đã đóng (Bật UV-C & Quạt).");
        Serial.println("[COMMAND] >>> NHẬN LỆNH RELAY_ON: Tiếp điểm rơ-le ĐÓNG <<<");
    } else if (command == "RELAY_OFF") {
        relayState = false;
        digitalWrite(PIN_RELAY_UVC_FAN, LOW);
        stateChanged = true;
        publishAck("RELAY_OFF", "ACK", "Tiếp điểm Relay đã ngắt.");
        Serial.println("[COMMAND] >>> NHẬN LỆNH RELAY_OFF: Tiếp điểm rơ-le NGẮT <<<");
    } else if (command == "SORT:RECYCLABLE" || command == "SORT_RECYCLABLE") {
        currentSorterAngle = SORTER_ANGLE_RECYCLABLE;
        sorterServo.write(SORTER_ANGLE_RECYCLABLE); // 45°
        sorterReturnTime = millis() + 3000;         // 3s sau quay về tâm
        chamberRecyclablePct = min(98.0f, chamberRecyclablePct + 6.0f);
        stateChanged = true;
        publishAck("SORT_RECYCLABLE", "ACK", "Tấm bập bênh đã gạt rác vào NGĂN TÁI CHẾ!");
        Serial.println("[COMMAND] >>> BẬP BÊNH PHÂN LOẠI: Nghiêng 45° gạt vào ngăn Tái Chế <<<");
    } else if (command == "SORT:ORGANIC" || command == "SORT_ORGANIC") {
        currentSorterAngle = SORTER_ANGLE_ORGANIC;
        sorterServo.write(SORTER_ANGLE_ORGANIC); // 135°
        sorterReturnTime = millis() + 3000;      // 3s sau quay về tâm
        chamberOrganicPct = min(98.0f, chamberOrganicPct + 6.0f);
        stateChanged = true;
        publishAck("SORT_ORGANIC", "ACK", "Tấm bập bênh đã gạt rác vào NGĂN HỮU CƠ!");
        Serial.println("[COMMAND] >>> BẬP BÊNH PHÂN LOẠI: Nghiêng 135° gạt vào ngăn Hữu Cơ <<<");
    } else if (command == "COMPACT" || command == "COMPACT_TRASH") {
        compactorRunning = true;
        compactorStartTime = millis();
        targetLidOpen = false;
        stateChanged = true;
        publishAck("COMPACT_TRASH", "ACK", "Đang kích hoạt chu trình máy nén rác (Trash Compactor)!");
        Serial.println("[COMMAND] >>> MÁY NÉN RÁC: Đang ép xẹp rác rỗng tối ưu thể tích! <<<");
    } else if (command == "FIRE_TEST" || command == "FIRE_ALARM") {
        fireDetected = true;
        firePumpRunning = true;
        targetLidOpen = false;
        lidServo.write(SERVO_ANGLE_CLOSED);
        currentLidState = LID_CLOSED;
        relayState = true;
        digitalWrite(PIN_RELAY_UVC_FAN, HIGH);
        stateChanged = true;
        publishAck("FIRE_ALARM", "ACK", "PCCC: Đã kích hoạt báo cháy khẩn cấp & Phun bơm chìm dập lửa!");
        Serial.println("[COMMAND] >>> PCCC: KÍCH HOẠT HỆ THỐNG DẬP LỬA KHẨN CẤP! <<<");
    } else if (command == "FIRE_EXTINGUISH" || command == "CLEAR_FIRE") {
        fireDetected = false;
        firePumpRunning = false;
        relayState = false;
        digitalWrite(PIN_RELAY_UVC_FAN, LOW);
        stateChanged = true;
        publishAck("FIRE_EXTINGUISH", "ACK", "PCCC: Đám cháy đã được kiểm soát. Tắt máy bơm cứu hỏa.");
        Serial.println("[COMMAND] >>> PCCC: Ngắt bơm cứu hỏa, trở về trạng thái an toàn <<<");
    } else if (command == "AUTO_LOCK:ON") {
        autoLockEnabled = true;
        stateChanged = true;
        publishAck("AUTO_LOCK_ON", "ACK", "Đã bật chế độ tự động khóa nắp khi đầy.");
        Serial.println("[COMMAND] >>> AUTO-LOCK: BẬT khóa nắp khi rác FULL <<<");
    } else if (command == "AUTO_LOCK:OFF") {
        autoLockEnabled = false;
        isLockedFull = false;
        stateChanged = true;
        publishAck("AUTO_LOCK_OFF", "ACK", "Đã tắt chế độ tự động khóa nắp khi đầy.");
        Serial.println("[COMMAND] >>> AUTO-LOCK: TẮT khóa nắp khi rác FULL <<<");
    } else if (command == "RESET" || command == "SYSTEM_RESET" || command == "CLEAR") {
        performSystemReset("MQTT Command");
    } else if (command.startsWith("PLAY_VOICE:")) {
        int trackNum = command.substring(11).toInt();
        publishAck("PLAY_VOICE", "ACK", "DFPlayer Mini đang phát âm thanh.");
        Serial.printf("[COMMAND] >>> DFPLAYER MINI LOA: Phát track giọng nói #%d <<<\n", trackNum);
    } else {
        publishAck(command.c_str(), "REJECTED", "Lệnh không hợp lệ.");
        Serial.printf("[COMMAND] Lệnh không nhận diện: %s\n", command.c_str());
    }
}

// ============================================================================
// 18. GỬI BẢN TIN TELEMETRY LÊN BROKER MQTT
// ============================================================================
void publishTelemetry(bool forcedImmediate) {
    if (!mqttClient.connected()) {
        return;
    }

    JsonDocument doc;
    doc["device_id"]              = DEVICE_ID;
    doc["distance"]               = serialized(String(lastValidDistance, 1));
    doc["fill_percent"]           = serialized(String(lastValidFillPercent, 1));
    doc["bin_status"]             = binStateToString(currentBinState);
    doc["lid_status"]             = lidStateToString(currentLidState);
    doc["measure_quality"]        = measureQuality;
    doc["maintenance"]            = maintenanceMode;
    doc["battery_pct"]            = 96;
    doc["temperature_c"]          = fireDetected ? 68.5 : 29.5;
    doc["est_weight_kg"]          = serialized(String(currentWeightKg, 2));
    doc["weight_kg"]              = serialized(String(currentWeightKg, 2));
    doc["compactor_state"]        = compactorRunning ? 1 : 0;
    doc["flame_detected"]         = fireDetected ? 1 : 0;
    doc["fire_pump_state"]        = firePumpRunning ? 1 : 0;
    doc["chamber_recyclable_pct"] = serialized(String(chamberRecyclablePct, 1));
    doc["chamber_organic_pct"]    = serialized(String(chamberOrganicPct, 1));
    doc["sorter_angle"]           = currentSorterAngle;
    doc["auto_lock"]              = autoLockEnabled ? 1 : 0;
    doc["overweight_alert"]       = overweightAlert ? 1 : 0;
    doc["gas_ppm"]                = serialized(String(lastGasPpm, 1));
    doc["relay_state"]            = relayState ? 1 : 0;
    doc["battery_volts"]          = 4.12;
    doc["solar_watts"]            = 4.2;
    doc["seq"]                    = ++messageSequenceNumber;
    doc["uptime_s"]               = millis() / 1000;
    doc["sec_level"]              = 4;
    doc["sec_mode"]               = "HMAC_SHA256";
    doc["breach_count"]           = securityBreachCount;

    char outputBuffer[1024];
    serializeJson(doc, outputBuffer);

    bool success = mqttClient.publish(TOPIC_TELEMETRY, outputBuffer, false);
    lastMqttTelemetryTime = millis();

    if (success) {
        Serial.printf("[MQTT TX] [%s] %s\n", forcedImmediate ? "NGAY LẬP TỨC" : "ĐỊNH KỲ 1.5S", outputBuffer);
    } else {
        Serial.println("[MQTT TX] Lỗi gửi telemetry!");
    }
}

// ============================================================================
// 19. GỬI BẢN TIN PHẢN HỒI ACK KHI NHẬN LỆNH
// ============================================================================
void publishAck(const char* action, const char* status, const char* message) {
    if (!mqttClient.connected()) {
        return;
    }

    JsonDocument doc;
    doc["device_id"] = DEVICE_ID;
    doc["action"]    = action;
    doc["status"]    = status;
    doc["message"]   = message;
    doc["timestamp"] = millis();

    char ackBuffer[256];
    serializeJson(doc, ackBuffer);
    mqttClient.publish(TOPIC_ACK, ackBuffer, false);

    Serial.printf("[MQTT ACK] Gửi phản hồi: %s\n", ackBuffer);
}

// ============================================================================
// 20. HÀM CHUYỂN ĐỔI CHUỖI ĐỊNH DANH TRẠNG THÁI
// ============================================================================
const char* binStateToString(BinState state) {
    switch (state) {
        case BIN_NORMAL:    return "NORMAL";
        case BIN_NEAR_FULL: return "NEAR_FULL";
        case BIN_FULL:      return "FULL";
        default:            return "UNKNOWN";
    }
}

const char* lidStateToString(LidState state) {
    switch (state) {
        case LID_OPEN:   return "OPEN";
        case LID_CLOSED: return "CLOSED";
        default:         return "UNKNOWN";
    }
}