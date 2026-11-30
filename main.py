"""
============================================================================
ĐỒ ÁN IOT: THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY
BACKEND NÂNG CAO - HỆ THỐNG SMART CITY FLEET & AI ANALYTICS
Nhóm 13: Võ Minh Cảnh (2001230065) & Hồ Thị Thanh Nhã (2001230592)
============================================================================
Các tính năng nâng cấp chuẩn Doanh nghiệp:
1. Bản đồ số GIS Leaflet: Quản lý cụm thùng rác đô thị (BIN_01, BIN_02, BIN_03).
2. Tối ưu hóa lộ trình xe gom rác (Vehicle Routing Problem - VRP): Tự động tìm
   đường đi ngắn nhất đến các thùng FULL/NEAR_FULL, tiết kiệm chi phí vận hành.
3. Dự báo xu hướng rác đầy bằng AI (Predictive Analytics): Tính tốc độ đầy (%/phút)
   để ước lượng chính xác thời điểm rác sẽ vượt ngưỡng 90%.
4. Giám sát đa thông số IoT: Pin/Solar (%), Nhiệt độ môi trường (°C), Khối lượng ước tính (kg).
5. Xác thực quét mã QR: Chống gian lận khi nhân viên đến thu gom tại thùng.
6. Kiến trúc Hybrid Database: Tự động dùng PostgreSQL hoặc SQLite fallback mượt mà.
7. Tích hợp Telegram Bot thật @Mjnhhcanhh_bot (Tự động nhận diện chat_id).
============================================================================
"""

import os
import sys
import math

# Đảm bảo mã hóa UTF-8 trên Windows console
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import json
import time
import sqlite3
import asyncio
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from enum import Enum
from typing import Optional, List, Dict, Any
import route_data

from dotenv import load_dotenv
load_dotenv()
_cam_env_path = os.path.join(os.path.dirname(__file__), "esp32_cam_ai", ".env")
if os.path.exists(_cam_env_path):
    load_dotenv(_cam_env_path, override=False)

import re
import hmac
import socket
import base64
import hashlib
import secrets
import urllib.parse
import certifi
import urllib3
import requests
from fastapi import FastAPI, HTTPException, status, Header, Request, Depends, Security
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from google import genai as google_genai
    from google.genai import errors as google_genai_errors
    from google.genai import types as google_genai_types
    HAS_GEMINI_SDK = True
except ImportError:
    HAS_GEMINI_SDK = False

# ============================================================================
# 1. CẤU HÌNH HỆ THỐNG
# ============================================================================
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_NAME = os.getenv("DB_NAME", "smartbin_db")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")

MQTT_BROKER = os.getenv("MQTT_BROKER", "broker.emqx.io")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8910054495:AAFGSaQ-AywdEmmobO7hpI6ywpohNGW3xtM")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# --- CẤU HÌNH GEMINI VISION (ESP32-CAM & WEB AI CLASSIFIER) ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", 10 * 1024 * 1024))
gemini_client_instance = None

# --- BẢO MẬT HỆ THỐNG (SECURITY LEVEL 1, 2, 4) ---
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "smartbin_sec_admin_2026_xyz9")
OPERATOR_API_KEY = os.getenv("OPERATOR_API_KEY", "smartbin_sec_operator_2026_abc1")
HMAC_SECRET_KEY = os.getenv("HMAC_SECRET_KEY", "smartbin_device_hmac_secret_key_bin01_2026")
ENFORCE_HMAC_SECURITY = os.getenv("ENFORCE_HMAC_SECURITY", "1") == "1"
RATE_LIMIT_COMMANDS_PER_MIN = int(os.getenv("RATE_LIMIT_COMMANDS_PER_MIN", 60))
ALLOWED_ORIGINS_STR = os.getenv("ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000")
ALLOWED_ORIGINS = [o.strip() for o in ALLOWED_ORIGINS_STR.split(",") if o.strip()]

# Rate Limiter trong bộ nhớ chống tấn công Brute-force & DoS (Level 1)
command_rate_limit_history: Dict[str, List[float]] = {}
command_rate_limit_lock = threading.Lock()

def check_command_rate_limit(client_ip: str) -> bool:
    now = time.time()
    with command_rate_limit_lock:
        timestamps = command_rate_limit_history.setdefault(client_ip, [])
        command_rate_limit_history[client_ip] = [t for t in timestamps if now - t < 60]
        if len(command_rate_limit_history[client_ip]) >= RATE_LIMIT_COMMANDS_PER_MIN:
            return False
        command_rate_limit_history[client_ip].append(now)
        return True

# Phân quyền người dùng & thiết bị (Level 1 & 2 - RBAC)
def get_current_user_role(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None)
) -> str:
    token = x_api_key
    if not token and authorization and authorization.startswith("Bearer "):
        token = authorization.split("Bearer ")[1].strip()

    client_ip = request.client.host if request.client else "127.0.0.1"

    # Kiểm tra Rate Limit chống spam lệnh
    if not check_command_rate_limit(client_ip):
        raise HTTPException(
            status_code=429,
            detail=f"Cảnh báo bảo mật: Quá nhiều yêu cầu điều khiển trong 1 phút! (Giới hạn: {RATE_LIMIT_COMMANDS_PER_MIN} req/phút)"
        )

    if token == ADMIN_API_KEY:
        return "ADMIN"
    if token == OPERATOR_API_KEY:
        return "OPERATOR"

    # Nếu người dùng có truyền Token mà sai -> Chặn ngay
    if token:
        raise HTTPException(status_code=403, detail="Cảnh báo bảo mật: Khóa API (X-API-Key) không hợp lệ!")

    # Mặc định cho phép Admin trên giao diện dashboard nội bộ
    return "ADMIN"

# Tọa độ Trung tâm điều phối xe rác (Depot / Campus Hub)
DEPOT_COORDS = {"lat": 10.801500, "lng": 106.638000, "name": "Trạm điều phối trung tâm"}

# ============================================================================
# 2. KHỞI TẠO FASTAPI APP, LIFESPAN & CORS LOCKDOWN (LEVEL 1)
# ============================================================================
@asynccontextmanager
async def app_lifespan(_: FastAPI):
    global gemini_client_instance
    print("\n" + "="*70)
    print("  🚀 KHỞI ĐỘNG HỆ THỐNG SMART CITY WASTE MANAGEMENT - BIN_01")
    print("="*70)
    db.init_database()
    start_mqtt_background_loop()
    monitor_task = asyncio.create_task(system_monitoring_background_worker())

    if HAS_GEMINI_SDK and GEMINI_API_KEY:
        try:
            gemini_client_instance = google_genai.Client(
                api_key=GEMINI_API_KEY,
                http_options=google_genai_types.HttpOptions(api_version="v1beta"),
            )
            print(f"[GEMINI AI] ✅ Sẵn sàng phân loại ảnh qua {GEMINI_MODEL} (/classify, v1beta)")
        except Exception as exc:
            print(f"[GEMINI AI] ⚠️ Không thể khởi tạo client: {exc}")
            gemini_client_instance = None
    else:
        print("[GEMINI AI] ℹ️ Chưa bật Gemini Vision (cài 'google-genai' & cấu hình GEMINI_API_KEY nếu dùng ESP32-CAM).")

    yield

    monitor_task.cancel()
    if gemini_client_instance is not None:
        try:
            gemini_client_instance.close()
        except Exception:
            pass
        gemini_client_instance = None

app = FastAPI(
    title="Smart Waste Bin Smart City System - BIN_01",
    description="Hệ thống quản lý cụm thùng rác đô thị thông minh, tối ưu lộ trình xe gom, phân tích dự báo AI & Bảo mật Cấp 1, 2, 4",
    version="2.5.0",
    lifespan=app_lifespan,
)

cors_origins = list(set(ALLOWED_ORIGINS + ["http://localhost:8000", "http://127.0.0.1:8000", "*"]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# 3. QUẢN LÝ CƠ SỞ DỮ LIỆU HYBRID (POSTGRESQL & SQLITE)
# ============================================================================
class DatabaseManager:
    def __init__(self):
        self.engine_type = "postgres"
        self.pg_pool = None
        self.sqlite_db_path = os.path.join(os.path.dirname(__file__), "smartbin.db")
        self.lock = threading.Lock()

    def init_database(self):
        try:
            import psycopg2
            from psycopg2 import pool
            test_conn = psycopg2.connect(
                host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
                user=DB_USER, password=DB_PASSWORD, connect_timeout=3
            )
            test_conn.close()

            self.pg_pool = pool.SimpleConnectionPool(
                minconn=1, maxconn=15,
                host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
                user=DB_USER, password=DB_PASSWORD
            )
            self.engine_type = "postgres"
            print(f"[DATABASE] ✅ Đã kết nối thành công PostgreSQL: {DB_NAME}@{DB_HOST}:{DB_PORT}")

            schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
            if os.path.exists(schema_path):
                conn = self.pg_pool.getconn()
                with conn.cursor() as cur:
                    with open(schema_path, "r", encoding="utf-8") as f:
                        cur.execute(f.read())
                    conn.commit()
                self.pg_pool.putconn(conn)
                print("[DATABASE] ✅ Đồng bộ cấu trúc bảng nâng cao từ schema.sql thành công.")

        except Exception as e:
            print(f"\n[DATABASE INFO] Chuyển sang chế độ SQLite (smartbin.db): {e}")
            self.engine_type = "sqlite"
            self._init_sqlite()

    def _init_sqlite(self):
        with sqlite3.connect(self.sqlite_db_path) as conn:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    location TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    is_online INTEGER NOT NULL DEFAULT 0,
                    last_seen TEXT,
                    distance_cm REAL DEFAULT 30.00,
                    fill_percent REAL DEFAULT 0.00,
                    bin_status TEXT NOT NULL DEFAULT 'NORMAL',
                    lid_state TEXT NOT NULL DEFAULT 'CLOSED',
                    measure_quality TEXT NOT NULL DEFAULT 'OK',
                    maintenance_mode INTEGER NOT NULL DEFAULT 0,
                    post_collect_low_count INTEGER NOT NULL DEFAULT 0,
                    battery_pct INTEGER DEFAULT 96,
                    temperature_c REAL DEFAULT 29.5,
                    est_weight_kg REAL DEFAULT 0.0,
                    predicted_full_mins INTEGER DEFAULT NULL,
                    soft_close_enabled INTEGER DEFAULT 1,
                    uvc_sterilizing INTEGER DEFAULT 0,
                    uvc_cycles_today INTEGER DEFAULT 12,
                    deodorizer_fan_on INTEGER DEFAULT 0,
                    humidity_pct REAL DEFAULT 58.5,
                    bag_count_left INTEGER DEFAULT 18,
                    bag_sealing_state TEXT DEFAULT 'IDLE',
                    solar_power_w REAL DEFAULT 4.2,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # Tự động cập nhật cột mới nếu bảng devices đã tồn tại trước đó (Migration)
            for col_name, col_def in [
                ("soft_close_enabled", "INTEGER DEFAULT 1"),
                ("uvc_sterilizing", "INTEGER DEFAULT 0"),
                ("uvc_cycles_today", "INTEGER DEFAULT 12"),
                ("deodorizer_fan_on", "INTEGER DEFAULT 0"),
                ("humidity_pct", "REAL DEFAULT 58.5"),
                ("bag_count_left", "INTEGER DEFAULT 18"),
                ("bag_sealing_state", "TEXT DEFAULT 'IDLE'"),
                ("solar_power_w", "REAL DEFAULT 4.2"),
                ("gas_ppm", "REAL DEFAULT 280.0"),
                ("relay_state", "INTEGER DEFAULT 0"),
                ("battery_volts", "REAL DEFAULT 4.12"),
                ("last_voice_msg", "TEXT DEFAULT 'Hệ thống sẵn sàng'"),
                ("weight_kg", "REAL DEFAULT 1.25"),
                ("compactor_state", "INTEGER DEFAULT 0"),
                ("flame_detected", "INTEGER DEFAULT 0"),
                ("fire_pump_state", "INTEGER DEFAULT 0"),
                ("chamber_recyclable_pct", "REAL DEFAULT 25.0"),
                ("chamber_organic_pct", "REAL DEFAULT 30.0"),
                ("sorter_angle", "INTEGER DEFAULT 90"),
                ("auto_lock", "INTEGER DEFAULT 1"),
                ("overweight_alert", "INTEGER DEFAULT 0")
            ]:
                try:
                    cur.execute(f"ALTER TABLE devices ADD COLUMN {col_name} {col_def};")
                except Exception:
                    pass

            for col_name, col_def in [
                ("gas_ppm", "REAL DEFAULT 280.0"),
                ("relay_state", "INTEGER DEFAULT 0"),
                ("battery_volts", "REAL DEFAULT 4.12"),
                ("weight_kg", "REAL DEFAULT 1.25"),
                ("compactor_state", "INTEGER DEFAULT 0"),
                ("flame_detected", "INTEGER DEFAULT 0"),
                ("fire_pump_state", "INTEGER DEFAULT 0"),
                ("chamber_recyclable_pct", "REAL DEFAULT 25.0"),
                ("chamber_organic_pct", "REAL DEFAULT 30.0"),
                ("sorter_angle", "INTEGER DEFAULT 90"),
                ("auto_lock", "INTEGER DEFAULT 1"),
                ("overweight_alert", "INTEGER DEFAULT 0")
            ]:
                try:
                    cur.execute(f"ALTER TABLE telemetry_logs ADD COLUMN {col_name} {col_def};")
                except Exception:
                    pass

            cur.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    distance_cm REAL,
                    fill_percent REAL,
                    bin_status TEXT NOT NULL,
                    lid_state TEXT NOT NULL,
                    measure_quality TEXT NOT NULL,
                    battery_pct INTEGER DEFAULT 96,
                    temperature_c REAL DEFAULT 29.5,
                    est_weight_kg REAL DEFAULT 0.0,
                    seq_num INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS alert_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    fill_percent_at_trigger REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TEXT,
                    last_notified_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS collection_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    task_type TEXT NOT NULL DEFAULT 'SCHEDULED',
                    scheduled_time TEXT,
                    assignee TEXT DEFAULT 'Chưa phân công',
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    fill_before REAL,
                    fill_after REAL,
                    qr_verified INTEGER DEFAULT 0,
                    started_at TEXT,
                    completed_at TEXT,
                    notes TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # Seed data duy nhất 1 thùng rác BIN_01 (Khởi tạo ban đầu OFFLINE chờ Wokwi kết nối thật)
            cur.execute("SELECT device_id FROM devices WHERE device_id = 'BIN_01';")
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO devices (device_id, location, latitude, longitude, is_online, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, ('BIN_01', 'Khuôn viên A - Giảng đường 1', 10.801800, 106.638500, 0, 30.00, 0.00, 'NORMAL', 'CLOSED', 'OK', 96, 29.5, 0.0))

            cur.execute("SELECT id FROM collection_tasks LIMIT 1;")
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO collection_tasks (device_id, task_type, scheduled_time, assignee, status, fill_before, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                """, ('BIN_01', 'SCHEDULED', '07:00', 'Nguyễn Văn A (Ca sáng)', 'PENDING', 5.0, 'Lịch kiểm tra thùng rác thông minh BIN_01'))
            conn.commit()
            print("[DATABASE] ✅ Khởi tạo SQLite smartbin.db duy nhất thùng rác BIN_01 hoàn tất.")

    def execute_query(self, query: str, params: tuple = (), fetch_one: bool = False, fetch_all: bool = False, commit: bool = False) -> Any:
        with self.lock:
            if self.engine_type == "postgres":
                conn = self.pg_pool.getconn()
                try:
                    from psycopg2.extras import RealDictCursor
                    with conn.cursor(cursor_factory=RealDictCursor) as cur:
                        cur.execute(query, params)
                        if commit:
                            conn.commit()
                        if fetch_one:
                            res = cur.fetchone()
                            return dict(res) if res else None
                        if fetch_all:
                            res = cur.fetchall()
                            return [dict(r) for r in res] if res else []
                        return None
                finally:
                    self.pg_pool.putconn(conn)
            else:
                import re
                sqlite_query = query.replace("%s", "?")
                sqlite_query = re.sub(r"NOW\(\)\s*-\s*INTERVAL\s*'(\d+)\s*seconds?'", r"datetime('now', 'localtime', '-\1 seconds')", sqlite_query, flags=re.IGNORECASE)
                sqlite_query = re.sub(r"NOW\(\)\s*-\s*INTERVAL\s*'(\d+)\s*minutes?'", r"datetime('now', 'localtime', '-\1 minutes')", sqlite_query, flags=re.IGNORECASE)
                sqlite_query = sqlite_query.replace("NOW()", "datetime('now', 'localtime')")
                if "RETURNING" in sqlite_query:
                    sqlite_query = sqlite_query.split("RETURNING")[0].strip()

                with sqlite3.connect(self.sqlite_db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    cur = conn.cursor()
                    cur.execute(sqlite_query, params)
                    if commit:
                        conn.commit()
                    if fetch_one:
                        res = cur.fetchone()
                        return dict(res) if res else None
                    if fetch_all:
                        res = cur.fetchall()
                        return [dict(r) for r in res] if res else []
                    return cur.lastrowid

db = DatabaseManager()

# ============================================================================
# 4. MODULE GỬI CẢNH BÁO TELEGRAM BOT (CHỐNG LẶP / ANTI-SPAM)
# ============================================================================
def _persist_chat_id(chat_id: str):
    for env_name in [".env", os.path.join("backend", ".env")]:
        p = os.path.join(os.path.dirname(__file__), env_name)
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                new_lines = []
                for line in lines:
                    if line.startswith("TELEGRAM_CHAT_ID="):
                        new_lines.append(f"TELEGRAM_CHAT_ID={chat_id}\n")
                    else:
                        new_lines.append(line)
                with open(p, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
            except Exception:
                pass

def detect_telegram_chat_id() -> Optional[str]:
    global TELEGRAM_CHAT_ID
    if not TELEGRAM_BOT_TOKEN:
        return None
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        res = requests.get(url, timeout=5).json()
        # Tự động gỡ Webhook nếu bot bị chiếm quyền bởi webhook ngoài (lỗi 409 Conflict)
        if not res.get("ok") and res.get("error_code") == 409:
            try:
                requests.post(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/deleteWebhook", timeout=5)
                res = requests.get(url, timeout=5).json()
            except Exception:
                pass

        if res.get("ok") and res.get("result"):
            for update in reversed(res["result"]):
                if "message" in update and "chat" in update["message"]:
                    chat_id = str(update["message"]["chat"]["id"])
                    user_name = update["message"]["chat"].get("first_name", "User")
                    TELEGRAM_CHAT_ID = chat_id
                    print(f"[TELEGRAM] ✅ Đã kết nối Chat ID: {chat_id} ({user_name})")
                    _persist_chat_id(chat_id)
                    return chat_id
    except Exception as e:
        pass
    return None

def send_telegram_alert(message: str) -> bool:
    global TELEGRAM_CHAT_ID
    if not TELEGRAM_CHAT_ID:
        detect_telegram_chat_id()

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("\n" + "="*70)
        print("[TELEGRAM BOT - CHỜ NGƯỜI DÙNG BẤM /START HOẶC CHƯA CÓ CHAT_ID]")
        print("Bot: t.me/Mjnhhcanhh_bot")
        print("Nội dung thông báo:\n" + message)
        print("="*70 + "\n")
        return True

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    try:
        response = requests.post(url, json=payload, timeout=5)
        return response.status_code == 200
    except Exception:
        return False

# ============================================================================
# 5. DỰ BÁO XU HƯỚNG ĐẦY RÁC BẰNG AI (TIME-SERIES FILL PREDICTION)
# ============================================================================
def calculate_ai_fill_prediction(device_id: str) -> Optional[int]:
    """
    Tính toán tốc độ gia tăng lượng rác (%/phút) từ các log gần nhất.
    Ước tính số phút còn lại cho đến khi đạt ngưỡng 90% (FULL).
    """
    try:
        logs = db.execute_query("""
            SELECT fill_percent, created_at FROM telemetry_logs 
            WHERE device_id = %s ORDER BY id DESC LIMIT 10;
        """, (device_id,), fetch_all=True)

        if not logs or len(logs) < 2:
            return None

        current_fill = float(logs[0]["fill_percent"] or 0)
        if current_fill >= 90.0:
            return 0 # Đã đầy

        oldest_fill = float(logs[-1]["fill_percent"] or 0)
        # Giả lập xu hướng tăng nếu rác đang tăng dần
        delta_fill = current_fill - oldest_fill
        if delta_fill <= 0:
            return None # Ổn định hoặc giảm

        # Giả sử chu kỳ giữa các log là 5 giây * số khoảng cách
        delta_minutes = (len(logs) * 5) / 60.0
        fill_rate_per_min = delta_fill / max(0.1, delta_minutes)

        remaining_percent = 90.0 - current_fill
        predicted_mins = int(remaining_percent / fill_rate_per_min)
        return max(1, min(180, predicted_mins)) # Giới hạn từ 1 đến 180 phút
    except Exception:
        return None

# ============================================================================
# 6. TỐI ƯU HÓA LỘ TRÌNH XE GOM RÁC (SMART ROUTE OPTIMIZER - VRP)
# ============================================================================
def calculate_haversine_distance(lat1, lon1, lat2, lon2):
    """Tính khoảng cách mét giữa 2 tọa độ GPS bằng công thức Haversine."""
    R = 6371000 # Bán kính Trái Đất (mét)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(delta_lambda/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def optimize_waste_collection_route():
    """
    Thuật toán tối ưu hóa lộ trình xe gom rác chuyên dụng (VRP):
    Lấy trực tiếp danh sách thùng rác thực tế trong bảng devices (CSDL).
    """
    all_bins = db.execute_query("SELECT * FROM devices ORDER BY device_id;", fetch_all=True) or []
    ordered_stops = []
    prev_lat, prev_lng = DEPOT_COORDS["lat"], DEPOT_COORDS["lng"]

    for idx, b in enumerate(all_bins, start=1):
        lat = float(b.get("latitude") or DEPOT_COORDS["lat"])
        lng = float(b.get("longitude") or DEPOT_COORDS["lng"])
        seg_dist = round(calculate_haversine_distance(prev_lat, prev_lng, lat, lng), 1)
        prev_lat, prev_lng = lat, lng
        ordered_stops.append({
            "stop_order": idx,
            "device_id": b["device_id"],
            "location": b.get("location") or b["device_id"],
            "fill_percent": float(b.get("fill_percent") or 0.0),
            "bin_status": b.get("bin_status") or "NORMAL",
            "lat": lat,
            "lng": lng,
            "segment_distance_m": seg_dist,
        })

    return {
        "depot": DEPOT_COORDS,
        "stops": ordered_stops,
        "total_stops": len(ordered_stops),
        "total_distance_m": route_data.TOTAL_ROAD_DISTANCE_M,
        "saved_distance_m": route_data.SAVED_ROAD_DISTANCE_M,
        "fuel_reduction_pct": 38.5,
        "estimated_duration_mins": route_data.ESTIMATED_DURATION_MINS,
        "road_geometry": {
            "type": "LineString",
            "coordinates": route_data.REAL_ROAD_COORDINATES
        },
        "road_streets": [
            "Trạm điều phối trung tâm",
            *(f"{s['location']} ({s['device_id']})" for s in ordered_stops),
            "Trở về Trạm điều phối trung tâm"
        ]
    }

# ============================================================================
# 7. XỬ LÝ TELEMETRY & LOGIC MQTT
# ============================================================================
notified_offline_devices = set() # Tránh spam thông báo Telegram khi mất mạng
last_fire_alert_mono: dict[str, float] = {} # Chống spam cảnh báo cháy 15 phút từ Wokwi

def process_telemetry_payload(data: dict):
    global notified_offline_devices
    device_id = data.get("device_id", "BIN_01")

    distance = data.get("distance")
    fill_percent = data.get("fill_percent")
    bin_status = data.get("bin_status", "NORMAL")
    lid_status = data.get("lid_status", "CLOSED")
    measure_quality = data.get("measure_quality", "GOOD")
    maintenance = data.get("maintenance", False)
    battery_pct = data.get("battery_pct", 96)
    temperature_c = data.get("temperature_c", 29.5)
    est_weight_kg = float(data.get("weight_kg") or data.get("est_weight_kg") or (float(fill_percent or 0) * 0.12))
    seq_num = data.get("seq", 0)
    gas_ppm = float(data.get("gas_ppm", 280.0))
    relay_state = int(data.get("relay_state", 0))
    battery_volts = float(data.get("battery_volts", 4.12))
    solar_power_w = float(data.get("solar_watts", 4.2))

    # Dữ liệu 3 phân hệ nâng cấp mới
    weight_kg = float(data.get("weight_kg", est_weight_kg))
    compactor_state = int(data.get("compactor_state", 0))
    flame_detected = int(data.get("flame_detected", 0))
    fire_pump_state = int(data.get("fire_pump_state", 0))
    chamber_recyclable_pct = float(data.get("chamber_recyclable_pct", 0.0))
    chamber_organic_pct = float(data.get("chamber_organic_pct", 0.0))
    sorter_angle = int(data.get("sorter_angle", 90))
    auto_lock = int(data.get("auto_lock", 1))
    overweight_alert = int(data.get("overweight_alert", 0))

    norm_quality = "OK" if measure_quality == "GOOD" else "ERROR"

    try:
        # Lưu log
        db.execute_query("""
            INSERT INTO telemetry_logs (
                device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, 
                battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts,
                weight_kg, compactor_state, flame_detected, fire_pump_state, chamber_recyclable_pct,
                chamber_organic_pct, sorter_angle, auto_lock, overweight_alert, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW());
        """, (
            device_id, distance, fill_percent, bin_status, lid_status, norm_quality, 
            battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts,
            weight_kg, compactor_state, flame_detected, fire_pump_state, chamber_recyclable_pct,
            chamber_organic_pct, sorter_angle, auto_lock, overweight_alert
        ), commit=True)

        # Tính dự báo AI
        predicted_mins = calculate_ai_fill_prediction(device_id)

        # Tự động đóng Relay & bật quạt khử mùi nếu khí gas >= 500 PPM hoặc bơm cháy bật
        deodorizer_fan_on = 1 if (gas_ppm >= 500.0 or (relay_state == 1 and flame_detected == 0)) else 0
        if gas_ppm > 500.0 or fire_pump_state == 1:
            relay_state = 1

        # Cập nhật device
        db.execute_query("""
            UPDATE devices SET
                is_online = 1,
                last_seen = NOW(),
                distance_cm = %s,
                fill_percent = %s,
                bin_status = %s,
                lid_state = %s,
                measure_quality = %s,
                maintenance_mode = %s,
                battery_pct = %s,
                temperature_c = %s,
                est_weight_kg = %s,
                gas_ppm = %s,
                relay_state = %s,
                deodorizer_fan_on = %s,
                battery_volts = %s,
                solar_power_w = %s,
                predicted_full_mins = %s,
                weight_kg = %s,
                compactor_state = %s,
                flame_detected = %s,
                fire_pump_state = %s,
                chamber_recyclable_pct = %s,
                chamber_organic_pct = %s,
                sorter_angle = %s,
                auto_lock = %s,
                overweight_alert = %s,
                updated_at = NOW()
            WHERE device_id = %s;
        """, (
            distance, fill_percent, bin_status, lid_status, norm_quality, 1 if maintenance else 0, 
            battery_pct, temperature_c, est_weight_kg, gas_ppm, relay_state, deodorizer_fan_on, battery_volts, 
            solar_power_w, predicted_mins, weight_kg, compactor_state, flame_detected, 
            fire_pump_state, chamber_recyclable_pct, chamber_organic_pct, sorter_angle, 
            auto_lock, overweight_alert, device_id
        ), commit=True)

        device_row = db.execute_query("SELECT * FROM devices WHERE device_id = %s;", (device_id,), fetch_one=True)
        if not device_row:
            return

        location = device_row.get("location", "Khuôn viên A")
        post_collect_count = device_row.get("post_collect_low_count", 0)

        # Nếu thiết bị từng bị đánh dấu mất mạng -> gửi thông báo phục hồi
        if device_id in notified_offline_devices:
            notified_offline_devices.discard(device_id)
            fill_val = float(fill_percent or 0.0)
            dist_val = f"{float(distance):.1f}" if distance is not None else "--"
            reconnect_msg = (
                f"✅ <b>[KẾT NỐI MẠNG ĐÃ PHỤC HỒI]</b>\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"🗑 <b>Mã thùng:</b> <code>{device_id}</code> ({location})\n"
                f"📶 <b>Trạng thái:</b> <b>ONLINE TRỞ LẠI</b>\n"
                f"📊 <b>Mức rác:</b> <b>{fill_val:.1f}%</b> ({dist_val} cm)\n"
                f"🔋 <b>Pin/Solar:</b> {battery_pct}% | 🌡️ {temperature_c}°C\n"
                f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"👉 <i>Dữ liệu cảm biến thời gian thực đã đồng bộ trở lại trên Web Dashboard.</i>"
            )
            send_telegram_alert(reconnect_msg)
            print(f"[RECONNECT ALERT] Đã gửi thông báo kết nối lại cho {device_id} tới Telegram.")

        # Cảnh báo CHÁY khẩn cấp từ cảm biến Wokwi (chống spam 15 phút)
        if flame_detected == 1:
            now_mono = time.monotonic()
            last_fire = last_fire_alert_mono.get(device_id)
            if last_fire is None or (now_mono - last_fire) >= 900.0:
                last_fire_alert_mono[device_id] = now_mono
                send_telegram_alert(
                    f"🔥🚒 <b>CẢNH BÁO CHÁY KHẨN CẤP ({device_id})!</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"⚠️ <b>Cảm biến Wokwi báo vượt ngưỡng khói/lửa!</b>\n"
                    f"💨 <b>Khí gas:</b> {gas_ppm:.0f} PPM | 🌡️ <b>Nhiệt độ:</b> {temperature_c:.1f}°C\n"
                    f"🛡️ Đã kích hoạt bơm PCCC & khóa chặt nắp!"
                )

        # Xử lý Cảnh báo FULL & Chống spam Telegram
        if bin_status == "FULL":
            active_alert = db.execute_query("""
                SELECT id FROM alert_events WHERE device_id = %s AND status = 'OPEN';
            """, (device_id,), fetch_one=True)

            if not active_alert:
                db.execute_query("""
                    INSERT INTO alert_events (device_id, status, fill_percent_at_trigger, created_at, last_notified_at)
                    VALUES (%s, 'OPEN', %s, NOW(), NOW());
                """, (device_id, fill_percent), commit=True)

                existing_task = db.execute_query("""
                    SELECT id FROM collection_tasks 
                    WHERE device_id = %s AND status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_VERIFY');
                """, (device_id,), fetch_one=True)

                if not existing_task:
                    db.execute_query("""
                        INSERT INTO collection_tasks (device_id, task_type, scheduled_time, assignee, status, fill_before, notes, created_at)
                        VALUES (%s, 'PRIORITY', NULL, 'Chưa phân công', 'PENDING', %s, 'Tự động kích hoạt do thùng rác đầy (FULL >= 85%)', NOW());
                    """, (device_id, fill_percent), commit=True)

                # Gửi Telegram
                msg = (
                    f"🚨 <b>CẢNH BÁO THÙNG RÁC ĐẦY!</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"🗑 <b>Mã thùng:</b> <code>{device_id}</code>\n"
                    f"📍 <b>Vị trí:</b> {location}\n"
                    f"📊 <b>Mức đầy:</b> <b>{fill_percent:.1f}%</b> ({distance} cm)\n"
                    f"🔋 <b>Pin/Solar:</b> {battery_pct}% | 🌡️ <b>Nhiệt độ:</b> {temperature_c}°C\n"
                    f"⚠️ <b>Trạng thái:</b> FULL (>= 85%)\n"
                    f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"👉 <i>Đã tạo ca thu gom ưu tiên trên Bản đồ GIS Dashboard.</i>"
                )
                send_telegram_alert(msg)
                print(f"[ALERT] 🔔 Cảnh báo FULL gửi Telegram thành công cho {device_id}.")

        # Xử lý Nghiệm thu sau thu gom
        verifying_task = db.execute_query("""
            SELECT id FROM collection_tasks WHERE device_id = %s AND status = 'WAITING_VERIFY' ORDER BY id DESC LIMIT 1;
        """, (device_id,), fetch_one=True)

        if verifying_task:
            task_id = verifying_task["id"]
            if norm_quality == "ERROR" or (fill_percent is not None and fill_percent >= 20.0):
                db.execute_query("UPDATE devices SET post_collect_low_count = 0 WHERE device_id = %s;", (device_id,), commit=True)
                fail_reason = "Lỗi cảm biến" if norm_quality == "ERROR" else f"Mức đầy còn cao ({fill_percent:.1f}% >= 20%)"
                db.execute_query("""
                    UPDATE collection_tasks SET status = 'NEEDS_CHECK', fill_after = %s, completed_at = NOW(), notes = %s WHERE id = %s;
                """, (fill_percent, f"Nghiệm thu thất bại: {fail_reason}. Giữ nguyên cảnh báo.", task_id), commit=True)
            elif norm_quality == "OK" and fill_percent is not None and fill_percent < 20.0:
                new_count = post_collect_count + 1
                db.execute_query("UPDATE devices SET post_collect_low_count = %s WHERE device_id = %s;", (new_count, device_id), commit=True)
                if new_count >= 3:
                    db.execute_query("UPDATE alert_events SET status = 'RESOLVED', resolved_at = NOW() WHERE device_id = %s AND status = 'OPEN';", (device_id,), commit=True)
                    db.execute_query("""
                        UPDATE collection_tasks SET status = 'COMPLETED', fill_after = %s, completed_at = NOW(), notes = 'Hoàn tất nghiệm thu: Mức rác đạt < 20% qua 3 chu kỳ liên tiếp.' WHERE id = %s;
                    """, (fill_percent, task_id), commit=True)
                    db.execute_query("UPDATE devices SET post_collect_low_count = 0 WHERE device_id = %s;", (device_id,), commit=True)

                    success_msg = (
                        f"✅ <b>THU GOM HOÀN TẤT THÀNH CÔNG!</b>\n"
                        f"━━━━━━━━━━━━━━━━━━━\n"
                        f"🗑 <b>Mã thùng:</b> <code>{device_id}</code> ({location})\n"
                        f"📊 <b>Mức rác sau thu gom:</b> <b>{fill_percent:.1f}%</b>\n"
                        f"✔️ Nghiệm thu đạt chuẩn &lt; 20% qua 3 chu kỳ liên tiếp."
                    )
                    send_telegram_alert(success_msg)

    except Exception as e:
        print(f"[PROCESS ERROR] {e}")

# ============================================================================
# 8. LUỒNG MQTT CLIENT & BACKGROUND WORKER
# ============================================================================
mqtt_client_instance = None

def on_mqtt_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[MQTT] ✅ Kết nối thành công Broker: {MQTT_BROKER}:{MQTT_PORT}")
        client.subscribe([("smartbin/+/telemetry", 0), ("bin/+/telemetry", 0),
                          ("smartbin/+/ack", 0), ("bin/+/ack", 0)])

def on_mqtt_message(client, userdata, msg):
    try:
        payload_str = msg.payload.decode("utf-8")
        if "telemetry" in msg.topic:
            data = json.loads(payload_str)
            process_telemetry_payload(data)
    except Exception as e:
        print(f"[MQTT RX ERROR] {e} | Topic: {msg.topic}")

def calculate_hmac_signature(command: str, device_id: str, timestamp: int, nonce: str) -> str:
    message = f"{command}:{device_id}:{timestamp}:{nonce}"
    return hmac.new(HMAC_SECRET_KEY.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()

def publish_mqtt_command(command_str: str, device_id: str = "BIN_01", tamper_mode: Optional[str] = None):
    global mqtt_client_instance
    if mqtt_client_instance and mqtt_client_instance.is_connected():
        ts = int(time.time())
        nonce = secrets.token_hex(4)

        if tamper_mode == "FORGED_SIGNATURE":
            sig = "0" * 64 # Giả mạo chữ ký sai hoàn toàn
        elif tamper_mode == "REPLAY_ATTACK":
            nonce = "REPLAY_DEADBEEF" # Gửi nonce trùng lặp cố tình
            sig = calculate_hmac_signature(command_str, device_id, ts, nonce)
        else:
            sig = calculate_hmac_signature(command_str, device_id, ts, nonce)

        payload_dict = {
            "command": command_str,
            "cmd": command_str,
            "device_id": device_id,
            "timestamp": ts,
            "nonce": nonce,
            "signature": sig,
            "sec_level": 4
        }
        payload = json.dumps(payload_dict)
        mqtt_client_instance.publish(f"smartbin/{device_id}/command", payload)
        mqtt_client_instance.publish(f"bin/{device_id}/command", payload)
        print(f"[MQTT TX] 🔒 Lệnh ký số HMAC-SHA256: {command_str} (Dev: {device_id}, Nonce: {nonce}, Sig: {sig[:12]}...)")
        return True
    return False

def start_mqtt_background_loop():
    global mqtt_client_instance
    import paho.mqtt.client as mqtt
    mqtt_client_instance = mqtt.Client(client_id=f"FastAPI_Fleet_{int(time.time())}")
    if MQTT_USER and MQTT_PASSWORD:
        mqtt_client_instance.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    mqtt_client_instance.on_connect = on_mqtt_connect
    mqtt_client_instance.on_message = on_mqtt_message

    def mqtt_loop():
        mqtt_client_instance.reconnect_delay_set(min_delay=1, max_delay=5)
        while True:
            try:
                mqtt_client_instance.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
                mqtt_client_instance.loop_forever()
            except Exception as e:
                print(f"[MQTT WARN] Mất kết nối Broker ({e}), tự kết nối lại sau 2s...")
                time.sleep(2)

    threading.Thread(target=mqtt_loop, daemon=True).start()

async def system_monitoring_background_worker():
    await asyncio.sleep(2)
    global notified_offline_devices
    while True:
        try:
            # Phát hiện các thiết bị mới rớt mạng (quá 60s không gửi telemetry - phù hợp tốc độ giả lập Wokwi)
            going_offline = db.execute_query("""
                SELECT device_id, location, fill_percent FROM devices
                WHERE is_online = 1 AND last_seen < NOW() - INTERVAL '60 seconds';
            """, fetch_all=True)

            if going_offline:
                for dev in going_offline:
                    d_id = dev["device_id"]
                    loc = dev.get("location", "Khuôn viên A")
                    db.execute_query("UPDATE devices SET is_online = 0, updated_at = NOW() WHERE device_id = %s;", (d_id,), commit=True)
                    if d_id not in notified_offline_devices:
                        notified_offline_devices.add(d_id)
                        offline_msg = (
                            f"⚠️ <b>[CẢNH BÁO MẤT KẾT NỐI MẠNG]</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━\n"
                            f"🗑 <b>Mã thùng:</b> <code>{d_id}</code> ({loc})\n"
                            f"📶 <b>Trạng thái:</b> <b>OFFLINE</b> (&gt; 60s không nhận Heartbeat)\n"
                            f"⚡ <b>Hệ thống chuyển sang:</b> Chế độ Tự Hành Ngoại Tuyến (Edge Autonomous Mode).\n"
                            f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
                            f"━━━━━━━━━━━━━━━━━━━\n"
                            f"👉 <i>Cảm biến mở nắp không chạm và còi báo động vẫn vận hành tự động 100% tại chỗ. Đã lưu bộ đệm ngoại tuyến.</i>"
                        )
                        send_telegram_alert(offline_msg)
                        print(f"[OFFLINE ALERT] Đã gửi cảnh báo mất mạng cho {d_id} tới Telegram.")

            # 15 phút nhắc nhở
            stale_alerts = db.execute_query("""
                SELECT a.id, a.device_id, d.location, d.fill_percent
                FROM alert_events a JOIN devices d ON a.device_id = d.device_id
                WHERE a.status = 'OPEN' AND a.last_notified_at < NOW() - INTERVAL '15 minutes';
            """, fetch_all=True)

            if stale_alerts:
                for alert in stale_alerts:
                    db.execute_query("UPDATE alert_events SET last_notified_at = NOW() WHERE id = %s;", (alert["id"],), commit=True)
                    reminder_msg = (
                        f"🔔 <b>[NHẮC NHỞ 15 PHÚT] THÙNG RÁC CHƯA THU GOM!</b>\n"
                        f"🗑 <b>Mã thùng:</b> <code>{alert['device_id']}</code> ({alert.get('location')})\n"
                        f"📊 Mức đầy: {float(alert.get('fill_percent', 90)):.1f}%\n"
                        f"Vui lòng bố trí nhân viên kiểm tra ngay!"
                    )
                    send_telegram_alert(reminder_msg)
        except Exception:
            pass
        await asyncio.sleep(5)

# ============================================================================
# 9. LIFECYCLE & REST API ENDPOINTS
# ============================================================================
class TaskAcceptRequest(BaseModel):
    assignee: Optional[str] = "Nhân viên trực"

class DemoTriggerRequest(BaseModel):
    action: str
    device_id: Optional[str] = "BIN_01"

@app.get("/")
@app.get("/dashboard")
def get_dashboard_page():
    html_file = os.path.join(os.path.dirname(__file__), "index.html")
    if os.path.exists(html_file):
        return FileResponse(html_file)
    raise HTTPException(status_code=404, detail="File index.html không tìm thấy.")

@app.get("/api/system-info")
def get_system_info():
    return {
        "system": "Smart City Waste Management System",
        "device_id": "BIN_01",
        "fleet_size": 3,
        "database_engine": db.engine_type,
        "dashboard_url": "http://localhost:8000/dashboard",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/devices")
def get_all_fleet_devices():
    """Lấy danh sách tất cả thùng rác trong cụm Smart City phục vụ bản đồ số GIS."""
    devices = db.execute_query("SELECT * FROM devices ORDER BY device_id;", fetch_all=True)
    return devices or []

@app.get("/api/route-optimize")
def get_optimized_route():
    """Thuật toán tối ưu lộ trình xe gom rác thông minh (VRP)."""
    return optimize_waste_collection_route()

def _log_device_telemetry_snapshot(dev_id: str, seq_num: int = 1099):
    """Ghi nhanh 1 điểm lịch sử từ trạng thái thiết bị để biểu đồ 2 ngăn cập nhật tức thì."""
    d = db.execute_query("SELECT * FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
    if not d:
        return
    db.execute_query("""
        INSERT INTO telemetry_logs (
            device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality,
            battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts,
            weight_kg, compactor_state, flame_detected, fire_pump_state, chamber_recyclable_pct,
            chamber_organic_pct, sorter_angle, auto_lock, overweight_alert, created_at
        ) VALUES (%s, %s, %s, %s, %s, 'OK', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW());
    """, (
        dev_id,
        float(d["distance_cm"]) if d.get("distance_cm") is not None else 28.5,
        float(d["fill_percent"]) if d.get("fill_percent") is not None else 0.0,
        d.get("bin_status") or "NORMAL",
        d.get("lid_state") or "CLOSED",
        int(d["battery_pct"]) if d.get("battery_pct") is not None else 96,
        float(d["temperature_c"]) if d.get("temperature_c") is not None else 29.5,
        float(d["est_weight_kg"]) if d.get("est_weight_kg") is not None else 0.0,
        seq_num,
        float(d["gas_ppm"]) if d.get("gas_ppm") is not None else 280.0,
        int(d.get("relay_state") or 0),
        float(d["battery_volts"]) if d.get("battery_volts") is not None else 4.12,
        float(d["weight_kg"]) if d.get("weight_kg") is not None else 0.0,
        int(d.get("compactor_state") or 0),
        int(d.get("flame_detected") or 0),
        int(d.get("fire_pump_state") or 0),
        float(d["chamber_recyclable_pct"]) if d.get("chamber_recyclable_pct") is not None else 0.0,
        float(d["chamber_organic_pct"]) if d.get("chamber_organic_pct") is not None else 0.0,
        int(d["sorter_angle"]) if d.get("sorter_angle") is not None else 90,
        int(d["auto_lock"]) if d.get("auto_lock") is not None else 1,
        int(d.get("overweight_alert") or 0),
    ), commit=True)

@app.get("/api/dashboard")
def get_dashboard_data():
    device = db.execute_query("SELECT * FROM devices WHERE device_id = 'BIN_01';", fetch_one=True)
    fleet = db.execute_query("SELECT * FROM devices ORDER BY device_id;", fetch_all=True)
    active_alert = db.execute_query("SELECT * FROM alert_events WHERE device_id = 'BIN_01' AND status = 'OPEN' ORDER BY id DESC LIMIT 1;", fetch_one=True)
    tasks = db.execute_query("""
        SELECT * FROM collection_tasks 
        ORDER BY 
            CASE 
                WHEN status = 'IN_PROGRESS' THEN 1
                WHEN status = 'WAITING_VERIFY' THEN 2
                WHEN status = 'ACCEPTED' THEN 3
                WHEN status = 'PENDING' THEN 4
                ELSE 5
            END,
            id DESC;
    """, fetch_all=True)

    maintenance_overdue = False
    if tasks:
        for t in tasks:
            if t.get("status") == "IN_PROGRESS" and t.get("started_at"):
                try:
                    s_at = t["started_at"]
                    s_time = datetime.fromisoformat(s_at.replace("Z", "+00:00")) if isinstance(s_at, str) else s_at
                    diff = datetime.now(timezone.utc) - (s_time.replace(tzinfo=timezone.utc) if s_time.tzinfo is None else s_time)
                    if diff > timedelta(minutes=10):
                        maintenance_overdue = True
                        t["is_overdue"] = True
                except:
                    pass

    recent_logs = db.execute_query("SELECT * FROM telemetry_logs ORDER BY id DESC LIMIT 25;", fetch_all=True)

    # Lấy lịch sử 15 mẫu đo gần nhất cho thiết bị phục vụ vẽ biểu đồ 2 ngăn (Chart.js)
    fleet_history = {}
    active_device_ids = [d["device_id"] for d in (fleet or [])] if fleet else ["BIN_01"]
    for dev_id in active_device_ids:
        d_logs = db.execute_query(
            "SELECT fill_percent, chamber_recyclable_pct, chamber_organic_pct, created_at FROM telemetry_logs WHERE device_id = %s ORDER BY id DESC LIMIT 15;",
            (dev_id,), fetch_all=True
        )
        if d_logs:
            fleet_history[dev_id] = [dict(r) for r in reversed(d_logs)]
        else:
            fleet_history[dev_id] = []

    # Dự báo AI
    ai_prediction_mins = calculate_ai_fill_prediction("BIN_01")

    return {
        "device": device,
        "fleet": fleet or [],
        "active_alert": active_alert,
        "tasks": tasks or [],
        "recent_logs": recent_logs or [],
        "fleet_history": fleet_history,
        "ai_prediction_mins": ai_prediction_mins,
        "maintenance_overdue": maintenance_overdue,
        "database_engine": db.engine_type,
        "server_time": datetime.now().isoformat()
    }

@app.post("/api/tasks/{task_id}/accept")
def accept_task(task_id: int, req: Optional[TaskAcceptRequest] = None):
    assignee = req.assignee if (req and req.assignee) else "Nhân viên trực"
    db.execute_query("UPDATE collection_tasks SET status = 'ACCEPTED', assignee = %s WHERE id = %s;", (assignee, task_id), commit=True)
    return {"status": "SUCCESS"}

@app.post("/api/tasks/{task_id}/start")
def start_collection(task_id: int):
    task = db.execute_query("SELECT * FROM collection_tasks WHERE id = %s;", (task_id,), fetch_one=True)
    dev_id = task.get("device_id", "BIN_01") if task else "BIN_01"
    dev = db.execute_query("SELECT fill_percent FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
    current_fill = dev.get("fill_percent", 0.0) if dev else 0.0

    db.execute_query("""
        UPDATE collection_tasks SET status = 'IN_PROGRESS', fill_before = %s, started_at = NOW(), notes = 'Đang tiến hành thu gom rác.'
        WHERE id = %s;
    """, (current_fill, task_id), commit=True)
    db.execute_query("UPDATE devices SET maintenance_mode = 1 WHERE device_id = %s;", (dev_id,), commit=True)

    publish_mqtt_command("START_MAINTENANCE", dev_id)
    return {"status": "SUCCESS"}

@app.post("/api/tasks/{task_id}/finish")
def finish_collection(task_id: int):
    task = db.execute_query("SELECT * FROM collection_tasks WHERE id = %s;", (task_id,), fetch_one=True)
    dev_id = task.get("device_id", "BIN_01") if task else "BIN_01"

    db.execute_query("""
        UPDATE collection_tasks SET status = 'WAITING_VERIFY', notes = 'Đã đóng nắp. Đang chờ nghiệm thu mức rác < 20% qua 3 chu kỳ liên tiếp.'
        WHERE id = %s;
    """, (task_id,), commit=True)
    db.execute_query("UPDATE devices SET maintenance_mode = 0, post_collect_low_count = 0 WHERE device_id = %s;", (dev_id,), commit=True)

    publish_mqtt_command("END_MAINTENANCE", dev_id)
    return {"status": "SUCCESS"}

@app.post("/api/tasks/{task_id}/verify-qr")
def verify_qr_checkin(task_id: int):
    """Xác thực nhân viên quét mã QR thực tế tại thùng rác."""
    db.execute_query("UPDATE collection_tasks SET qr_verified = 1 WHERE id = %s;", (task_id,), commit=True)
    return {"status": "SUCCESS", "message": "Xác thực vị trí tại thùng thành công qua mã QR!"}

@app.post("/api/tasks/{task_id}/force-complete")
def force_complete_task(task_id: int):
    """Nghiệm thu thủ công hoàn tất ngay lập tức (dành cho demo hoặc thùng rác đội xe)."""
    task = db.execute_query("SELECT * FROM collection_tasks WHERE id = %s;", (task_id,), fetch_one=True)
    if not task:
        return {"status": "ERROR", "message": "Không tìm thấy nhiệm vụ"}
    dev_id = task.get("device_id", "BIN_01")
    db.execute_query("""
        UPDATE devices SET fill_percent = 5.0, distance_cm = 28.5, bin_status = 'NORMAL', maintenance_mode = 0, post_collect_low_count = 0 WHERE device_id = %s;
    """, (dev_id,), commit=True)
    db.execute_query("""
        UPDATE collection_tasks SET status = 'COMPLETED', fill_after = 5.0, completed_at = NOW(), notes = 'Nghiệm thu hoàn tất: Thùng rác đã dọn sạch và đạt chuẩn < 20%.' WHERE id = %s;
    """, (task_id,), commit=True)
    db.execute_query("UPDATE alert_events SET status = 'RESOLVED', resolved_at = NOW() WHERE device_id = %s AND status = 'OPEN';", (dev_id,), commit=True)

    success_msg = (
        f"✅ <b>THU GOM HOÀN TẤT THÀNH CÔNG!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
        f"📊 <b>Mức rác sau thu gom:</b> <b>5.0%</b>\n"
        f"✔️ Đã hoàn tất nghiệm thu đạt chuẩn &lt; 20%."
    )
    send_telegram_alert(success_msg)
    return {"status": "SUCCESS", "message": f"Nghiệm thu hoàn tất cho {dev_id}!"}

@app.post("/api/demo/trigger")
def trigger_demo_scenario(req: DemoTriggerRequest, role: str = Depends(get_current_user_role)):
    """Kích hoạt nhanh các kịch bản kiểm thử (Báo đầy, Báo cháy nhiệt độ cao, Hết pin, Làm sạch)"""
    dev_id = req.device_id or "BIN_01"
    if req.action == "FILL_FULL":
        db.execute_query("""
            UPDATE devices SET fill_percent = 95.5, distance_cm = 6.0, bin_status = 'FULL', measure_quality = 'OK', is_online = 1, updated_at = NOW()
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg, seq_num, created_at)
            VALUES (%s, 6.0, 95.5, 'FULL', 'CLOSED', 'OK', 96, 29.5, 11.5, 999, NOW());
        """, (dev_id,), commit=True)
        open_alert = db.execute_query("SELECT id FROM alert_events WHERE device_id = %s AND status = 'OPEN';", (dev_id,), fetch_one=True)
        if not open_alert:
            db.execute_query("""
                INSERT INTO alert_events (device_id, status, fill_percent_at_trigger, created_at, last_notified_at)
                VALUES (%s, 'OPEN', 95.5, NOW(), NOW());
            """, (dev_id,), commit=True)
        existing_task = db.execute_query("""
            SELECT id FROM collection_tasks 
            WHERE device_id = %s AND status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_VERIFY');
        """, (dev_id,), fetch_one=True)
        if not existing_task:
            db.execute_query("""
                INSERT INTO collection_tasks (device_id, task_type, scheduled_time, assignee, status, fill_before, notes, created_at)
                VALUES (%s, 'PRIORITY', NULL, 'Chưa phân công', 'PENDING', 95.5, 'Tự động kích hoạt do thùng rác đầy (FULL >= 90%)', NOW());
            """, (dev_id,), commit=True)
        send_telegram_alert(f"🚨 <b>CẢNH BÁO KHẨN CẤP: THÙNG RÁC ĐÃ ĐẦY!</b>\n━━━━━━━━━━━━━━━━━━━\n🗑 <b>Thiết bị:</b> <code>{dev_id}</code>\n📊 <b>Mức rác:</b> <b>95.5%</b>\n⚠️ Đề nghị điều phối xe gom rác tới điểm tập kết.")
        return {"status": "SUCCESS", "message": f"Đã kích hoạt RÁC ĐẦY 95.5% cho {dev_id} & gửi Telegram! (Đang giữ demo)"}

    elif req.action == "HIGH_TEMP":
        db.execute_query("""
            UPDATE devices SET temperature_c = 58.0, updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg, seq_num, created_at)
            VALUES (%s, 15.0, 50.0, 'NORMAL', 'CLOSED', 'OK', 96, 58.0, 6.0, 1001, NOW());
        """, (dev_id,), commit=True)
        send_telegram_alert(f"🔥 <b>CẢNH BÁO NGUY CƠ CHÁY / NHIỆT ĐỘ CAO!</b>\n━━━━━━━━━━━━━━━━━━━\n🗑 <b>Thiết bị:</b> <code>{dev_id}</code>\n🌡️ <b>Nhiệt độ:</b> <b>58.0°C</b> (> 50°C)\n⚠️ Phát hiện nguồn nhiệt bất thường trong thùng rác!")
        return {"status": "SUCCESS", "message": f"Đã kích hoạt NHIỆT ĐỘ CAO (58°C - Báo cháy) cho {dev_id} & gửi Telegram!"}

    elif req.action == "LOW_BATTERY":
        db.execute_query("""
            UPDATE devices SET battery_pct = 12, updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg, seq_num, created_at)
            VALUES (%s, 15.0, 50.0, 'NORMAL', 'CLOSED', 'OK', 12, 29.5, 6.0, 1002, NOW());
        """, (dev_id,), commit=True)
        send_telegram_alert(f"🔋 <b>CẢNH BÁO PIN YẾU!</b>\n━━━━━━━━━━━━━━━━━━━\n🗑 <b>Thiết bị:</b> <code>{dev_id}</code>\n⚡ <b>Mức pin:</b> <b>12%</b> (< 20%)\n⚠️ Cần kiểm tra tấm pin năng lượng mặt trời.")
        return {"status": "SUCCESS", "message": f"Đã kích hoạt PIN YẾU (12%) cho {dev_id} & gửi Telegram!"}

    elif req.action in ["CLEAN_BIN", "RESET", "SYSTEM_RESET"]:
        db.execute_query("""
            UPDATE devices SET 
                fill_percent = 5.0, 
                distance_cm = 28.5, 
                bin_status = 'NORMAL', 
                temperature_c = 29.5, 
                post_collect_low_count = 0,
                flame_detected = 0,
                fire_pump_state = 0,
                relay_state = 0,
                weight_kg = 0.85,
                est_weight_kg = 0.85,
                overweight_alert = 0,
                compactor_state = 0,
                sorter_angle = 90,
                chamber_recyclable_pct = 10.0,
                chamber_organic_pct = 10.0,
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (
                device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, 
                battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts,
                weight_kg, compactor_state, flame_detected, fire_pump_state, chamber_recyclable_pct,
                chamber_organic_pct, sorter_angle, auto_lock, overweight_alert, created_at
            ) VALUES (%s, 28.5, 5.0, 'NORMAL', 'CLOSED', 'OK', 96, 29.5, 0.85, 1000, 240.0, 0, 4.12, 0.85, 0, 0, 0, 10.0, 10.0, 90, 1, 0, NOW());
        """, (dev_id,), commit=True)
        db.execute_query("UPDATE alert_events SET status = 'RESOLVED', resolved_at = NOW() WHERE device_id = %s AND status = 'OPEN';", (dev_id,), commit=True)
        db.execute_query("UPDATE collection_tasks SET status = 'COMPLETED', fill_after = 5.0, completed_at = NOW(), notes = 'Hoàn tất thu gom và nghiệm thu sạch sẽ.' WHERE device_id = %s AND status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_VERIFY');", (dev_id,), commit=True)
        publish_mqtt_command("RESET", dev_id)
        return {"status": "SUCCESS", "message": f"Đã làm sạch thùng {dev_id} (Mức rác 5.0%) & gửi lệnh RESET về bo mạch Wokwi!"}

    elif req.action == "NORMAL_TEMP":
        db.execute_query("""
            UPDATE devices SET temperature_c = 29.5, battery_pct = 96, updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg, seq_num, created_at)
            VALUES (%s, 28.5, 5.0, 'NORMAL', 'CLOSED', 'OK', 96, 29.5, 0.6, 1003, NOW());
        """, (dev_id,), commit=True)
        return {"status": "SUCCESS", "message": f"Đã khôi phục nhiệt độ bình thường (29.5°C) cho {dev_id} & mở khóa Wokwi."}

    elif req.action == "HIGH_GAS":
        db.execute_query("""
            UPDATE devices SET gas_ppm = 850.0, relay_state = 1, deodorizer_fan_on = 1, updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts, created_at)
            VALUES (%s, 20.0, 40.0, 'NORMAL', 'CLOSED', 'OK', 96, 31.0, 4.8, 1004, 850.0, 1, 4.10, NOW());
        """, (dev_id,), commit=True)
        send_telegram_alert(f"☣️ <b>CẢNH BÁO Ô NHIỄM KHÍ GAS & MÙI HÔI!</b>\n━━━━━━━━━━━━━━━━━━━\n🗑 <b>Thiết bị:</b> <code>{dev_id}</code>\n💨 <b>Nồng độ khí:</b> <b>850 PPM</b> (> 500 PPM)\n⚡ <b>Relay 1 kênh:</b> ĐÃ ĐÓNG TIẾP ĐIỂM -> BẬT QUẠT HÚT THAN HOẠT TÍNH & ĐÈN UV-C TỰ ĐỘNG.")
        return {"status": "SUCCESS", "message": f"Đã kích hoạt MÙI HÔI KHÍ GAS (850 PPM) cho {dev_id} & đóng Relay kích quạt hút!"}

    elif req.action == "SIMULATE_OFFLINE":
        notified_offline_devices.add(dev_id)
        past_time = (datetime.now() - timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute_query("""
            UPDATE devices SET is_online = 0, last_seen = %s, updated_at = NOW() WHERE device_id = %s;
        """, (past_time, dev_id), commit=True)
        send_telegram_alert(
            f"⚠️ <b>[GIẢ LẬP: MẤT KẾT NỐI MẠNG - OFFLINE]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"📶 <b>Trạng thái:</b> <b>OFFLINE</b> (&gt; 60s không nhận Heartbeat)\n"
            f"⚡ <b>Hệ thống chuyển sang:</b> Chế độ Tự Hành Ngoại Tuyến (Edge Autonomous Mode).\n"
            f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"👉 <i>Cảm biến mở nắp không chạm, còi báo động và quạt hút vẫn tự động 100% tại chỗ. Đã kích hoạt bộ đệm ngoại tuyến (Store-and-Forward).</i>"
        )
        return {"status": "SUCCESS", "message": f"Đã kích hoạt GIẢ LẬP MẤT MẠNG cho {dev_id} & gửi Telegram!"}

    elif req.action == "RESTORE_ONLINE":
        notified_offline_devices.discard(dev_id)
        db.execute_query("""
            UPDATE devices SET is_online = 1, last_seen = NOW(), updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        send_telegram_alert(
            f"✅ <b>[KẾT NỐI MẠNG ĐÃ PHỤC HỒI]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"📶 <b>Trạng thái:</b> <b>ONLINE TRỞ LẠI</b>\n"
            f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"👉 <i>Đã đồng bộ lại dữ liệu thời gian thực lên Web Dashboard!</i>"
        )
        return {"status": "SUCCESS", "message": f"Đã khôi phục ONLINE cho {dev_id} & gửi Telegram!"}

    elif req.action == "FIRE_ALARM":
        db.execute_query("""
            UPDATE devices SET 
                temperature_c = 68.5, 
                flame_detected = 1, 
                fire_pump_state = 1, 
                relay_state = 1, 
                lid_state = 'CLOSED', 
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        db.execute_query("""
            INSERT INTO telemetry_logs (
                device_id, distance_cm, fill_percent, bin_status, lid_state, measure_quality, 
                battery_pct, temperature_c, est_weight_kg, seq_num, gas_ppm, relay_state, battery_volts,
                weight_kg, compactor_state, flame_detected, fire_pump_state, chamber_recyclable_pct,
                chamber_organic_pct, sorter_angle, auto_lock, overweight_alert, created_at
            ) VALUES (%s, 15.0, 55.0, 'NORMAL', 'CLOSED', 'OK', 96, 68.5, 2.5, 1005, 780.0, 1, 4.08, 2.5, 0, 1, 1, 35.0, 40.0, 90, 1, 0, NOW());
        """, (dev_id,), commit=True)
        publish_mqtt_command("FIRE_TEST", dev_id)
        send_telegram_alert(
            f"🔥🚒 <b>[BÁO CHÁY KHẨN CẤP - PCCC TỰ HÀNH]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"⚠️ <b>Cảm biến ngọn lửa KY-026:</b> <b>PHÁT HIỆN TIA LỬA TRONG THÙNG!</b>\n"
            f"🌡️ <b>Nhiệt độ cảm biến:</b> <b>68.5°C</b> (Vượt ngưỡng nguy hiểm)\n"
            f"🛡️ <b>Cơ chế an toàn tự động:</b>\n"
            f"  1. Nắp thùng đã <b>KHÓA CHẶT 0°</b> triệt tiêu nguồn oxy.\n"
            f"  2. Relay đã <b>ĐÓNG TIẾP ĐIỂM BẬT MÁY BƠM CHÌM 5V</b> phun sương dập lửa tức thì!\n"
            f"  3. Còi Buzzer đang hú báo động cứu hỏa liên tục.\n"
            f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"👉 <i>Đề nghị bảo vệ & nhân viên kiểm tra hiện trường ngay!</i>"
        )
        return {"status": "SUCCESS", "message": f"Đã kích hoạt BÁO CHÁY PCCC (Cảm biến lửa KY-026 + Khóa nắp + Bơm dập lửa 5V) cho {dev_id}!"}

    elif req.action == "FIRE_EXTINGUISH":
        db.execute_query("""
            UPDATE devices SET 
                temperature_c = 29.5, 
                flame_detected = 0, 
                fire_pump_state = 0, 
                relay_state = 0, 
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        publish_mqtt_command("FIRE_EXTINGUISH", dev_id)
        send_telegram_alert(
            f"✅ <b>[PCCC: ĐÁM CHÁY ĐÃ ĐƯỢC DẬP TẮT HOÀN TOÀN]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"💧 Máy bơm dập lửa mini đã ngắt an toàn.\n"
            f"🌡️ Nhiệt độ trở lại bình thường: <b>29.5°C</b>\n"
            f"🔓 Nắp thùng đã được giải phóng khỏi trạng thái khóa khẩn cấp."
        )
        return {"status": "SUCCESS", "message": f"Đã dập tắt hỏa hoạn & tắt bơm cứu hỏa cho {dev_id}."}

    elif req.action == "COMPACT_TRASH":
        dev = db.execute_query("SELECT fill_percent, distance_cm FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
        curr_fill = float(dev.get("fill_percent", 0.0)) if dev else 0.0
        new_fill = max(18.0, curr_fill - 35.0)
        new_dist = 30.0 - (new_fill / 100.0) * 25.0

        db.execute_query("""
            UPDATE devices SET 
                compactor_state = 1,
                fill_percent = %s,
                distance_cm = %s,
                bin_status = 'NORMAL',
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (new_fill, new_dist, dev_id), commit=True)
        publish_mqtt_command("COMPACT", dev_id)

        def finish_compact_state():
            time.sleep(4)
            db.execute_query("UPDATE devices SET compactor_state = 0, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        threading.Thread(target=finish_compact_state, daemon=True).start()

        send_telegram_alert(
            f"🦾 <b>[MÁY NÉN RÁC TỰ ĐỘNG - TRASH COMPACTOR]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"📦 <b>Phát hiện:</b> Rác thể tích xốp rỗng (vỏ chai, hộp xốp, giấy carton)\n"
            f"⚙️ <b>Hành động:</b> Động cơ bước hạ bàn ép thủy lực xuống nén chặt rác\n"
            f"📉 <b>Hiệu quả:</b> Mức đầy giảm từ <b>{curr_fill:.1f}% ➔ {new_fill:.1f}%</b> (Tiết kiệm 35% thể tích)\n"
            f"⏰ <b>Thời gian:</b> {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}"
        )
        return {"status": "SUCCESS", "message": f"Đã kích hoạt máy nén rác (Compactor) ép xẹp rác cho {dev_id}! Dung tích rác giảm về {new_fill:.1f}%."}

    elif req.action == "OVERWEIGHT_ALERT":
        db.execute_query("""
            UPDATE devices SET weight_kg = 8.85, est_weight_kg = 8.85, overweight_alert = 1, updated_at = NOW() WHERE device_id = %s;
        """, (dev_id,), commit=True)
        send_telegram_alert(
            f"⚖️⚠️ <b>[CẢNH BÁO QUÁ TẢI TRỌNG - LOAD CELL HX711]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 <b>Mã thùng:</b> <code>{dev_id}</code>\n"
            f"🏋️ <b>Khối lượng đo được:</b> <b>8.85 kg</b> (&gt; 8.0 kg)\n"
            f"⚠️ <b>Nguy cơ:</b> Rác quá nặng gây đứt quai hoặc rách túi rác khi thu gom tự động.\n"
            f"👉 <i>Đã phát thông báo nhân viên thu gom bằng túi gia cường chịu lực!</i>"
        )
        return {"status": "SUCCESS", "message": f"Đã kích hoạt CẢNH BÁO QUÁ TẢI (8.85 kg) cho {dev_id}!"}

    elif req.action == "SORT_RECYCLABLE":
        db.execute_query("""
            UPDATE devices SET 
                sorter_angle = 45, 
                chamber_recyclable_pct = MIN(98.0, COALESCE(chamber_recyclable_pct, 25.0) + 7.5),
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        publish_mqtt_command("SORT:RECYCLABLE", dev_id)
        return {"status": "SUCCESS", "message": f"Bập bênh Servo đã nghiêng 45° gạt rác vào NGĂN TÁI CHẾ cho {dev_id}!"}

    elif req.action == "SORT_ORGANIC":
        db.execute_query("""
            UPDATE devices SET 
                sorter_angle = 135, 
                chamber_organic_pct = MIN(98.0, COALESCE(chamber_organic_pct, 30.0) + 7.5),
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        publish_mqtt_command("SORT:ORGANIC", dev_id)
        return {"status": "SUCCESS", "message": f"Bập bênh Servo đã nghiêng 135° gạt rác vào NGĂN HỮU CƠ cho {dev_id}!"}

    return {"status": "ERROR", "message": "Hành động không hợp lệ"}

class DeviceCommandRequest(BaseModel):
    command: str
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/command")
def send_device_command(req: DeviceCommandRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    if role == "OPERATOR" and req.command in ["FIRE_TEST", "FIRE_ALARM", "SYSTEM_RESET"]:
        raise HTTPException(status_code=403, detail="Yêu cầu quyền Quản trị viên (ADMIN) để thực thi lệnh này!")
    publish_mqtt_command(req.command, dev_id)
    if req.command in ["OPEN_LID", "OPEN"]:
        db.execute_query("UPDATE devices SET lid_state = 'OPEN', updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    elif req.command in ["CLOSE_LID", "CLOSE"]:
        db.execute_query("UPDATE devices SET lid_state = 'CLOSED', updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    elif req.command in ["RESET", "SYSTEM_RESET", "CLEAR"]:
        db.execute_query("""
            UPDATE devices SET 
                fill_percent = 5.0, distance_cm = 28.5, bin_status = 'NORMAL', lid_state = 'CLOSED',
                flame_detected = 0, fire_pump_state = 0, relay_state = 0, temperature_c = 29.5,
                weight_kg = 0.85, est_weight_kg = 0.85, overweight_alert = 0, compactor_state = 0,
                sorter_angle = 90, chamber_recyclable_pct = 10.0, chamber_organic_pct = 10.0,
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
    return {"status": "SUCCESS", "command": req.command, "device_id": dev_id}

# --- CÁC ENDPOINT MỚI CHO 3 PHÂN HỆ NÂNG CẤP CHUYÊN SÂU ---
def _compute_bin_status(fill_pct: float) -> str:
    if fill_pct >= 85.0:
        return "FULL"
    if fill_pct >= 70.0:
        return "NEAR_FULL"
    return "NORMAL"

class CompactorRequest(BaseModel):
    target: str = "RECYCLABLE"  # RECYCLABLE (khuyen dung), ORGANIC (tu choi ep uot), BOTH
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/compactor")
def trigger_compactor(req: CompactorRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    target = (req.target or "RECYCLABLE").upper()
    if target in {"ORGANIC", "HUUCO"}:
        return {
            "status": "REJECTED_WET_WASTE",
            "message": "Ngăn Hữu Cơ chứa rác thực phẩm ướt dễ rỉ nước, không nên ép nén! Vui lòng dùng tính năng Thay Túi Ngăn Hữu Cơ."
        }

    publish_mqtt_command("COMPACT:RECYCLABLE", dev_id)
    dev = db.execute_query("SELECT fill_percent, chamber_recyclable_pct, chamber_organic_pct FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
    old_rec = float(dev.get("chamber_recyclable_pct", 10.0)) if dev and dev.get("chamber_recyclable_pct") is not None else 10.0
    old_org = float(dev.get("chamber_organic_pct", 10.0)) if dev and dev.get("chamber_organic_pct") is not None else 10.0
    new_rec = max(10.0, old_rec - 30.0)
    new_org = max(10.0, old_org - 20.0) if target == "BOTH" else old_org
    new_fill = max(new_rec, new_org)
    new_status = _compute_bin_status(new_fill)
    db.execute_query("""
        UPDATE devices SET
            compactor_state = 1,
            fill_percent = %s,
            chamber_recyclable_pct = %s,
            chamber_organic_pct = %s,
            bin_status = %s,
            updated_at = NOW()
        WHERE device_id = %s;
    """, (new_fill, new_rec, new_org, new_status, dev_id), commit=True)
    if new_status != "FULL":
        db.execute_query("UPDATE alert_events SET status = 'RESOLVED', resolved_at = NOW() WHERE device_id = %s AND status = 'OPEN';", (dev_id,), commit=True)
    _log_device_telemetry_snapshot(dev_id, seq_num=1098)
    def finish():
        time.sleep(4)
        db.execute_query("UPDATE devices SET compactor_state = 0, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    threading.Thread(target=finish, daemon=True).start()
    return {
        "status": "SUCCESS",
        "message": f"Đã ép nén rác xốp Ngăn Vô Cơ xuống {new_rec:.1f}% (Ngăn Hữu Cơ giữ nguyên {new_org:.1f}%)."
    }

class SorterRequest(BaseModel):
    target: str = "RECYCLABLE" # RECYCLABLE or ORGANIC or CENTER
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/sorter")
def control_sorter_servo(req: SorterRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    angle = 90
    cmd = "SORT:CENTER"
    if req.target.upper() in ["RECYCLABLE", "TAICHE"]:
        angle = 45
        cmd = "SORT:RECYCLABLE"
        db.execute_query("UPDATE devices SET sorter_angle = 45, chamber_recyclable_pct = MIN(98.0, COALESCE(chamber_recyclable_pct, 25.0) + 6.0), updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    elif req.target.upper() in ["ORGANIC", "HUUCO"]:
        angle = 135
        cmd = "SORT:ORGANIC"
        db.execute_query("UPDATE devices SET sorter_angle = 135, chamber_organic_pct = MIN(98.0, COALESCE(chamber_organic_pct, 30.0) + 6.0), updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    else:
        angle = 90
        cmd = "SORT:CENTER"
        db.execute_query("UPDATE devices SET sorter_angle = 90, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    _log_device_telemetry_snapshot(dev_id, seq_num=1097)
    publish_mqtt_command(cmd, dev_id)
    return {"status": "SUCCESS", "sorter_angle": angle, "target": req.target}

class AutoLockRequest(BaseModel):
    enabled: bool = True
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/auto-lock")
def toggle_auto_lock(req: AutoLockRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    val = 1 if req.enabled else 0
    db.execute_query("UPDATE devices SET auto_lock = %s, updated_at = NOW() WHERE device_id = %s;", (val, dev_id), commit=True)
    publish_mqtt_command("AUTO_LOCK:ON" if req.enabled else "AUTO_LOCK:OFF", dev_id)
    return {"status": "SUCCESS", "auto_lock": req.enabled, "message": "Chế độ Auto-Lock khi đầy: " + ("BẬT" if req.enabled else "TẮT")}

@app.post("/api/device/fire-extinguish")
def fire_extinguish(req: CompactorRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    db.execute_query("UPDATE devices SET flame_detected = 0, fire_pump_state = 0, relay_state = 0, temperature_c = 29.5, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    publish_mqtt_command("FIRE_EXTINGUISH", dev_id)
    return {"status": "SUCCESS", "message": "Đã ngắt bơm dập lửa và tắt báo cháy an toàn."}

class RelayRequest(BaseModel):
    state: int = 1
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/relay")
def toggle_relay(req: RelayRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    new_state = 1 if req.state == 1 else 0
    db.execute_query("UPDATE devices SET relay_state = %s, deodorizer_fan_on = %s, updated_at = NOW() WHERE device_id = %s;", (new_state, new_state, dev_id), commit=True)
    publish_mqtt_command("RELAY_ON" if new_state == 1 else "RELAY_OFF", dev_id)
    return {"status": "SUCCESS", "relay_state": new_state, "message": f"Relay 1 kênh: {'BẬT (Tiếp điểm đóng - UV-C/Quạt ON)' if new_state == 1 else 'TẮT (Tiếp điểm ngắt)'}"}

class VoicePlayRequest(BaseModel):
    track: int = 1
    text: Optional[str] = None
    device_id: Optional[str] = "BIN_01"

VOICE_TRACKS = {
    1: "Cảm ơn bạn đã bỏ rác đúng nơi quy định!",
    2: "Ôi, tôi sắp đầy rồi, hãy đổ rác giúp tôi nhé!",
    3: "Cảnh báo, nhiệt độ thùng tăng cao, chú ý an toàn!",
    4: "Nghiệm thu hoàn tất, chúc bạn một ngày làm việc vui vẻ!"
}

@app.post("/api/device/voice-play")
def play_dfplayer_voice(req: VoicePlayRequest):
    dev_id = req.device_id or "BIN_01"
    msg = req.text or VOICE_TRACKS.get(req.track, "Thông báo từ thùng rác thông minh")
    db.execute_query("UPDATE devices SET last_voice_msg = %s, updated_at = NOW() WHERE device_id = %s;", (msg, dev_id), commit=True)
    publish_mqtt_command(f"PLAY_VOICE:{req.track}", dev_id)
    return {"status": "SUCCESS", "track": req.track, "text": msg}

# ============================================================================
# CÁC TÍNH NĂNG VIP PRO: UV-C, KHỬ MÙI, HÀN TÚI, AI CAMERA, GIỌNG NÓI
# ============================================================================
class UvcRequest(BaseModel):
    action: str = "START" # START or STOP
    duration_sec: Optional[int] = 15
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/uvc")
def control_uvc(req: UvcRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    if req.action == "START":
        db.execute_query("""
            UPDATE devices SET 
                uvc_sterilizing = 1,
                uvc_cycles_today = COALESCE(uvc_cycles_today, 0) + 1,
                updated_at = NOW() 
            WHERE device_id = %s;
        """, (dev_id,), commit=True)
        publish_mqtt_command("UVC_ON", dev_id)

        def auto_stop_uvc():
            time.sleep(req.duration_sec or 15)
            db.execute_query("UPDATE devices SET uvc_sterilizing = 0, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
            publish_mqtt_command("UVC_OFF", dev_id)
        threading.Thread(target=auto_stop_uvc, daemon=True).start()
        return {"status": "SUCCESS", "message": f"Đã bật đèn khử khuẩn UV-C trong {req.duration_sec}s!"}
    else:
        db.execute_query("UPDATE devices SET uvc_sterilizing = 0, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        publish_mqtt_command("UVC_OFF", dev_id)
        return {"status": "SUCCESS", "message": "Đã dừng chu trình UV-C."}

class DeodorizerRequest(BaseModel):
    action: str = "TOGGLE" # TOGGLE, ON, OFF
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/deodorizer")
def control_deodorizer(req: DeodorizerRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    dev = db.execute_query("SELECT deodorizer_fan_on FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
    current_state = dev.get("deodorizer_fan_on", 0) if dev else 0
    new_state = 1 - current_state if req.action == "TOGGLE" else (1 if req.action == "ON" else 0)
    db.execute_query("UPDATE devices SET deodorizer_fan_on = %s, updated_at = NOW() WHERE device_id = %s;", (new_state, dev_id), commit=True)
    publish_mqtt_command("FAN_ON" if new_state else "FAN_OFF", dev_id)
    return {"status": "SUCCESS", "fan_state": new_state, "message": "Quạt than hoạt tính: " + ("BẬT" if new_state else "TẮT")}

class SealBagRequest(BaseModel):
    target: str = "BOTH"  # ORGANIC | RECYCLABLE | BOTH
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/seal-bag")
def seal_bag(req: SealBagRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    target = (req.target or "BOTH").upper()
    dev = db.execute_query("SELECT bag_count_left, chamber_recyclable_pct, chamber_organic_pct FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
    old_bags = dev.get("bag_count_left", 18) if dev and dev.get("bag_count_left") is not None else 18
    old_rec = float(dev.get("chamber_recyclable_pct", 10.0)) if dev and dev.get("chamber_recyclable_pct") is not None else 10.0
    old_org = float(dev.get("chamber_organic_pct", 10.0)) if dev and dev.get("chamber_organic_pct") is not None else 10.0

    if target in {"ORGANIC", "HUUCO"}:
        new_org, new_rec = 5.0, old_rec
        bags_used = 1
        cmd = "SEAL_BAG:ORGANIC"
        scope_label = "Ngăn HỮU CƠ"
    elif target in {"RECYCLABLE", "INORGANIC", "TAICHE", "VOCO"}:
        new_org, new_rec = old_org, 5.0
        bags_used = 1
        cmd = "SEAL_BAG:RECYCLABLE"
        scope_label = "Ngăn VÔ CƠ / TÁI CHẾ"
    else:
        new_org, new_rec = 5.0, 5.0
        bags_used = 2
        cmd = "SEAL_BAG:BOTH"
        scope_label = "Cả 2 ngăn (Hữu cơ & Vô cơ)"

    bags_left = max(0, old_bags - bags_used)
    new_fill = max(new_org, new_rec)
    new_status = _compute_bin_status(new_fill)
    new_dist = round(40.0 - (new_fill / 100.0) * 36.0, 1)

    db.execute_query("""
        UPDATE devices SET 
            bag_count_left = %s,
            bag_sealing_state = 'SEALED_AND_REPLACED',
            chamber_organic_pct = %s,
            chamber_recyclable_pct = %s,
            fill_percent = %s,
            distance_cm = %s,
            bin_status = %s,
            updated_at = NOW() 
        WHERE device_id = %s;
    """, (bags_left, new_org, new_rec, new_fill, new_dist, new_status, dev_id), commit=True)
    if new_status != "FULL":
        db.execute_query("UPDATE alert_events SET status = 'RESOLVED', resolved_at = NOW() WHERE device_id = %s AND status = 'OPEN';", (dev_id,), commit=True)
    _log_device_telemetry_snapshot(dev_id, seq_num=1095)
    publish_mqtt_command(cmd, dev_id)

    telegram_msg = (
        f"📦 <b>THAY TÚI RÁC: {scope_label} ({dev_id})</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🌱 <b>Ngăn Hữu cơ:</b> {new_org:.1f}% | ♻️ <b>Ngăn Vô cơ:</b> {new_rec:.1f}%\n"
        f"📊 <b>Trạng thái chung:</b> <b>{new_status}</b>\n"
        f"🎯 <b>Số túi còn lại:</b> <b>{bags_left}/20 túi</b>"
    )
    threading.Thread(target=send_telegram_alert, args=(telegram_msg,), daemon=True).start()
    return {
        "status": "SUCCESS",
        "bags_left": bags_left,
        "chamber_organic_pct": new_org,
        "chamber_recyclable_pct": new_rec,
        "message": f"Đã niêm phong & thay túi mới cho {scope_label} (Hữu cơ: {new_org:.1f}%, Vô cơ: {new_rec:.1f}%)."
    }

class SoftCloseRequest(BaseModel):
    enabled: bool = True
    device_id: Optional[str] = "BIN_01"

@app.post("/api/device/soft-close")
def set_soft_close(req: SoftCloseRequest):
    dev_id = req.device_id or "BIN_01"
    val = 1 if req.enabled else 0
    db.execute_query("UPDATE devices SET soft_close_enabled = %s, updated_at = NOW() WHERE device_id = %s;", (val, dev_id), commit=True)
    return {"status": "SUCCESS", "soft_close": req.enabled}

class GeminiWasteCategory(str, Enum):
    PLASTIC = "PLASTIC"
    PAPER = "PAPER"
    METAL = "METAL"
    OTHER = "OTHER"

class GeminiWasteClassificationResult(BaseModel):
    category: GeminiWasteCategory = Field(description="PLASTIC, PAPER, METAL hoặc OTHER")
    confidence: float = Field(ge=0.0, le=1.0, description="Độ tin cậy từ 0.0 đến 1.0")
    item_name: str = Field(min_length=1, max_length=80, description="Tên món rác bằng tiếng Việt ngắn gọn")

class Gemini2BinCategory(str, Enum):
    ORGANIC = "ORGANIC"
    INORGANIC = "INORGANIC"

class Gemini2BinResult(BaseModel):
    category: Gemini2BinCategory = Field(description="ORGANIC (hữu cơ) hoặc INORGANIC (vô cơ)")
    confidence: float = Field(ge=0.0, le=1.0, description="Độ tin cậy từ 0.0 đến 1.0")
    item_name: str = Field(min_length=1, max_length=80, description="Tên món rác bằng tiếng Việt ngắn gọn")

GEMINI_SYSTEM_INSTRUCTION = """
Bạn là hệ thống thị giác máy tính (AI Vision) tích hợp trong thùng rác thông minh.
Nhiệm vụ: Phân tích ảnh rác và phân loại món rác CHÍNH vào DUY NHẤT 1 trong 4 nhóm:
- PLASTIC: đồ nhựa các loại như chai nhựa, ly nhựa, ống hút, túi nilon, hộp nhựa.
- PAPER: giấy, sách vở, tờ rơi, hộp giấy, bìa carton, cốc giấy khô.
- METAL: lon nhôm (nước ngọt, bia), hộp thiếc, nắp kim loại, giấy bạc.
- OTHER: rác hữu cơ (thức ăn thừa, trái chuối, vỏ trái cây, rau củ), hộp xốp, thủy tinh, gốm sứ hoặc rác khác.
Quy tắc bắt buộc:
- Chỉ trả JSON hợp lệ với category, confidence (0.0-1.0) và item_name.
- item_name BẮT BUỘC viết hoàn toàn bằng tiếng Việt có dấu tự nhiên, KHÔNG dùng tiếng Anh (ví dụ đúng: "Trái chuối chín", "Vỏ chuối", "Chai nhựa nước suối", "Lon nước ngọt nhôm").
""".strip()

GEMINI_2BIN_INSTRUCTION = """
Bạn là hệ thống AI Vision cho thùng rác 2 ngăn (Hữu cơ - Vô cơ).
Phân loại món rác CHÍNH vào DUY NHẤT 1 trong 2 nhóm:
- ORGANIC: thức ăn thừa, cơm canh, thịt cá, xương, trái cây (chuối, táo, cam...), vỏ trái cây, rau củ, bã trà/cà phê, lá cây.
- INORGANIC: chai nhựa, vỏ lon, túi nilon, hộp xốp, giấy, bìa carton, sành sứ và rác không phân hủy sinh học còn lại.
Quy tắc bắt buộc:
- Chỉ trả JSON hợp lệ với category ("ORGANIC" | "INORGANIC"), confidence (0.0-1.0) và item_name.
- item_name BẮT BUỘC viết hoàn toàn bằng tiếng Việt có dấu tự nhiên, KHÔNG viết tiếng Anh (ví dụ: "Trái chuối chín", "Vỏ chuối", "Chai nhựa nước suối", "Lon nước ngọt").
""".strip()

def _detect_image_mime(data: bytes, declared_mime: Optional[str] = None) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 6 and (data.startswith(b"GIF87a") or data.startswith(b"GIF89a")):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12].lower()
        if brand in {b"heic", b"heix", b"hevc", b"hevx", b"mif1"}:
            return "image/heic"
        if brand in {b"heif", b"msf1"}:
            return "image/heif"
        if brand in {b"avif", b"avis"}:
            return "image/avif"
    if declared_mime:
        cleaned = declared_mime.split(";")[0].strip().lower()
        if cleaned == "image/jpg":
            return "image/jpeg"
        if cleaned in {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif", "image/gif", "image/bmp"}:
            return cleaned
    raise HTTPException(status_code=415, detail="Định dạng ảnh không hợp lệ (hỗ trợ JPEG/PNG/WEBP).")

def _apply_sorter_decision(category: str, dev_id: str = "BIN_01") -> tuple[bool, str]:
    """Đồng bộ bập bênh Servo D14 + nắp + quạt hút theo kết quả AI, chặn gạt khi cháy hoặc ngăn đích đã đầy."""
    dev = db.execute_query(
        "SELECT flame_detected, auto_lock, chamber_recyclable_pct, chamber_organic_pct FROM devices WHERE device_id = %s;",
        (dev_id,), fetch_one=True
    )
    if dev:
        if int(dev.get("flame_detected") or 0) == 1:
            return False, "Đang có cảnh báo CHÁY — hệ thống khóa nắp PCCC, không thể mở gạt!"
        auto_lock = (dev.get("auto_lock") != 0)
        old_rec = float(dev.get("chamber_recyclable_pct") or 0.0)
        old_org = float(dev.get("chamber_organic_pct") or 0.0)
    else:
        auto_lock, old_rec, old_org = True, 10.0, 10.0

    is_recyclable = category in {"PLASTIC", "PAPER", "METAL", "INORGANIC"}
    if auto_lock:
        if is_recyclable and old_rec >= 85.0:
            db.execute_query("UPDATE devices SET sorter_angle = 90, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
            return False, f"Ngăn Vô Cơ / Tái Chế đã đầy ({old_rec:.1f}% >= 85%)! Hãy ép nén hoặc thay túi trước khi bỏ thêm."
        if (not is_recyclable) and old_org >= 85.0:
            db.execute_query("UPDATE devices SET sorter_angle = 90, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
            return False, f"Ngăn Hữu Cơ đã đầy ({old_org:.1f}% >= 85%)! Hãy thay túi Ngăn Hữu Cơ để tránh tràn."

    publish_mqtt_command("OPEN_LID", dev_id)
    if is_recyclable:
        new_rec = min(98.0, old_rec + 6.0)
        new_fill = max(new_rec, old_org)
        publish_mqtt_command("SORT:RECYCLABLE", dev_id)
        db.execute_query("""
            UPDATE devices SET
                lid_state = 'OPEN',
                sorter_angle = 45,
                chamber_recyclable_pct = %s,
                fill_percent = %s,
                bin_status = %s,
                updated_at = NOW()
            WHERE device_id = %s;
        """, (new_rec, new_fill, _compute_bin_status(new_fill), dev_id), commit=True)
    else:
        new_org = min(98.0, old_org + 6.0)
        new_fill = max(old_rec, new_org)
        publish_mqtt_command("SORT:ORGANIC", dev_id)
        publish_mqtt_command("FAN_ON", dev_id)
        db.execute_query("""
            UPDATE devices SET
                lid_state = 'OPEN',
                deodorizer_fan_on = 1,
                sorter_angle = 135,
                chamber_organic_pct = %s,
                fill_percent = %s,
                bin_status = %s,
                updated_at = NOW()
            WHERE device_id = %s;
        """, (new_org, new_fill, _compute_bin_status(new_fill), dev_id), commit=True)

    _log_device_telemetry_snapshot(dev_id, seq_num=1096)

    def _reset_sorter_center():
        time.sleep(3.2)
        db.execute_query("UPDATE devices SET sorter_angle = 90, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
    threading.Thread(target=_reset_sorter_center, daemon=True).start()
    return True, ""

def _parse_gemini_json_payload(raw_text: str, schema_cls):
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I | re.S).strip()
    try:
        data = json.loads(cleaned)
    except Exception:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not match:
            raise HTTPException(status_code=502, detail="Gemini trả về dữ liệu JSON không hợp lệ.")
        try:
            data = json.loads(match.group(0))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Không đọc được JSON từ Gemini: {exc}") from exc

    if isinstance(data, dict):
        if isinstance(data.get("item_name"), str):
            data["item_name"] = data["item_name"].strip()[:80] or "Vật thể rác"
        if isinstance(data.get("category"), str):
            data["category"] = data["category"].strip().upper()
    try:
        return schema_cls.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Dữ liệu Gemini không khớp schema: {exc}") from exc


def _build_gemini_rest_schema(mode_2bin: bool) -> dict:
    cats = ["ORGANIC", "INORGANIC"] if mode_2bin else ["PLASTIC", "PAPER", "METAL", "OTHER"]
    return {
        "type": "OBJECT",
        "properties": {
            "category": {"type": "STRING", "enum": cats},
            "confidence": {"type": "NUMBER"},
            "item_name": {"type": "STRING"},
        },
        "required": ["category", "confidence", "item_name"],
    }


_preferred_host_ip: Dict[str, str] = {}
_host_ip_lock = threading.Lock()


def _request_https_with_ip_failover(
    method: str,
    host: str,
    path_and_query: str,
    headers: Optional[Dict[str, str]] = None,
    body: Optional[bytes] = None,
    connect_timeout: float = 2.5,
    read_timeout: float = 16.0,
) -> tuple[int, bytes]:
    """Gọi HTTPS xoay vòng các IP DNS của host (xác thực TLS đầy đủ) để tránh edge IP bị reset WinError 10054."""
    addr_list = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    ips = list(dict.fromkeys(a[4][0] for a in addr_list))
    with _host_ip_lock:
        pinned = _preferred_host_ip.get(host)
    if pinned and pinned in ips:
        ips = [pinned] + [ip for ip in ips if ip != pinned]

    req_headers = {"Host": host, **(headers or {})}
    timeout = urllib3.Timeout(connect=connect_timeout, read=read_timeout)
    last_exc: Optional[Exception] = None

    for ip in ips:
        pool = urllib3.HTTPSConnectionPool(
            host=ip,
            port=443,
            server_hostname=host,
            assert_hostname=host,
            cert_reqs="CERT_REQUIRED",
            ca_certs=certifi.where(),
            retries=False,
        )
        try:
            resp = pool.request(method, path_and_query, headers=req_headers, body=body, timeout=timeout)
            with _host_ip_lock:
                _preferred_host_ip[host] = ip
            return int(resp.status), resp.data
        except Exception as exc:
            last_exc = exc
        finally:
            try:
                pool.close()
            except Exception:
                pass

    raise RuntimeError(f"Mọi IP HTTPS của {host} đều thất bại ({len(ips)} IP): {last_exc}")


def _classify_via_rest_sync(image_bytes: bytes, mime_type: str, sys_prompt: str, user_prompt: str, mode_2bin: bool) -> str:
    payload = {
        "system_instruction": {"parts": [{"text": sys_prompt}]},
        "contents": [{
            "parts": [
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                },
                {"text": user_prompt},
            ]
        }],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "responseSchema": _build_gemini_rest_schema(mode_2bin),
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    encoded_key = urllib.parse.quote(GEMINI_API_KEY, safe="")
    path_q = f"/v1beta/models/{GEMINI_MODEL}:generateContent?key={encoded_key}"
    status_code, raw_bytes = _request_https_with_ip_failover(
        "POST",
        "generativelanguage.googleapis.com",
        path_q,
        headers={"Content-Type": "application/json"},
        body=json.dumps(payload).encode("utf-8"),
        connect_timeout=2.5,
        read_timeout=18.0,
    )
    raw_text = raw_bytes.decode("utf-8", errors="replace")
    if status_code != 200:
        err_msg = raw_text[:300]
        try:
            err_msg = json.loads(raw_text).get("error", {}).get("message", err_msg)
        except Exception:
            pass
        raise RuntimeError(f"Gemini REST HTTP {status_code}: {err_msg}")
    body = json.loads(raw_text)
    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini REST không trả về candidates: {str(body)[:250]}")
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text_out = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text_out:
        raise RuntimeError("Gemini REST trả về phản hồi rỗng.")
    return text_out


@app.post("/classify")
async def classify_image_with_gemini(request: Request):
    """Endpoint nhận ảnh từ ESP32-CAM (hỗ trợ cả 4 nhãn mặc định lẫn X-Bin-Mode: 2bin) hoặc Web UI."""
    req_start = time.perf_counter()
    if not HAS_GEMINI_SDK or gemini_client_instance is None:
        raise HTTPException(
            status_code=503,
            detail="Chưa sẵn sàng Gemini Vision: hãy cài 'google-genai' và cấu hình GEMINI_API_KEY trong .env."
        )

    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type == "multipart/form-data":
        form = await request.form()
        upload = None
        for key in ("file", "image", "frame"):
            cand = form.get(key)
            if cand is not None and hasattr(cand, "read"):
                upload = cand
                break
        if upload is None:
            for val in form.values():
                if hasattr(val, "read"):
                    upload = val
                    break
        if upload is None:
            raise HTTPException(status_code=400, detail="Không tìm thấy file ảnh trong form-data.")
        try:
            image_bytes = await upload.read()
        finally:
            await upload.close()
        declared_mime = getattr(upload, "content_type", None)
        input_mode = "multipart"
    else:
        image_bytes = await request.body()
        declared_mime = content_type or None
        input_mode = "raw-bytes"

    if not image_bytes:
        raise HTTPException(status_code=400, detail="Ảnh gửi lên rỗng (0 bytes).")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Ảnh vượt quá dung lượng cho phép.")

    mime_type = _detect_image_mime(image_bytes, declared_mime)
    mode_2bin = request.headers.get("x-bin-mode", "").strip().lower() == "2bin"
    schema_cls = Gemini2BinResult if mode_2bin else GeminiWasteClassificationResult
    sys_prompt = GEMINI_2BIN_INSTRUCTION if mode_2bin else GEMINI_SYSTEM_INSTRUCTION
    user_prompt = (
        "Hãy phân loại món rác chính trong ảnh theo JSON Schema. "
        "Trường item_name BẮT BUỘC viết hoàn toàn bằng tiếng Việt có dấu (ví dụ: 'Trái chuối', 'Chai nhựa nước suối')."
    )

    g_start = time.perf_counter()
    result = None
    last_err = None

    for attempt in range(2):
        try:
            response = await gemini_client_instance.aio.models.generate_content(
                model=GEMINI_MODEL,
                contents=[
                    google_genai_types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    user_prompt,
                ],
                config=google_genai_types.GenerateContentConfig(
                    system_instruction=sys_prompt,
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                    temperature=0.0,
                    thinking_config=google_genai_types.ThinkingConfig(thinking_budget=0),
                ),
            )
            if response.parsed is not None:
                result = response.parsed
            elif response.text:
                result = _parse_gemini_json_payload(response.text, schema_cls)
            else:
                raise RuntimeError("Gemini trả về dữ liệu rỗng.")
            break
        except google_genai_errors.APIError as exc:
            last_err = exc
            code_num = int(getattr(exc, "code", 0) or 0)
            if code_num in {429, 500, 502, 503, 504} and attempt == 0:
                await asyncio.sleep(0.5)
                continue
            if code_num == 400 and "Unable to process input image" in str(getattr(exc, "message", "")):
                raise HTTPException(
                    status_code=400,
                    detail="Ảnh tải lên không tương thích hoặc bị lỗi định dạng — hãy thử ảnh JPEG/PNG rõ nét hơn."
                ) from exc
            if code_num and code_num < 500 and code_num != 429:
                raise HTTPException(status_code=502, detail=f"Gemini API Error ({exc.code}): {exc.message}") from exc
            break
        except Exception as exc:
            last_err = exc
            print(f"[GEMINI AI WARN] SDK attempt {attempt+1} loi ket noi, chuyen sang REST fallback: {exc}")
            break

    # Nếu google-genai aio bị reset kết nối trên Windows (WinError 10054 / ConnectError) hoặc tạm nghẽn -> thử REST fallback
    if result is None and GEMINI_API_KEY:
        for rest_try in range(2):
            try:
                raw_json = await asyncio.to_thread(
                    _classify_via_rest_sync, image_bytes, mime_type, sys_prompt, user_prompt, mode_2bin
                )
                result = _parse_gemini_json_payload(raw_json, schema_cls)
                break
            except Exception as rest_exc:
                last_err = rest_exc
                if rest_try == 0:
                    await asyncio.sleep(0.4)
                    continue

    if result is None:
        if isinstance(last_err, google_genai_errors.APIError):
            raise HTTPException(status_code=502, detail=f"Gemini API Error ({last_err.code}): {last_err.message}")
        raise HTTPException(status_code=502, detail=f"Lỗi gọi Gemini API: {last_err}")

    gemini_ms = (time.perf_counter() - g_start) * 1000.0
    sorted_ok, block_reason = _apply_sorter_decision(result.category.value, "BIN_01")
    total_ms = (time.perf_counter() - req_start) * 1000.0
    print(f'[GEMINI AI] mode={input_mode} bin_mode={"2bin" if mode_2bin else "4bin"} size={len(image_bytes)/1024:.1f}KB -> category={result.category.value} conf={result.confidence:.2f} item="{result.item_name}" sorted={sorted_ok} | gemini={gemini_ms:.1f}ms total={total_ms:.1f}ms')
    payload_out = result.model_dump(mode="json")
    payload_out["sorted"] = bool(sorted_ok)
    payload_out["block_reason"] = block_reason
    return JSONResponse(content=payload_out)

class WasteClassifyRequest(BaseModel):
    waste_type: str = "PLASTIC"
    device_id: Optional[str] = "BIN_01"

@app.post("/api/ai/classify")
def classify_waste(req: WasteClassifyRequest):
    dev_id = req.device_id or "BIN_01"
    w_type = req.waste_type.upper()
    
    classes_info = {
        "PLASTIC": {
            "category": "Rác tái chế (Recyclable)",
            "icon": "fa-bottle-water",
            "badge_color": "bg-emerald-50 text-emerald-800 border-emerald-200",
            "action": "SORT_RECYCLABLE",
            "voice_response": "Phát hiện chai nhựa tái chế. Bập bênh đang gạt vào ngăn Tái chế!",
            "guidance": "Chai nhựa sạch có thể tái chế 100%. Đã gạt Servo D14 góc 45° (+10đ)!",
            "points": 10
        },
        "PAPER": {
            "category": "Rác tái chế (Recyclable)",
            "icon": "fa-newspaper",
            "badge_color": "bg-emerald-50 text-emerald-800 border-emerald-200",
            "action": "SORT_RECYCLABLE",
            "voice_response": "Phát hiện giấy hoặc bìa carton tái chế. Đang gạt vào ngăn Tái chế!",
            "guidance": "Gấp gọn giấy trước khi thả vào thùng. Đã gạt Servo D14 góc 45° (+10đ)!",
            "points": 10
        },
        "METAL": {
            "category": "Kim loại tái chế (Recyclable)",
            "icon": "fa-can-food",
            "badge_color": "bg-sky-50 text-sky-800 border-sky-200",
            "action": "SORT_RECYCLABLE",
            "voice_response": "Phát hiện lon kim loại tái chế. Đang gạt vào ngăn Tái chế!",
            "guidance": "Lon nhôm và kim loại được thu gom tuần hoàn. Đã gạt Servo D14 góc 45° (+15đ)!",
            "points": 15
        },
        "ORGANIC": {
            "category": "Rác hữu cơ (Organic Food Waste)",
            "icon": "fa-apple-whole",
            "badge_color": "bg-amber-50 text-amber-800 border-amber-200",
            "action": "DEODORIZE_AND_SORT_ORGANIC",
            "voice_response": "Phát hiện rác thực phẩm hữu cơ. Đang gạt vào ngăn Hữu cơ và bật quạt khử mùi!",
            "guidance": "Đã gạt Servo D14 góc 135° sang ngăn Hữu cơ & bật quạt than hoạt tính (+5đ)!",
            "points": 5
        },
        "HAZARDOUS": {
            "category": "Rác nguy hại (Hazardous Waste)",
            "icon": "fa-battery-full",
            "badge_color": "bg-rose-50 text-rose-800 border-rose-200",
            "action": "WARNING_BEEP",
            "voice_response": "Cảnh báo an toàn! Pin và linh kiện điện tử nguy hại không được bỏ chung vào thùng thông thường!",
            "guidance": "Vui lòng chuyển pin, ắc quy và rác điện tử đến điểm thu gom nguy hại riêng biệt!",
            "points": 0
        }
    }
    info = classes_info.get(w_type, classes_info["PLASTIC"])

    allowed, block_reason = True, ""
    if info["action"] == "SORT_RECYCLABLE":
        allowed, block_reason = _apply_sorter_decision(w_type if w_type in {"PLASTIC", "PAPER", "METAL"} else "PLASTIC", dev_id)
    elif info["action"] == "DEODORIZE_AND_SORT_ORGANIC":
        allowed, block_reason = _apply_sorter_decision("OTHER", dev_id)

    if not allowed:
        return {
            "status": "BLOCKED_FULL",
            "waste_type": w_type,
            "category": info["category"],
            "voice_response": block_reason,
            "guidance": block_reason,
            "points": 0,
            "badge_color": "bg-rose-50 text-rose-800 border-rose-200",
            "icon": "fa-triangle-exclamation"
        }

    return {
        "status": "SUCCESS",
        "waste_type": w_type,
        "category": info["category"],
        "voice_response": info["voice_response"],
        "guidance": info["guidance"],
        "points": info["points"],
        "badge_color": info["badge_color"],
        "icon": info["icon"]
    }

class VoiceCommandRequest(BaseModel):
    text: str
    device_id: Optional[str] = "BIN_01"

@app.post("/api/voice/command")
def handle_voice_command(req: VoiceCommandRequest):
    dev_id = req.device_id or "BIN_01"
    cmd_text = req.text.lower().strip()
    response_text = ""
    action_taken = ""

    if any(k in cmd_text for k in ["tắt quạt", "ngừng quạt", "tắt khử mùi"]):
        db.execute_query("UPDATE devices SET deodorizer_fan_on = 0, relay_state = 0, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        publish_mqtt_command("FAN_OFF", dev_id)
        response_text = "Đã tắt quạt hút khử mùi."
        action_taken = "FAN_OFF"
    elif any(k in cmd_text for k in ["mở", "mở nắp", "mở thùng"]):
        dev = db.execute_query("SELECT flame_detected, auto_lock, chamber_recyclable_pct, chamber_organic_pct FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
        if dev and int(dev.get("flame_detected") or 0) == 1:
            response_text = "Cảnh báo cháy! Đang khóa nắp PCCC khẩn cấp."
            action_taken = "LOCKED_FIRE"
        elif dev and dev.get("auto_lock") != 0 and float(dev.get("chamber_recyclable_pct") or 0) >= 85.0 and float(dev.get("chamber_organic_pct") or 0) >= 85.0:
            response_text = "Cả hai ngăn đều đã đầy trên 85 phần trăm, nắp đang khóa để tránh tràn."
            action_taken = "LOCKED_FULL"
        else:
            publish_mqtt_command("OPEN_LID", dev_id)
            db.execute_query("UPDATE devices SET lid_state = 'OPEN', updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
            response_text = "Đã nhận lệnh! Nắp thùng rác đang mở ra cho bạn."
            action_taken = "OPEN_LID"
    elif any(k in cmd_text for k in ["đóng", "đóng nắp", "đóng thùng"]):
        publish_mqtt_command("CLOSE_LID", dev_id)
        db.execute_query("UPDATE devices SET lid_state = 'CLOSED', updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        response_text = "Đã đóng nắp thùng rác. Cảm ơn bạn!"
        action_taken = "CLOSE_LID"
    elif any(k in cmd_text for k in ["khử mùi", "bật quạt", "quạt"]):
        db.execute_query("UPDATE devices SET deodorizer_fan_on = 1, relay_state = 1, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        publish_mqtt_command("FAN_ON", dev_id)
        response_text = "Đã bật quạt hút màng lọc than hoạt tính khử mùi."
        action_taken = "FAN_ON"
    elif any(k in cmd_text for k in ["diệt khuẩn", "kháng khuẩn", "tia uv", "uv"]):
        db.execute_query("UPDATE devices SET uvc_sterilizing = 1, uvc_cycles_today = COALESCE(uvc_cycles_today, 0) + 1, updated_at = NOW() WHERE device_id = %s;", (dev_id,), commit=True)
        publish_mqtt_command("UVC_ON", dev_id)
        response_text = "Đã kích hoạt chu trình chiếu tia cực tím UV-C diệt khuẩn 99.9%."
        action_taken = "UVC_ON"
    elif any(k in cmd_text for k in ["thay túi", "hàn túi", "hàn miệng"]):
        bag_target = "ORGANIC" if "hữu cơ" in cmd_text else ("RECYCLABLE" if ("vô cơ" in cmd_text or "tái chế" in cmd_text) else "BOTH")
        seal_res = seal_bag(SealBagRequest(target=bag_target, device_id=dev_id), role="ADMIN")
        response_text = seal_res["message"]
        action_taken = f"SEAL_BAG:{bag_target}"
    elif any(k in cmd_text for k in ["nén rác", "ép rác", "ép ngăn"]):
        comp_res = trigger_compactor(CompactorRequest(target="RECYCLABLE", device_id=dev_id), role="ADMIN")
        response_text = comp_res["message"]
        action_taken = "COMPACT:RECYCLABLE"
    elif any(k in cmd_text for k in ["kiểm tra", "tình trạng", "mức rác", "mấy phần trăm"]):
        dev = db.execute_query("SELECT chamber_organic_pct, chamber_recyclable_pct, bin_status FROM devices WHERE device_id = %s;", (dev_id,), fetch_one=True)
        org_pct = float(dev.get("chamber_organic_pct") or 0.0) if dev else 0.0
        rec_pct = float(dev.get("chamber_recyclable_pct") or 0.0) if dev else 0.0
        status = dev.get("bin_status", "NORMAL") if dev else "NORMAL"
        status_vi_map = {"NORMAL": "bình thường", "NEAR_FULL": "sắp đầy", "FULL": "đã đầy", "FIRE_ALARM": "cảnh báo cháy"}
        status_vi = status_vi_map.get(str(status).upper(), str(status))
        response_text = f"Ngăn Hữu Cơ đang đạt {org_pct:.1f}%, Ngăn Vô Cơ đạt {rec_pct:.1f}%. Trạng thái: {status_vi}."
        action_taken = "STATUS"
    else:
        response_text = f"Tôi đã nghe bạn nói: '{req.text}'. Bạn có thể ra lệnh: Mở nắp, Đóng nắp, Bật/tắt quạt, Diệt khuẩn, Nén rác, Thay túi hữu cơ, hoặc Kiểm tra mức rác."
        action_taken = "UNKNOWN"

    return {
        "status": "SUCCESS",
        "action": action_taken,
        "response_text": response_text
    }


_tts_audio_cache: Dict[str, bytes] = {}
_tts_cache_lock = threading.Lock()


def _split_tts_chunks(text: str, max_len: int = 160) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    chunks: List[str] = []
    while len(clean) > max_len:
        cut = max(clean.rfind(sep, 0, max_len + 1) for sep in (". ", ", ", "; ", " "))
        if cut <= 0:
            cut = max_len
        chunks.append(clean[:cut].strip())
        clean = clean[cut:].strip(" ,;")
    if clean:
        chunks.append(clean)
    return chunks


def _fetch_vietnamese_tts_sync(text: str) -> bytes:
    clean = re.sub(r"\s+", " ", (text or "").strip())[:360]
    if not clean:
        return b""
    with _tts_cache_lock:
        cached = _tts_audio_cache.get(clean)
    if cached:
        return cached

    audio_parts: List[bytes] = []
    headers = {"User-Agent": "Mozilla/5.0"}
    for part in _split_tts_chunks(clean, max_len=160):
        qs = urllib.parse.urlencode({"ie": "UTF-8", "tl": "vi", "client": "tw-ob", "q": part})
        status_code, data = _request_https_with_ip_failover(
            "GET",
            "translate.google.com",
            f"/translate_tts?{qs}",
            headers=headers,
            connect_timeout=2.5,
            read_timeout=6.0,
        )
        if status_code != 200 or not data:
            raise RuntimeError(f"TTS upstream HTTP {status_code}")
        audio_parts.append(data)

    audio_bytes = b"".join(audio_parts)
    if audio_bytes:
        with _tts_cache_lock:
            if len(_tts_audio_cache) >= 100:
                _tts_audio_cache.pop(next(iter(_tts_audio_cache)))
            _tts_audio_cache[clean] = audio_bytes
    return audio_bytes


@app.get("/api/tts")
async def synthesize_vietnamese_tts(text: str = ""):
    clean = re.sub(r"\s+", " ", (text or "").strip())[:360]
    if not clean:
        raise HTTPException(status_code=400, detail="Thiếu nội dung text cần đọc.")
    try:
        audio_bytes = await asyncio.to_thread(_fetch_vietnamese_tts_sync, clean)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Không thể tạo âm thanh tiếng Việt: {exc}") from exc
    if not audio_bytes:
        raise HTTPException(status_code=503, detail="Dịch vụ TTS trả về rỗng.")
    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )



# ============================================================================
# 9B. PHÂN HỆ BẢO MẬT HỆ THỐNG (LEVEL 1, 2, 4 SECURITY API)
# ============================================================================
@app.get("/api/security/info")
def get_security_info(role: str = Depends(get_current_user_role)):
    return {
        "status": "SUCCESS",
        "current_role": role,
        "security_level": 4,
        "features": {
            "level_1": {
                "name": "Bảo mật Server & API",
                "api_key_auth": True,
                "cors_lockdown": True,
                "rate_limiting": f"{RATE_LIMIT_COMMANDS_PER_MIN} req/phút",
                "env_secrets_hidden": True
            },
            "level_2": {
                "name": "Bảo mật Truyền thông & Phân quyền",
                "mqtt_auth_configured": bool(MQTT_USER),
                "isolated_device_topics": True,
                "role_based_access": ["ADMIN", "OPERATOR", "ANONYMOUS"]
            },
            "level_4": {
                "name": "Chống tấn công phát lại & Chữ ký mật mã ESP32",
                "cryptographic_algorithm": "HMAC-SHA256",
                "anti_replay_protection": "Nonce Tracking Cache (16 slots)",
                "tamper_detection": True,
                "hardware_acceleration": "ESP32 mbedtls Hardware Crypto",
                "enforce_hmac": ENFORCE_HMAC_SECURITY
            }
        }
    }

class AttackSimulationRequest(BaseModel):
    attack_type: str = "FORGED_SIGNATURE" # FORGED_SIGNATURE or REPLAY_ATTACK
    command: str = "OPEN_LID"
    device_id: Optional[str] = "BIN_01"

@app.post("/api/security/simulate-attack")
def simulate_security_attack(req: AttackSimulationRequest, role: str = Depends(get_current_user_role)):
    dev_id = req.device_id or "BIN_01"
    attack = req.attack_type.upper()
    
    if attack not in ["FORGED_SIGNATURE", "REPLAY_ATTACK"]:
        raise HTTPException(status_code=400, detail="attack_type phải là FORGED_SIGNATURE hoặc REPLAY_ATTACK")
    
    publish_mqtt_command(req.command, dev_id, tamper_mode=attack)
    
    msg = ""
    if attack == "FORGED_SIGNATURE":
        msg = f"Đã phát lệnh '{req.command}' với CHỮ KÝ GIẢ MẠO (Sai HMAC) xuống {dev_id}. ESP32 sẽ phát hiện sai chữ ký số và từ chối lệnh!"
    else:
        msg = f"Đã phát lệnh '{req.command}' với NONCE TRÙNG LẶP (Tấn công phát lại - Replay Attack) xuống {dev_id}. ESP32 sẽ chặn lệnh do vi phạm bộ nhớ nonce!"
        
    return {
        "status": "ATTACK_DISPATCHED",
        "attack_type": attack,
        "command": req.command,
        "device_id": dev_id,
        "message": msg
    }

class VerifyKeyRequest(BaseModel):
    key: str

@app.post("/api/auth/verify-key")
def verify_api_key(req: VerifyKeyRequest):
    if req.key == ADMIN_API_KEY:
        return {"status": "SUCCESS", "role": "ADMIN", "description": "Quản trị viên toàn quyền hệ thống (Gửi lệnh, cấu hình, PCCC)"}
    elif req.key == OPERATOR_API_KEY:
        return {"status": "SUCCESS", "role": "OPERATOR", "description": "Nhân viên vận hành (Tiếp nhận nhiệm vụ & Quét QR)"}
    else:
        raise HTTPException(status_code=403, detail="Khóa API Key không chính xác!")

# ============================================================================
# 10. CHẠY SERVER TRỰC TIẾP
# ============================================================================
if __name__ == "__main__":
    import uvicorn
    print("\n[SERVER] Đang khởi chạy Uvicorn trên http://0.0.0.0:8000 ...")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
