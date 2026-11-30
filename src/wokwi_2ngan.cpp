// Wrapper cho PlatformIO build firmware 2 ngăn mới (giữ nguyên src/main.cpp gốc)
// Khai báo trực tiếp các header hệ thống/thư viện ở đây để PlatformIO LDF tự động nhận diện đầy đủ.
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <PubSubClient.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#include "../smart_bin_2ngan_server/esp32_main_2ngan.ino"
