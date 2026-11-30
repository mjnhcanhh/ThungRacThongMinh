"""
FastAPI Backend cho Hệ thống Thùng rác thông minh 2 ngăn (Hữu cơ - Vô cơ).
- POST /classify  : Nhận ảnh JPEG từ ESP32-CAM -> Gemini 2.5 Flash Structured Outputs (ORGANIC | INORGANIC)
- POST /telemetry : Nhận telemetry mỗi 5s từ ESP32 chính -> lưu in-memory + cảnh báo Telegram chống spam 15 phút
- GET  /status    : Trả về trạng thái mới nhất của thùng rác trong bộ nhớ
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

import requests
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

# Ưu tiên nạp .env trong thư mục hiện tại, fallback sang .env thư mục cha nếu có
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env", override=False)

if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("smart-bin-2ngan")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_COOLDOWN_SECONDS = int(os.getenv("TELEGRAM_COOLDOWN_SECONDS", "900"))  # 15 phút
FILL_ALERT_THRESHOLD = float(os.getenv("FILL_ALERT_THRESHOLD", "85.0"))
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(10 * 1024 * 1024)))  # 10 MB

SUPPORTED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}

CLASSIFY_SYSTEM_INSTRUCTION = """
Bạn là hệ thống thị giác máy tính (AI Vision) cho thùng rác thông minh 2 ngăn (Hữu cơ - Vô cơ).
Nhiệm vụ: Quan sát ảnh từ camera ESP32-CAM và phân loại vật thể rác CHÍNH vào DUY NHẤT 1 trong 2 nhóm sau:

1. ORGANIC (Rác hữu cơ):
   - Thức ăn thừa, cơm canh, thịt cá, xương động vật.
   - Vỏ trái cây, rau củ hư hỏng, hoa lá cây, bã trà, bã cà phê.

2. INORGANIC (Rác vô cơ & các loại rác còn lại):
   - Chai nhựa, ly nhựa, ống hút, túi nilon, hộp xốp, bao bì nhựa.
   - Vỏ lon kim loại, đồ sắt nhôm, giấy, bìa carton, thủy tinh, sành sứ, khẩu trang và toàn bộ rác không phân hủy sinh học còn lại.

Quy tắc bắt buộc:
- Chỉ trả về đúng 1 giá trị category trong {"ORGANIC", "INORGANIC"}.
- confidence là số thực trong [0.0, 1.0].
- item_name là tên món rác bằng tiếng Việt ngắn gọn, rõ ràng (2-6 từ), ví dụ: "Chai nhựa nước suối", "Vỏ chuối chín", "Lon nước ngọt nhôm", "Cơm thức ăn thừa".
- Nếu ảnh mờ/tối/không rõ vật thể, chọn INORGANIC với confidence < 0.4 và item_name = "Không nhận diện rõ vật thể".
""".strip()


class BinCategory(str, Enum):
    """2 ngăn phân loại rác: Hữu cơ (ORGANIC) và Vô cơ (INORGANIC)."""

    ORGANIC = "ORGANIC"
    INORGANIC = "INORGANIC"


class WasteClassificationResponse(BaseModel):
    """Schema JSON trả về cho ESP32-CAM theo Structured Outputs."""

    category: BinCategory = Field(
        description="Nhóm rác: ORGANIC (hữu cơ) hoặc INORGANIC (vô cơ)."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Độ tin cậy dự đoán từ 0.0 đến 1.0.",
    )
    item_name: str = Field(
        min_length=1,
        max_length=100,
        description="Tên món rác bằng tiếng Việt.",
    )


class TelemetryPayload(BaseModel):
    """Dữ liệu JSON từ ESP32 chính gửi lên mỗi 5 giây."""

    organic_percent: float = Field(..., ge=0.0, le=100.0, description="Mức đầy ngăn hữu cơ (%)")
    inorganic_percent: float = Field(..., ge=0.0, le=100.0, description="Mức đầy ngăn vô cơ (%)")
    is_fire: bool = Field(default=False, description="Trạng thái phát hiện cháy (True/False)")
    gas_level: int = Field(..., ge=0, description="Chỉ số nồng độ khí gas / mùi hôi")


@dataclass
class AlertRule:
    key: str
    message: str


@dataclass
class BinRuntimeState:
    """Lưu trạng thái telemetry mới nhất và lịch sử chống spam Telegram trong bộ nhớ."""

    lock: Optional[asyncio.Lock] = None
    latest_telemetry: Optional[dict[str, Any]] = None
    updated_at: Optional[str] = None
    total_packets: int = 0
    last_alert_monotonic: dict[str, float] = field(default_factory=dict)
    last_alert_iso: dict[str, str] = field(default_factory=dict)

    def get_lock(self) -> asyncio.Lock:
        if self.lock is None:
            self.lock = asyncio.Lock()
        return self.lock


runtime_state = BinRuntimeState()
gemini_client: Optional[genai.Client] = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Khởi tạo và giải phóng Google GenAI Client theo vòng đời ứng dụng."""
    global gemini_client
    runtime_state.lock = asyncio.Lock()
    if not GEMINI_API_KEY:
        logger.warning("GEMINI_API_KEY chưa được cấu hình. Endpoint POST /classify sẽ trả HTTP 503.")
        gemini_client = None
    else:
        gemini_client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        logger.info("Đã khởi tạo Google GenAI Client (model=%s, api_version=v1beta).", GEMINI_MODEL)

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID chưa cấu hình (chỉ log cảnh báo nội bộ).")

    yield

    if gemini_client is not None:
        try:
            gemini_client.close()
        except Exception:
            pass
        gemini_client = None
        logger.info("Đã đóng Google GenAI Client.")


app = FastAPI(
    title="Smart Trash Bin 2-Chamber API (Organic / Inorganic)",
    description="FastAPI server phân loại rác 2 ngăn với Gemini 2.5 Flash & giám sát telemetry + Telegram",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def detect_image_mime_type(data: bytes, declared_mime: Optional[str] = None) -> str:
    """Nhận diện định dạng ảnh qua magic bytes hoặc Content-Type."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"

    if declared_mime:
        cleaned = declared_mime.split(";")[0].strip().lower()
        if cleaned == "image/jpg":
            return "image/jpeg"
        if cleaned in SUPPORTED_MIME_TYPES:
            return cleaned

    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="Payload không phải ảnh hợp lệ (hỗ trợ JPEG/PNG/WEBP).",
    )


async def extract_image_bytes(request: Request) -> tuple[bytes, str, str]:
    """Hỗ trợ nhận ảnh từ ESP32-CAM theo cả raw bytes (image/jpeg) lẫn multipart/form-data."""
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()

    if content_type == "multipart/form-data":
        form = await request.form()
        upload = None
        for field_name in ("file", "image", "frame"):
            cand = form.get(field_name)
            if cand is not None and hasattr(cand, "read"):
                upload = cand
                break
        if upload is None:
            for val in form.values():
                if hasattr(val, "read"):
                    upload = val
                    break
        if upload is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Không tìm thấy trường file ảnh trong multipart/form-data.",
            )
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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dữ liệu ảnh gửi lên rỗng (0 bytes).",
        )
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Kích thước ảnh vượt giới hạn {MAX_IMAGE_BYTES // (1024 * 1024)} MB.",
        )

    mime_type = detect_image_mime_type(image_bytes, declared_mime)
    return image_bytes, mime_type, input_mode


def send_telegram_message_sync(text: str) -> bool:
    """Gửi tin nhắn đồng bộ tới Telegram Bot API (được gọi qua BackgroundTasks/thread)."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("[TELEGRAM SKIPPED - chưa cấu hình token/chat_id] %s", text.replace("\n", " | "))
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=10,
        )
        if resp.status_code == 200:
            logger.info("[TELEGRAM SENT] %s", text.splitlines()[0])
            return True
        logger.error("[TELEGRAM ERROR %s] %s", resp.status_code, resp.text)
        return False
    except requests.RequestException as exc:
        logger.error("[TELEGRAM EXCEPTION] Không gửi được tin nhắn: %s", exc)
        return False


def _monotonic_now() -> float:
    """Wrapper nhỏ quanh time.monotonic() giúp test mock clock mà không ảnh hưởng event loop asyncio."""
    return time.monotonic()


def _evaluate_alert_rules(payload: TelemetryPayload) -> list[AlertRule]:
    """Xác định các điều kiện cần phát cảnh báo từ gói telemetry."""
    rules: list[AlertRule] = []
    if payload.is_fire:
        rules.append(
            AlertRule(
                key="fire_alarm",
                message=(
                    "🔥 CẢNH BÁO CHÁY tại thùng rác! Đã kích hoạt bơm PCCC!\n"
                    f"Khí gas: {payload.gas_level} | Hữu cơ: {payload.organic_percent:.1f}% | Vô cơ: {payload.inorganic_percent:.1f}%"
                ),
            )
        )
    if payload.organic_percent >= FILL_ALERT_THRESHOLD:
        rules.append(
            AlertRule(
                key="organic_full",
                message=(
                    "⚠️ Ngăn HỮU CƠ đã đầy, vui lòng thay túi!\n"
                    f"Mức đầy hiện tại: {payload.organic_percent:.1f}% (Khí gas: {payload.gas_level})"
                ),
            )
        )
    if payload.inorganic_percent >= FILL_ALERT_THRESHOLD:
        rules.append(
            AlertRule(
                key="inorganic_full",
                message=(
                    "⚠️ Ngăn VÔ CƠ đã đầy, vui lòng thay túi!\n"
                    f"Mức đầy hiện tại: {payload.inorganic_percent:.1f}%"
                ),
            )
        )
    return rules


async def _dispatch_alert_with_rollback(alert_key: str, sent_mono: float, message: str) -> None:
    """Gửi Telegram ở nền; nếu gửi thất bại sẽ xóa dấu cooldown để lần sau thử lại."""
    ok = await asyncio.to_thread(send_telegram_message_sync, message)
    if not ok and TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        # Chỉ rollback khi có token/chat_id nhưng kết nối lỗi mạng
        async with runtime_state.get_lock():
            if runtime_state.last_alert_monotonic.get(alert_key) == sent_mono:
                runtime_state.last_alert_monotonic.pop(alert_key, None)
                runtime_state.last_alert_iso.pop(alert_key, None)


@app.get("/health")
async def health_check():
    """Kiểm tra nhanh trạng thái sẵn sàng của server."""
    return {
        "status": "ok",
        "model": GEMINI_MODEL,
        "gemini_configured": gemini_client is not None,
        "telegram_configured": bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID),
        "cooldown_seconds": TELEGRAM_COOLDOWN_SECONDS,
    }


@app.post(
    "/classify",
    response_model=WasteClassificationResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {"file": {"type": "string", "format": "binary"}},
                        "required": ["file"],
                    }
                },
            },
        }
    },
)
async def classify_waste(request: Request) -> WasteClassificationResponse:
    """Nhận ảnh JPEG từ ESP32-CAM và phân loại rác 2 ngăn (ORGANIC | INORGANIC) bằng Gemini 2.5 Flash."""
    req_start = time.perf_counter()
    if gemini_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server chưa cấu hình GEMINI_API_KEY trong file .env.",
        )

    image_bytes, mime_type, input_mode = await extract_image_bytes(request)

    try:
        response = await gemini_client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                "Phân loại món rác chính trong ảnh vào đúng ORGANIC hoặc INORGANIC theo JSON Schema.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=CLASSIFY_SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=WasteClassificationResponse,
                temperature=0.0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
    except genai_errors.APIError as exc:
        logger.error("[CLASSIFY ERROR] Gemini API (%s): %s", exc.code, exc.message)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Lỗi Gemini API ({exc.code}): {exc.message}",
        ) from exc
    except Exception as exc:
        logger.exception("[CLASSIFY ERROR] Lỗi không xác định: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Không thể phân loại ảnh qua Gemini: {exc}",
        ) from exc

    result: Optional[WasteClassificationResponse] = response.parsed
    if result is None:
        if not response.text:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Gemini trả về phản hồi rỗng.",
            )
        result = WasteClassificationResponse.model_validate_json(response.text)

    elapsed_ms = (time.perf_counter() - req_start) * 1000.0
    logger.info(
        '[CLASSIFY OK] mode=%s size=%.1fKB -> category=%s confidence=%.2f item="%s" (%.1fms)',
        input_mode,
        len(image_bytes) / 1024.0,
        result.category.value,
        result.confidence,
        result.item_name,
        elapsed_ms,
    )
    return result


@app.post("/telemetry")
async def receive_telemetry(payload: TelemetryPayload, background_tasks: BackgroundTasks):
    """Nhận JSON trạng thái mỗi 5s từ ESP32 chính, lưu in-memory và gửi Telegram chống spam 15 phút."""
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    now_mono = _monotonic_now()

    rules = _evaluate_alert_rules(payload)
    alerts_triggered: list[str] = []
    alerts_suppressed: list[str] = []

    async with runtime_state.get_lock():
        runtime_state.latest_telemetry = payload.model_dump()
        runtime_state.updated_at = now_iso
        runtime_state.total_packets += 1

        for rule in rules:
            last_sent = runtime_state.last_alert_monotonic.get(rule.key)
            if last_sent is None or (now_mono - last_sent) >= TELEGRAM_COOLDOWN_SECONDS:
                runtime_state.last_alert_monotonic[rule.key] = now_mono
                runtime_state.last_alert_iso[rule.key] = now_iso
                alerts_triggered.append(rule.key)
                background_tasks.add_task(_dispatch_alert_with_rollback, rule.key, now_mono, rule.message)
            else:
                alerts_suppressed.append(rule.key)

    logger.info(
        "[TELEMETRY] organic=%.1f%% inorganic=%.1f%% fire=%s gas=%d | triggered=%s suppressed=%s",
        payload.organic_percent,
        payload.inorganic_percent,
        payload.is_fire,
        payload.gas_level,
        alerts_triggered,
        alerts_suppressed,
    )

    return {
        "status": "ok",
        "telemetry": payload.model_dump(),
        "updated_at": now_iso,
        "alerts_triggered": alerts_triggered,
        "alerts_suppressed_by_cooldown": alerts_suppressed,
    }


@app.get("/status")
async def get_bin_status():
    """Trả về trạng thái mới nhất của thùng rác 2 ngăn lưu trong bộ nhớ."""
    async with runtime_state.get_lock():
        if runtime_state.latest_telemetry is None:
            return {
                "has_data": False,
                "message": "Chưa nhận được gói telemetry nào từ ESP32.",
                "telemetry": None,
                "updated_at": None,
                "total_packets": 0,
                "last_alerts_sent_at": {},
            }

        telemetry_copy = dict(runtime_state.latest_telemetry)
        updated_at = runtime_state.updated_at
        total_packets = runtime_state.total_packets
        last_alerts = dict(runtime_state.last_alert_iso)

    return {
        "has_data": True,
        "telemetry": telemetry_copy,
        "alerts_active": {
            "organic_full": telemetry_copy["organic_percent"] >= FILL_ALERT_THRESHOLD,
            "inorganic_full": telemetry_copy["inorganic_percent"] >= FILL_ALERT_THRESHOLD,
            "is_fire": bool(telemetry_copy["is_fire"]),
        },
        "updated_at": updated_at,
        "total_packets": total_packets,
        "last_alerts_sent_at": last_alerts,
        "cooldown_seconds": TELEGRAM_COOLDOWN_SECONDS,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
