/**
 * ============================================================================
 * ESP32 CHÍNH - THÙNG RÁC THÔNG MINH 2 NGĂN (HỮU CƠ & VÔ CƠ) + PCCC TỰ ĐỘNG
 * Framework: Arduino (ESP32) | Non-blocking state machine (millis())
 *
 * Kết nối trực tiếp tới:
 * - ESP32-CAM qua UART2 (RX2 = GPIO 16, TX2 = GPIO 17, 115200 bps)
 *   + Gửi đi  : "CAPTURE\n"
 *   + Nhận về : "ORGANIC\n" | "INORGANIC\n" | "ERROR\n"
 * - FastAPI Server qua Wi-Fi HTTP POST: http://<SERVER_IP>:8000/telemetry
 * ============================================================================
 */

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ============================================================================
// 1. BẢNG CẤU HÌNH CHÂN GPIO (#define) - CHỈNH SỬA TẠI ĐÂY THEO SƠ ĐỒ DÂY
// Lưu ý kỹ thuật ESP32: Các chân Analog bắt buộc thuộc ADC1 (32, 33, 34, 35, 36, 39)
// để không bị xung đột phần cứng với Wi-Fi khi gửi HTTP POST!
// ============================================================================

// --- Cảm biến siêu âm HC-SR04 (2 ngăn độc lập + 1 Cảm biến người) ---
#define PIN_US_ORGANIC_TRIG     5     // Trig siêu âm Ngăn Hữu Cơ
#define PIN_US_ORGANIC_ECHO     18    // Echo siêu âm Ngăn Hữu Cơ
#define PIN_US_INORGANIC_TRIG   19    // Trig siêu âm Ngăn Vô Cơ
#define PIN_US_INORGANIC_ECHO   21    // Echo siêu âm Ngăn Vô Cơ (khớp diagram.json Wokwi)
#define PIN_US_HUMAN_TRIG       2     // Trig siêu âm Cảm biến người (2-25cm mở nắp)
#define PIN_US_HUMAN_ECHO       36    // Echo siêu âm Cảm biến người (chân VP trên DevKit V1)

// --- Màn hình OLED I2C (SSD1306 128x64, addr 0x3C) ---
#define PIN_OLED_SDA            22    // Khớp diagram.json Wokwi
#define PIN_OLED_SCL            23    // Khớp diagram.json Wokwi
#define SCREEN_WIDTH            128
#define SCREEN_HEIGHT           64
#define OLED_RESET              -1
#define OLED_I2C_ADDR           0x3C

// --- 3 Đèn LED trạng thái mức đầy ---
#define PIN_LED_GREEN           25    // NORMAL (< 70%)
#define PIN_LED_YELLOW          26    // NEAR_FULL (70% - 84%)
#define PIN_LED_RED             27    // FULL (>= 85% ở bất kỳ ngăn nào) / Cháy

// --- 2 Động cơ Servo (ESP32Servo) ---
#define PIN_SERVO_LID           13    // Servo 1: Nắp ngoài
#define PIN_SERVO_SORTER        14    // Servo 2: Tấm chia ngăn bên trong

// --- 3 Cảm biến đầu vào Analog (ADC1 - an toàn khi dùng Wi-Fi) ---
#define PIN_ANALOG_TRASH_DETECT 33    // Phát hiện vật ở miệng thùng (biến trở / IR / siêu âm analog)
#define PIN_ANALOG_GAS_MQ2      34    // Cảm biến khói / khí gas MQ-2
#define PIN_ANALOG_FLAME        35    // Cảm biến lửa / nhiệt

// --- Cơ cấu PCCC & Nút nhấn ---
#define PIN_RELAY_PUMP          32    // Relay kích bơm nước PCCC
#define PIN_BUZZER              4     // Còi cảnh báo Buzzer
#define PIN_BTN_RESET           15    // Nút bấm Reset / Tắt báo cháy PCCC (nối GND, dùng INPUT_PULLUP)

// --- Giao tiếp UART2 nối với ESP32-CAM ---
#define PIN_CAM_RX2             16    // Nối với chân TX0 (GPIO 1) của ESP32-CAM
#define PIN_CAM_TX2             17    // Nối với chân RX0 (GPIO 3) của ESP32-CAM
#define CAM_UART_BAUD           115200

// ============================================================================
// 2. CẤU HÌNH MẠNG WI-FI, MQTT WEB DASHBOARD & SERVER FASTAPI
// ============================================================================
// 1: Chạy trên Wokwi (Wi-Fi Wokwi-GUEST, đồng bộ tức thì Web Dashboard qua MQTT broker.emqx.io, giả lập CAM qua Serial)
// 0: Nạp ra mạch ESP32 thật ngoài đời (Wi-Fi thật, bắn HTTP POST /telemetry tới Server FastAPI LAN)
#define WOKWI_SIMULATION 1

#if WOKWI_SIMULATION
  #define ENABLE_MQTT_DASHBOARD 1
  #define ENABLE_HTTP_TELEMETRY 0
  const char* WIFI_SSID     = "Wokwi-GUEST";
  const char* WIFI_PASSWORD = "";
  const char* TELEMETRY_URL = "http://host.wokwi.internal:8000/telemetry";
#else
  #define ENABLE_MQTT_DASHBOARD 0
  #define ENABLE_HTTP_TELEMETRY 1
  const char* WIFI_SSID     = "TEN_WIFI_CUA_BAN";
  const char* WIFI_PASSWORD = "MAT_KHAU_WIFI_CUA_BAN";
  const char* TELEMETRY_URL = "http://192.168.1.100:8000/telemetry"; // Đổi <SERVER_IP> thành IP máy chạy FastAPI
#endif

#if ENABLE_MQTT_DASHBOARD
  #include <PubSubClient.h>
  const char* MQTT_BROKER          = "broker.emqx.io";
  const int   MQTT_PORT            = 1883;
  const char* MQTT_DEVICE_ID       = "BIN_01";
  const char* MQTT_TOPIC_TELEMETRY = "bin/BIN_01/telemetry";
  const char* MQTT_TOPIC_CMD_1     = "bin/BIN_01/command";
  const char* MQTT_TOPIC_CMD_2     = "smartbin/BIN_01/command";
  const char* MQTT_TOPIC_ACK       = "bin/BIN_01/ack";
#endif

// ============================================================================
// 3. THÔNG SỐ VẬT LÝ, GÓC SERVO & NGƯỠNG CẢM BIẾN
// ============================================================================
#define BIN_HEIGHT_CM           40.0f // Chiều cao lòng thùng 40cm
#define BIN_FULL_GAP_CM         4.0f  // Khoảng cách tối thiểu từ mặt cảm biến khi túi đầy 100%

#define FILL_NEAR_FULL_PCT      70.0f
#define FILL_FULL_PCT           85.0f

// 0: Khóa nắp khi CẢ 2 ngăn đều >= 85% | 1: Khóa ngay khi có ÍT NHẤT 1 ngăn >= 85%
#define LOCK_LID_WHEN_ANY_FULL  0

// Góc hoạt động Servo 1 (Nắp ngoài) & Servo 2 (Tấm chia ngăn)
#define LID_ANGLE_CLOSED        0
#define LID_ANGLE_OPEN          90
#define SORTER_ANGLE_CENTER     90
#define SORTER_ANGLE_ORGANIC    35
#define SORTER_ANGLE_INORGANIC  145

// 1: D33 dùng làm cân nặng LoadCell HX711 (khi đã có HC-SR04 Cảm biến người D2/VP trên Wokwi)
// 0: D33 dùng làm cảm biến vật miệng thùng dự phòng nếu chưa gắn HC-SR04 thứ 3
#define USE_ANALOG_D33_AS_LOADCELL 1

// Ngưỡng đọc cảm biến người (HC-SR04) & ADC 12-bit (0..4095) cho 3 cảm biến Analog
#define HUMAN_DETECT_MIN_CM     2.0f
#define HUMAN_DETECT_MAX_CM     25.0f
#define TRASH_DETECT_THRESHOLD  2000  // >= 2000: Có rác đưa tới miệng thùng (khi USE_ANALOG_D33_AS_LOADCELL = 0)
#define GAS_FIRE_THRESHOLD      2400  // >= 2400: Khói / gas vượt ngưỡng nguy hiểm
#define FLAME_FIRE_THRESHOLD    2400  // >= 2400: Lửa / nhiệt vượt ngưỡng (nếu dùng biến trở tăng áp)
#define FLAME_ACTIVE_LOW        0     // Đổi thành 1 nếu dùng module KY-026 thực tế (lửa -> điện áp giảm thấp)
#define WEIGHT_MAX_KG           10.0f // Dải cân LoadCell 0 - 10 kg
#define WEIGHT_ALERT_KG         8.0f  // Cảnh báo quá tải >= 8.0 kg

// Mức kích Relay (1: High-level trigger | 0: Low-level trigger)
#define RELAY_ACTIVE_HIGH       1

// Chu kỳ định thời non-blocking (ms)
const unsigned long ULTRASONIC_INTERVAL_MS = 150;   // Đo xoay vòng 3 HC-SR04 -> mỗi 450ms cập nhật đủ cả 3
const unsigned long OLED_INTERVAL_MS       = 300;
const unsigned long TELEMETRY_INTERVAL_MS  = 5000;  // Gửi HTTP POST mỗi 5 giây (mạch thật)
const unsigned long MQTT_HEARTBEAT_MS      = 1500;  // Heartbeat MQTT trên Wokwi
const unsigned long MQTT_MIN_PUSH_MS       = 250;   // Nhịp đẩy tức thì tối thiểu khi kéo thanh trượt
const unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
const unsigned long CAM_WAIT_TIMEOUT_MS    = 10000; // Chờ ESP32-CAM trả kết quả tối đa 10s
const unsigned long SORT_HOLD_DURATION_MS  = 3000;  // Giữ tấm gạt đúng 3 giây rồi trả về 90°
const unsigned long SORT_COOLDOWN_MS       = 2000;
const unsigned long PCCC_SILENCE_GRACE_MS  = 5000;  // Tạm im 5s sau khi nhấn Reset để người dùng hạ biến trở test

// ============================================================================
// 4. BIẾN TRẠNG THÁI HỆ THỐNG
// ============================================================================
Adafruit_SSD1306 oled(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
Servo servoLid;
Servo servoSorter;

#if ENABLE_MQTT_DASHBOARD
WiFiClient   mqttWifiClient;
PubSubClient mqttClient(mqttWifiClient);
unsigned long lastMqttReconnectMs  = 0;
unsigned long lastMqttPublishMs    = 0;
unsigned long mqttSeqNum           = 0;
bool          mqttImmediateSync    = true;
float         lastSentOrganicPct   = -1.0f;
float         lastSentInorganicPct = -1.0f;
float         lastSentWeightKg     = -1.0f;
int           lastSentGasLevel     = -1000;
bool          lastSentFireAlarm    = false;
bool          lastSentLidOpen      = false;
bool          lastSentRelayState   = false;
int           lastSentSorterAngle  = 90;
#endif

enum SortWorkflowState {
    WF_IDLE = 0,
    WF_WAIT_CAM_RESULT,
    WF_SORT_HOLD,
    WF_COOLDOWN
};

SortWorkflowState workflowState = WF_IDLE;
unsigned long workflowTimestampMs = 0;
unsigned long detectHoldStartMs   = 0;

// Dữ liệu đo lường & cảnh báo
float organicPercent    = 0.0f;
float inorganicPercent  = 0.0f;
float lastOrganicDistCm = BIN_HEIGHT_CM;
float lastInorgDistCm   = BIN_HEIGHT_CM;
float humanDistanceCm   = 35.0f;
float weightKg          = 0.0f;
bool  overweightAlert   = false;
bool  manualRelayOn     = false;
bool  autoLockEnabled   = true;
int   gasLevel          = 0;
int   flameLevel        = 0;
int   trashDetectRaw    = 0;
int   dashboardSorterAngle = 90; // 45: Trái (Vô cơ/Tái chế), 135: Phải (Hữu cơ), 90: Cân bằng

bool  oledReady        = false;
bool  lidIsOpen        = false;
bool  isFireAlarm      = false;
String aiStatusText    = "San sang";
String uartRxBuffer    = "";
String usbRxBuffer     = "";

// Bộ đếm thời gian non-blocking
unsigned long lastUltrasonicMs = 0;
uint8_t       ultrasonicStep   = 0; // 0: Hữu cơ, 1: Vô cơ, 2: Cảm biến người
unsigned long lastOledMs       = 0;
unsigned long lastTelemetryMs  = 0;
unsigned long lastWifiRetryMs  = 0;
unsigned long lastBuzzerToggleMs = 0;
bool          buzzerBeepState  = false;
unsigned long pcccSilenceUntilMs = 0;

// Chống dội nút Reset / PCCC
int           lastBtnReading   = HIGH;
int           stableBtnState   = HIGH;
unsigned long lastBtnDebounceMs = 0;

// ============================================================================
// 5. HÀM TIỆN ÍCH PHẦN CỨNG
// ============================================================================
inline void setRelayPump(bool on) {
    if (RELAY_ACTIVE_HIGH) {
        digitalWrite(PIN_RELAY_PUMP, on ? HIGH : LOW);
    } else {
        digitalWrite(PIN_RELAY_PUMP, on ? LOW : HIGH);
    }
}

void setLidPosition(bool openLid) {
    if (openLid && !isFireAlarm) {
        if (!lidIsOpen) {
            servoLid.write(LID_ANGLE_OPEN);
            lidIsOpen = true;
        }
    } else {
        if (lidIsOpen) {
            servoLid.write(LID_ANGLE_CLOSED);
            lidIsOpen = false;
        }
    }
}

bool isLidLockedByFill() {
    if (!autoLockEnabled) return false;
    if (LOCK_LID_WHEN_ANY_FULL) {
        return (organicPercent >= FILL_FULL_PCT || inorganicPercent >= FILL_FULL_PCT);
    }
    return (organicPercent >= FILL_FULL_PCT && inorganicPercent >= FILL_FULL_PCT);
}

bool computeEffectiveRelayState() {
    float gasPpm = map(constrain(gasLevel, 0, 4095), 0, 4095, 100, 1000);
    return isFireAlarm || manualRelayOn || (gasPpm >= 500.0f);
}

void setupHardwarePins() {
    pinMode(PIN_US_ORGANIC_TRIG, OUTPUT);
    pinMode(PIN_US_ORGANIC_ECHO, INPUT);
    pinMode(PIN_US_INORGANIC_TRIG, OUTPUT);
    pinMode(PIN_US_INORGANIC_ECHO, INPUT);
    pinMode(PIN_US_HUMAN_TRIG, OUTPUT);
    pinMode(PIN_US_HUMAN_ECHO, INPUT);

    pinMode(PIN_LED_GREEN, OUTPUT);
    pinMode(PIN_LED_YELLOW, OUTPUT);
    pinMode(PIN_LED_RED, OUTPUT);

    pinMode(PIN_RELAY_PUMP, OUTPUT);
    setRelayPump(false);

    pinMode(PIN_BUZZER, OUTPUT);
    noTone(PIN_BUZZER);

    pinMode(PIN_BTN_RESET, INPUT_PULLUP);

    // Khởi tạo ADC 12-bit trên ADC1
    analogReadResolution(12);
    analogSetAttenuation(ADC_11db);

    // Khởi tạo PWM cho 2 Servo (Timer 0 & 1, để trống Timer 2 & 3 cho tone() Buzzer)
    ESP32PWM::allocateTimer(0);
    ESP32PWM::allocateTimer(1);
    servoLid.setPeriodHertz(50);
    servoSorter.setPeriodHertz(50);
    servoLid.attach(PIN_SERVO_LID, 500, 2400);
    servoSorter.attach(PIN_SERVO_SORTER, 500, 2400);
    servoLid.write(LID_ANGLE_CLOSED);
    servoSorter.write(SORTER_ANGLE_CENTER);
}

void setupOledAndSerial() {
    Serial.begin(115200);
    Serial2.begin(CAM_UART_BAUD, SERIAL_8N1, PIN_CAM_RX2, PIN_CAM_TX2);

    Wire.begin(PIN_OLED_SDA, PIN_OLED_SCL);
    oledReady = oled.begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDR);
    if (!oledReady) {
        Serial.println("[OLED] Khong tim thay SSD1306 tai 0x3C!");
    } else {
        oled.clearDisplay();
        oled.setTextColor(SSD1306_WHITE);
        oled.setTextSize(1);
        oled.setCursor(0, 12);
        oled.println("SMART BIN 2 NGAN + PCCC");
        oled.setCursor(0, 28);
        oled.println("Dang khoi dong & WiFi...");
        oled.display();
    }
}

void setupWifi() {
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.printf("[WIFI] Dang ket noi toi %s...\n", WIFI_SSID);
}

void maintainWifiConnection(unsigned long nowMs) {
    if (WiFi.status() == WL_CONNECTED) return;
    if (nowMs - lastWifiRetryMs >= WIFI_RETRY_INTERVAL_MS) {
        lastWifiRetryMs = nowMs;
        Serial.println("[WIFI] Mat ket noi, thu ket noi lai...");
        WiFi.reconnect();
    }
}

// ============================================================================
// 6. ĐO MỨC ĐẦY 2 NGĂN BẰNG HC-SR04 (STAGGERED NON-BLOCKING)
// ============================================================================
float measureDistanceCm(int trigPin, int echoPin) {
    digitalWrite(trigPin, LOW);
    delayMicroseconds(2);
    digitalWrite(trigPin, HIGH);
    delayMicroseconds(10);
    digitalWrite(trigPin, LOW);

    // Timeout 25ms (~430cm) để không làm treo vòng lặp đọc cảm biến cháy
    unsigned long durationUs = pulseIn(echoPin, HIGH, 25000UL);
    if (durationUs == 0) {
        return -1.0f;
    }
    return (durationUs * 0.0343f) / 2.0f;
}

float convertDistanceToPercent(float distCm) {
    if (distCm < 0.0f) return 0.0f; // Quá tầm -> coi như rỗng
    float clamped = constrain(distCm, BIN_FULL_GAP_CM, BIN_HEIGHT_CM);
    float span = BIN_HEIGHT_CM - BIN_FULL_GAP_CM;
    if (span <= 0.1f) return 0.0f;
    return ((BIN_HEIGHT_CM - clamped) / span) * 100.0f;
}

void updateBinFillLevels(unsigned long nowMs) {
    if (nowMs - lastUltrasonicMs < ULTRASONIC_INTERVAL_MS) return;
    lastUltrasonicMs = nowMs;

    if (ultrasonicStep == 0) {
        float dist = measureDistanceCm(PIN_US_ORGANIC_TRIG, PIN_US_ORGANIC_ECHO);
        if (dist >= 0.0f) {
            lastOrganicDistCm = dist;
            organicPercent = convertDistanceToPercent(dist);
        }
    } else if (ultrasonicStep == 1) {
        float dist = measureDistanceCm(PIN_US_INORGANIC_TRIG, PIN_US_INORGANIC_ECHO);
        if (dist >= 0.0f) {
            lastInorgDistCm = dist;
            inorganicPercent = convertDistanceToPercent(dist);
        }
    } else {
        float dist = measureDistanceCm(PIN_US_HUMAN_TRIG, PIN_US_HUMAN_ECHO);
        if (dist >= 0.0f) {
            humanDistanceCm = dist;
        }
    }
    ultrasonicStep = (ultrasonicStep + 1) % 3;
}

// ============================================================================
// 7. GIÁM SÁT PCCC, NÚT RESET & 3 ĐÈN LED TRẠNG THÁI (ƯU TIÊN CAO NHẤT)
// ============================================================================
void resetFireAlarm() {
    isFireAlarm = false;
    manualRelayOn = false;
    buzzerBeepState = false;
    setRelayPump(computeEffectiveRelayState());
    noTone(PIN_BUZZER);
    dashboardSorterAngle = 90;
    servoSorter.write(SORTER_ANGLE_CENTER);
    pcccSilenceUntilMs = millis() + PCCC_SILENCE_GRACE_MS;
    aiStatusText = "Da Reset PCCC!";
#if ENABLE_MQTT_DASHBOARD
    mqttImmediateSync = true;
#endif
    Serial.println("[PCCC] Nhan nut Reset -> Da tat bao dong va ngat Relay bom!");
}

void handleResetButton(unsigned long nowMs) {
    int reading = digitalRead(PIN_BTN_RESET);
    if (reading != lastBtnReading) {
        lastBtnDebounceMs = nowMs;
        lastBtnReading = reading;
    }
    if ((nowMs - lastBtnDebounceMs) >= 50UL && reading != stableBtnState) {
        stableBtnState = reading;
        if (stableBtnState == LOW) {
            resetFireAlarm();
        }
    }
}

void checkFireAndSafetySensors(unsigned long nowMs) {
    trashDetectRaw = analogRead(PIN_ANALOG_TRASH_DETECT);
    gasLevel       = analogRead(PIN_ANALOG_GAS_MQ2);
    flameLevel     = analogRead(PIN_ANALOG_FLAME);

    weightKg        = (trashDetectRaw / 4095.0f) * WEIGHT_MAX_KG;
    overweightAlert = (weightKg >= WEIGHT_ALERT_KG);

    bool gasTriggered = (gasLevel >= GAS_FIRE_THRESHOLD);
    bool flameTriggered = FLAME_ACTIVE_LOW ? (flameLevel <= FLAME_FIRE_THRESHOLD)
                                           : (flameLevel >= FLAME_FIRE_THRESHOLD);

    if ((gasTriggered || flameTriggered) && (long)(nowMs - pcccSilenceUntilMs) >= 0) {
        if (!isFireAlarm) {
            Serial.printf("[PCCC KHAN CAP] Gas=%d, Flame=%d -> Kich hoat bom & khoa nap!\n", gasLevel, flameLevel);
        }
        isFireAlarm = true;
        setLidPosition(false);               // Khóa chặt Servo 1 triệt tiêu oxy
        servoSorter.write(SORTER_ANGLE_CENTER);
        dashboardSorterAngle = 90;
        workflowState = WF_IDLE;             // Hủy quy trình gạt rác nếu đang chạy
        aiStatusText = "BAO CHAY! KHOA NAP";
    }

    // Đồng bộ Relay D32 cho cả PCCC, khử mùi tự động và lệnh bật từ Web
    setRelayPump(computeEffectiveRelayState());

    // Điều khiển còi hú Buzzer non-blocking bằng millis()
    if (isFireAlarm) {
        if (nowMs - lastBuzzerToggleMs >= 200UL) {
            lastBuzzerToggleMs = nowMs;
            buzzerBeepState = !buzzerBeepState;
            if (buzzerBeepState) {
                tone(PIN_BUZZER, 2200);
            } else {
                noTone(PIN_BUZZER);
            }
        }
    } else if (buzzerBeepState) {
        buzzerBeepState = false;
        noTone(PIN_BUZZER);
    }
}

void updateStatusLeds() {
    if (isFireAlarm) {
        digitalWrite(PIN_LED_GREEN, LOW);
        digitalWrite(PIN_LED_YELLOW, LOW);
        digitalWrite(PIN_LED_RED, buzzerBeepState ? HIGH : LOW);
        return;
    }

    float maxFill = max(organicPercent, inorganicPercent);
    if (maxFill >= FILL_FULL_PCT) {
        digitalWrite(PIN_LED_GREEN, LOW);
        digitalWrite(PIN_LED_YELLOW, LOW);
        digitalWrite(PIN_LED_RED, HIGH);
    } else if (maxFill >= FILL_NEAR_FULL_PCT) {
        digitalWrite(PIN_LED_GREEN, LOW);
        digitalWrite(PIN_LED_YELLOW, HIGH);
        digitalWrite(PIN_LED_RED, LOW);
    } else {
        digitalWrite(PIN_LED_GREEN, HIGH);
        digitalWrite(PIN_LED_YELLOW, LOW);
        digitalWrite(PIN_LED_RED, LOW);
    }
}

// ============================================================================
// 8. LUỒNG PHÂN LOẠI RÁC AI QUA UART2 & ĐIỀU KHIỂN 2 SERVO (NON-BLOCKING)
// ============================================================================
void rejectFullChamber(const char* oledAlertMsg, const char* logMsg, unsigned long nowMs) {
    Serial.println(logMsg);
    servoSorter.write(SORTER_ANGLE_CENTER);
    dashboardSorterAngle = 90;
    setLidPosition(false);
    tone(PIN_BUZZER, 1800, 220);
    aiStatusText = oledAlertMsg;
    workflowState = WF_COOLDOWN;
    workflowTimestampMs = nowMs;
#if ENABLE_MQTT_DASHBOARD
    mqttImmediateSync = true;
#endif
}

void handleCameraProtocolLine(const String& token, unsigned long nowMs, const char* sourceTag) {
    if (token.length() == 0) return;
    Serial.printf("[%s RX] '%s'\n", sourceTag, token.c_str());

    if (workflowState != WF_WAIT_CAM_RESULT) return;

    if (token == "INORGANIC") {
        if (autoLockEnabled && inorganicPercent >= FILL_FULL_PCT) {
            rejectFullChamber("NGAN VO CO DAY!", "[SORTER BLOCKED] Ngan Vo Co da >= 85% -> Khong gat tran! Hay nen hoac thay tui Vo Co.", nowMs);
            return;
        }
        servoSorter.write(SORTER_ANGLE_INORGANIC); // 145° trên Servo thật
        dashboardSorterAngle = 45;                 // Ngăn Trái trên 3D Web
        aiStatusText = "AI: VO CO (145*)";
        workflowState = WF_SORT_HOLD;
        workflowTimestampMs = nowMs;
    } else if (token == "ORGANIC") {
        if (autoLockEnabled && organicPercent >= FILL_FULL_PCT) {
            rejectFullChamber("NGAN HUU CO DAY!", "[SORTER BLOCKED] Ngan Huu Co da >= 85% -> Khong gat tran! Hay thay tui Huu Co.", nowMs);
            return;
        }
        servoSorter.write(SORTER_ANGLE_ORGANIC);   // 35° trên Servo thật
        dashboardSorterAngle = 135;                // Ngăn Phải trên 3D Web
        aiStatusText = "AI: HUU CO (35*)";
        workflowState = WF_SORT_HOLD;
        workflowTimestampMs = nowMs;
    } else if (token == "ERROR") {
        Serial.println("[CAM/UART] Nhan bao loi ERROR -> Dong nap an toan!");
        servoSorter.write(SORTER_ANGLE_CENTER);
        dashboardSorterAngle = 90;
        setLidPosition(false);
        aiStatusText = "Loi CAM/API! Thu lai";
        workflowState = WF_COOLDOWN;
        workflowTimestampMs = nowMs;
    }
}

void readProtocolLines(Stream& port, String& rxBuf, unsigned long nowMs, const char* sourceTag) {
    while (port.available() > 0) {
        char c = (char)port.read();
        if (c == '\r') continue;
        if (c == '\n') {
            rxBuf.trim();
            rxBuf.toUpperCase();
            handleCameraProtocolLine(rxBuf, nowMs, sourceTag);
            rxBuf = "";
        } else if (rxBuf.length() < 64) {
            rxBuf += c;
        }
    }
}

void pollCameraUartResult(unsigned long nowMs) {
    readProtocolLines(Serial2, uartRxBuffer, nowMs, "UART2");
#if WOKWI_SIMULATION
    // Cho phép nhập trực tiếp "ORGANIC", "INORGANIC" hoặc "ERROR" trong Serial Monitor Wokwi để test khi không có CAM
    readProtocolLines(Serial, usbRxBuffer, nowMs, "WOKWI-MON");
#endif
}

void handleTrashClassificationWorkflow(unsigned long nowMs) {
    if (isFireAlarm) {
        detectHoldStartMs = 0;
        return;
    }

    pollCameraUartResult(nowMs);

    switch (workflowState) {
        case WF_IDLE: {
            bool humanNear = (humanDistanceCm >= HUMAN_DETECT_MIN_CM && humanDistanceCm <= HUMAN_DETECT_MAX_CM);
            bool analogTrigger = (!USE_ANALOG_D33_AS_LOADCELL) && (trashDetectRaw >= TRASH_DETECT_THRESHOLD);
            bool objectPresent = humanNear || analogTrigger;
            if (!objectPresent || isLidLockedByFill()) {
                detectHoldStartMs = 0;
                setLidPosition(false);
                if (objectPresent && isLidLockedByFill()) {
                    aiStatusText = "THUNG DAY - KHOA NAP";
                } else if (aiStatusText == "THUNG DAY - KHOA NAP") {
                    aiStatusText = "San sang";
                }
                break;
            }

            if (detectHoldStartMs == 0) {
                detectHoldStartMs = nowMs;
            } else if (nowMs - detectHoldStartMs >= 200UL) {
                detectHoldStartMs = 0;
                setLidPosition(true);
                while (Serial2.available() > 0) Serial2.read(); // Xóa đệm cũ trước khi gửi
                uartRxBuffer = "";
                usbRxBuffer = "";
                Serial2.print("CAPTURE\n");
                Serial.printf("[HUMAN/UART2] Phat hien (%.1fcm / D33=%d) -> Mo nap & CAPTURE!\n", humanDistanceCm, trashDetectRaw);
#if WOKWI_SIMULATION
                Serial.println("[WOKWI TIP] Nhap 'ORGANIC', 'INORGANIC' hoac 'ERROR' (Enter) vao Serial Monitor de gia lap CAM!");
#endif
                aiStatusText = "Dang quet AI (CAM)...";
                workflowState = WF_WAIT_CAM_RESULT;
                workflowTimestampMs = nowMs;
            }
            break;
        }

        case WF_WAIT_CAM_RESULT:
            if (nowMs - workflowTimestampMs >= CAM_WAIT_TIMEOUT_MS) {
                Serial.println("[UART2 TIMEOUT] Khong nhan duoc ket qua tu ESP32-CAM!");
                aiStatusText = "Loi/Timeout CAM!";
                servoSorter.write(SORTER_ANGLE_CENTER);
                setLidPosition(false);
                workflowState = WF_COOLDOWN;
                workflowTimestampMs = nowMs;
            }
            break;

        case WF_SORT_HOLD:
            // Giữ đúng góc 35° hoặc 145° trong 3 giây rồi trả Servo 2 về 90°
            if (nowMs - workflowTimestampMs >= SORT_HOLD_DURATION_MS) {
                servoSorter.write(SORTER_ANGLE_CENTER);
                dashboardSorterAngle = 90;
                setLidPosition(false);
                aiStatusText = "Hoan tat -> Ve 90*";
                workflowState = WF_COOLDOWN;
                workflowTimestampMs = nowMs;
            }
            break;

        case WF_COOLDOWN: {
            bool humanCleared = (humanDistanceCm < HUMAN_DETECT_MIN_CM || humanDistanceCm > (HUMAN_DETECT_MAX_CM + 2.0f));
            bool analogCleared = USE_ANALOG_D33_AS_LOADCELL || (trashDetectRaw < (TRASH_DETECT_THRESHOLD - 150));
            if (nowMs - workflowTimestampMs >= SORT_COOLDOWN_MS && humanCleared && analogCleared) {
                aiStatusText = "San sang";
                workflowState = WF_IDLE;
            }
            break;
        }
    }
}

// ============================================================================
// 9. HIỂN THỊ OLED SSD1306 & GỬI TELEMETRY JSON MỖI 5 GIÂY
// ============================================================================
void updateOledDisplay(unsigned long nowMs) {
    if (!oledReady || (nowMs - lastOledMs < OLED_INTERVAL_MS)) return;
    lastOledMs = nowMs;

    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);

    // Thanh tiêu đề
    oled.setCursor(0, 0);
    oled.print("2-NGAN ");
    oled.print(WiFi.status() == WL_CONNECTED ? "[WiFi]" : "[NoNet]");
    oled.drawLine(0, 10, 127, 10, SSD1306_WHITE);

    if (isFireAlarm) {
        oled.fillRect(0, 14, 128, 16, SSD1306_WHITE);
        oled.setTextColor(SSD1306_BLACK);
        oled.setCursor(8, 18);
        oled.print("!! CANH BAO CHAY !!");
        oled.setTextColor(SSD1306_WHITE);
        oled.setCursor(0, 35);
        oled.printf("Gas:%d  Lua:%d", gasLevel, flameLevel);
        oled.setCursor(0, 45);
        oled.print("Bom PCCC: DANG BAT");
        oled.setCursor(0, 55);
        oled.print("Nhan RESET de tat!");
    } else {
        oled.setCursor(0, 14);
        oled.printf("Huu co : %5.1f%%", organicPercent);
        oled.setCursor(0, 25);
        oled.printf("Vo co  : %5.1f%%", inorganicPercent);
        oled.setCursor(0, 36);
        oled.printf("Gas:%4d  Nap:%s", gasLevel, lidIsOpen ? "MO" : "DONG");
        oled.drawLine(0, 47, 127, 47, SSD1306_WHITE);
        oled.setCursor(0, 52);
        oled.print(aiStatusText.substring(0, 21));
    }

    oled.display();
}

void sendTelemetryHttp(unsigned long nowMs) {
#if ENABLE_HTTP_TELEMETRY
    if (nowMs - lastTelemetryMs < TELEMETRY_INTERVAL_MS) return;
    lastTelemetryMs = nowMs;

    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("[HTTP] Bo qua gui /telemetry (chua co WiFi).");
        return;
    }

    JsonDocument doc;
    doc["organic_percent"]   = roundf(organicPercent * 10.0f) / 10.0f;
    doc["inorganic_percent"] = roundf(inorganicPercent * 10.0f) / 10.0f;
    doc["is_fire"]           = isFireAlarm;
    doc["gas_level"]         = gasLevel;

    String payload;
    serializeJson(doc, payload);

    WiFiClient client;
    HTTPClient http;
    http.begin(client, TELEMETRY_URL);
    http.setTimeout(2500);
    http.addHeader("Content-Type", "application/json");

    int httpCode = http.POST(payload);
    if (httpCode > 0) {
        Serial.printf("[HTTP POST %d] %s\n", httpCode, payload.c_str());
    } else {
        Serial.printf("[HTTP ERROR] %s\n", http.errorToString(httpCode).c_str());
    }
    http.end();
#else
    (void)nowMs;
#endif
}

#if ENABLE_MQTT_DASHBOARD
void publishMqttTelemetry(bool immediate) {
    if (!mqttClient.connected()) return;

    float maxFill = max(organicPercent, inorganicPercent);
    float minDist = min(lastOrganicDistCm, lastInorgDistCm);
    const char* statusStr = (maxFill >= FILL_FULL_PCT) ? "FULL" : ((maxFill >= FILL_NEAR_FULL_PCT) ? "NEAR_FULL" : "NORMAL");
    float gasPpm = map(constrain(gasLevel, 0, 4095), 0, 4095, 100, 1000);
    bool relayActive = computeEffectiveRelayState();

    JsonDocument doc;
    doc["device_id"]              = MQTT_DEVICE_ID;
    doc["distance"]               = serialized(String(minDist, 1));
    doc["fill_percent"]           = serialized(String(maxFill, 1));
    doc["chamber_organic_pct"]    = serialized(String(organicPercent, 1));
    doc["chamber_recyclable_pct"] = serialized(String(inorganicPercent, 1));
    doc["bin_status"]             = statusStr;
    doc["lid_status"]             = lidIsOpen ? "OPEN" : "CLOSED";
    doc["measure_quality"]        = "GOOD";
    doc["gas_ppm"]                = serialized(String(gasPpm, 1));
    doc["weight_kg"]              = serialized(String(weightKg, 2));
    doc["est_weight_kg"]          = serialized(String(weightKg, 2));
    doc["overweight_alert"]       = overweightAlert ? 1 : 0;
    doc["temperature_c"]          = isFireAlarm ? 68.5 : 29.5;
    doc["flame_detected"]         = isFireAlarm ? 1 : 0;
    doc["fire_pump_state"]        = isFireAlarm ? 1 : 0;
    doc["relay_state"]            = relayActive ? 1 : 0;
    doc["sorter_angle"]           = dashboardSorterAngle;
    doc["auto_lock"]              = autoLockEnabled ? 1 : 0;
    doc["battery_pct"]            = 96;
    doc["battery_volts"]          = 4.12;
    doc["solar_watts"]            = 4.2;
    doc["seq"]                    = ++mqttSeqNum;

    char buffer[768];
    size_t len = serializeJson(doc, buffer, sizeof(buffer));
    bool ok = mqttClient.publish(MQTT_TOPIC_TELEMETRY, (const uint8_t*)buffer, len, false);
    lastMqttPublishMs = millis();

    if (ok) {
        lastSentOrganicPct   = organicPercent;
        lastSentInorganicPct = inorganicPercent;
        lastSentWeightKg     = weightKg;
        lastSentGasLevel     = gasLevel;
        lastSentFireAlarm    = isFireAlarm;
        lastSentLidOpen      = lidIsOpen;
        lastSentRelayState   = relayActive;
        lastSentSorterAngle  = dashboardSorterAngle;
        mqttImmediateSync    = false;
        Serial.printf("[MQTT TX] %s HuuCo=%.1f%% VoCo=%.1f%% Wt=%.2fkg Relay=%d Fire=%d\n",
                      immediate ? "[TUC THI]" : "[DINH KY]", organicPercent, inorganicPercent, weightKg, relayActive ? 1 : 0, isFireAlarm ? 1 : 0);
    }
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
    String msg;
    msg.reserve(length + 1);
    for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];

    String cmd = msg;
    JsonDocument doc;
    if (!deserializeJson(doc, msg) && doc["command"].is<const char*>()) {
        cmd = doc["command"].as<String>();
    }
    cmd.trim();
    cmd.toUpperCase();
    Serial.printf("[MQTT CMD] %s -> %s\n", topic, cmd.c_str());

    unsigned long nowMs = millis();
    if (cmd == "OPEN_LID" || cmd == "OPEN") {
        if (isFireAlarm) {
            aiStatusText = "BAO CHAY! KHOA NAP";
        } else if (isLidLockedByFill()) {
            setLidPosition(false);
            aiStatusText = "THUNG DAY - KHOA NAP";
        } else {
            setLidPosition(true);
            aiStatusText = "Web: Mo nap";
        }
    } else if (cmd == "CLOSE_LID" || cmd == "CLOSE") {
        setLidPosition(false);
        aiStatusText = "Web: Dong nap";
    } else if (cmd == "SORT:ORGANIC" || cmd == "SORT_ORGANIC") {
        if (isFireAlarm) {
            aiStatusText = "BAO CHAY! KHOA NAP";
        } else if (autoLockEnabled && organicPercent >= FILL_FULL_PCT) {
            rejectFullChamber("NGAN HUU CO DAY!", "[WEB BLOCKED] Ngan Huu Co >= 85% -> Khong gat tran!", nowMs);
        } else {
            servoSorter.write(SORTER_ANGLE_ORGANIC);
            dashboardSorterAngle = 135;
            aiStatusText = "Web: Huu co (35*)";
            workflowState = WF_SORT_HOLD;
            workflowTimestampMs = nowMs;
        }
    } else if (cmd == "SORT:RECYCLABLE" || cmd == "SORT_RECYCLABLE" || cmd == "SORT:INORGANIC") {
        if (isFireAlarm) {
            aiStatusText = "BAO CHAY! KHOA NAP";
        } else if (autoLockEnabled && inorganicPercent >= FILL_FULL_PCT) {
            rejectFullChamber("NGAN VO CO DAY!", "[WEB BLOCKED] Ngan Vo Co >= 85% -> Khong gat tran!", nowMs);
        } else {
            servoSorter.write(SORTER_ANGLE_INORGANIC);
            dashboardSorterAngle = 45;
            aiStatusText = "Web: Vo co (145*)";
            workflowState = WF_SORT_HOLD;
            workflowTimestampMs = nowMs;
        }
    } else if (cmd == "SORT:CENTER") {
        servoSorter.write(SORTER_ANGLE_CENTER);
        dashboardSorterAngle = 90;
        workflowState = WF_IDLE;
        aiStatusText = "San sang";
    } else if (cmd == "RELAY_ON" || cmd == "UVC_ON" || cmd == "FAN_ON") {
        manualRelayOn = true;
        setRelayPump(computeEffectiveRelayState());
        aiStatusText = (cmd == "UVC_ON") ? "Web: Khu khuan UV-C" : "Web: Relay/Quat BAT";
    } else if (cmd == "RELAY_OFF" || cmd == "UVC_OFF" || cmd == "FAN_OFF") {
        manualRelayOn = false;
        setRelayPump(computeEffectiveRelayState());
        aiStatusText = "Web: Relay TAT";
    } else if (cmd == "AUTO_LOCK:ON") {
        autoLockEnabled = true;
        aiStatusText = "Web: Auto-Lock BAT";
    } else if (cmd == "AUTO_LOCK:OFF") {
        autoLockEnabled = false;
        aiStatusText = "Web: Auto-Lock TAT";
    } else if (cmd.startsWith("COMPACT")) {
        aiStatusText = "Web: Ep ngan Vo co!";
        Serial.println("[COMPACTOR] Ep nen ngan Vo Co (chai/lon/giay xop). Tren Wokwi: giam thanh HC-SR04 Vo Co len cao hon!");
    } else if (cmd.startsWith("SEAL_BAG")) {
        if (cmd.indexOf("ORGANIC") >= 0 && cmd.indexOf("INORGANIC") < 0) {
            aiStatusText = "Da thay tui Huu co";
            Serial.println("[BAG] Thay tui Ngan HUU CO. Tren Wokwi: keo HC-SR04 Huu Co ve ~38-40cm!");
        } else if (cmd.indexOf("RECYCLABLE") >= 0 || cmd.indexOf("INORGANIC") >= 0) {
            aiStatusText = "Da thay tui Vo co";
            Serial.println("[BAG] Thay tui Ngan VO CO. Tren Wokwi: keo HC-SR04 Vo Co ve ~38-40cm!");
        } else {
            aiStatusText = "Da thay ca 2 tui";
            Serial.println("[BAG] Thay ca 2 tui. Tren Wokwi: keo ca 2 HC-SR04 ve ~38-40cm!");
        }
    } else if (cmd == "FIRE_TEST") {
        isFireAlarm = true;
        setRelayPump(computeEffectiveRelayState());
        setLidPosition(false);
        servoSorter.write(SORTER_ANGLE_CENTER);
        dashboardSorterAngle = 90;
        aiStatusText = "BAO CHAY! KHOA NAP";
    } else if (cmd == "FIRE_EXTINGUISH" || cmd == "RESET" || cmd == "SYSTEM_RESET" || cmd == "CLEAR") {
        resetFireAlarm();
        setLidPosition(false);
        workflowState = WF_IDLE;
    }
    mqttImmediateSync = true;
}

void setupMqttClient() {
    mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
    mqttClient.setBufferSize(1024);
    mqttClient.setKeepAlive(60);
    mqttClient.setCallback(onMqttMessage);
}

void maintainMqttAndPublish(unsigned long nowMs) {
    if (WiFi.status() != WL_CONNECTED) return;

    if (!mqttClient.connected()) {
        if (nowMs - lastMqttReconnectMs >= 3000UL) {
            lastMqttReconnectMs = nowMs;
            String cid = "SmartBin2Ngan_" + String((uint32_t)esp_random(), HEX);
            if (mqttClient.connect(cid.c_str())) {
                mqttClient.subscribe(MQTT_TOPIC_CMD_1);
                mqttClient.subscribe(MQTT_TOPIC_CMD_2);
                mqttImmediateSync = true;
                Serial.printf("[MQTT] Da ket noi %s (%s)\n", MQTT_BROKER, cid.c_str());
            } else {
                Serial.printf("[MQTT] Loi ket noi (rc=%d), thu lai...\n", mqttClient.state());
            }
        }
        return;
    }

    mqttClient.loop();

    bool relayNow = computeEffectiveRelayState();
    if (fabsf(organicPercent - lastSentOrganicPct) >= 1.0f ||
        fabsf(inorganicPercent - lastSentInorganicPct) >= 1.0f ||
        fabsf(weightKg - lastSentWeightKg) >= 0.25f ||
        abs(gasLevel - lastSentGasLevel) >= 60 ||
        isFireAlarm != lastSentFireAlarm ||
        lidIsOpen != lastSentLidOpen ||
        relayNow != lastSentRelayState ||
        dashboardSorterAngle != lastSentSorterAngle) {
        mqttImmediateSync = true;
    }

    if (mqttImmediateSync && (nowMs - lastMqttPublishMs >= MQTT_MIN_PUSH_MS)) {
        publishMqttTelemetry(true);
    } else if (nowMs - lastMqttPublishMs >= MQTT_HEARTBEAT_MS) {
        publishMqttTelemetry(false);
    }
}
#endif

// ============================================================================
// 10. SETUP & LOOP CHÍNH
// ============================================================================
void setup() {
    setupHardwarePins();
    setupOledAndSerial();
    setupWifi();
#if ENABLE_MQTT_DASHBOARD
    setupMqttClient();
#endif
    Serial.println("[SYSTEM] ESP32 Smart Bin 2 Ngan + PCCC da san sang!");
}

void loop() {
    unsigned long nowMs = millis();

    handleResetButton(nowMs);                  // 1. Nút Reset PCCC phản hồi tức thì
    checkFireAndSafetySensors(nowMs);          // 2. Cảm biến khói/lửa luôn quét liên tục
    updateBinFillLevels(nowMs);                // 3. Đo mức đầy 2 ngăn HC-SR04 (xen kẽ 250ms)
    updateStatusLeds();                        // 4. Cập nhật 3 đèn LED Xanh/Vàng/Đỏ
    handleTrashClassificationWorkflow(nowMs);  // 5. Phát hiện rác + UART2/Serial + 2 Servo
    updateOledDisplay(nowMs);                  // 6. Cập nhật OLED SSD1306
    maintainWifiConnection(nowMs);             // 7. Giữ kết nối Wi-Fi
#if ENABLE_MQTT_DASHBOARD
    maintainMqttAndPublish(nowMs);             // 8A. Đẩy tức thì lên Web Dashboard qua MQTT
#endif
    sendTelemetryHttp(nowMs);                  // 8B. Gửi JSON HTTP /telemetry (mạch thật)
}

