"""
ESP32-CAM Waste Classification Server (FastAPI + Google Gemini 2.5 Flash)
Nhận ảnh từ ESP32-CAM (multipart/form-data hoặc raw binary bytes) và phân loại rác
với Structured Outputs (JSON Schema) qua SDK google-genai.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from enum import Enum
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

# Đảm bảo log tiếng Việt hiển thị chuẩn UTF-8 trên Windows terminal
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
logger = logging.getLogger("esp32-cam-classifier")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", 10 * 1024 * 1024))  # 10 MB

SUPPORTED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}

SYSTEM_INSTRUCTION = """
Bạn là hệ thống thị giác máy tính (AI Vision) gắn trong thùng rác thông minh.
Nhiệm vụ: Phân tích ảnh từ camera ESP32-CAM và phân loại món rác CHÍNH vào DUY NHẤT 1 trong 4 nhóm sau:
- PLASTIC: đồ nhựa các loại như chai nhựa, ly nhựa, ống hút, túi nilon, hộp nhựa, nắp nhựa.
- PAPER: giấy, sách vở, tờ rơi, hộp giấy, bìa carton, cốc giấy khô.
- METAL: lon nhôm (nước ngọt, bia), hộp thiếc, nắp kim loại, giấy bạc, đồ kim loại.
- OTHER: rác hữu cơ (thức ăn thừa, vỏ trái cây, rau củ), hộp xốp, thủy tinh, gốm sứ, khẩu trang, rác hỗn hợp hoặc các loại rác còn lại.

Quy tắc bắt buộc:
1. Chỉ chọn đúng 1 giá trị category trong tập: PLASTIC, PAPER, METAL, OTHER.
2. confidence là số thực trong khoảng [0.0, 1.0] thể hiện mức độ tự tin của dự đoán.
3. item_name là tên món rác bằng tiếng Việt ngắn gọn (2-6 từ), ví dụ: "Chai nhựa nước suối", "Lon nước ngọt nhôm", "Thùng bìa carton", "Hộp cơm xốp".
4. Nếu ảnh bị mờ, quá tối hoặc không nhận diện được rác rõ ràng, chọn OTHER với confidence < 0.4 và item_name = "Không nhận diện rõ vật thể".
""".strip()


class WasteCategory(str, Enum):
    """4 nhóm rác cố định cho hệ thống phân loại."""

    PLASTIC = "PLASTIC"
    PAPER = "PAPER"
    METAL = "METAL"
    OTHER = "OTHER"


class WasteClassificationResponse(BaseModel):
    """Schema JSON đầu ra bắt buộc từ Gemini Structured Outputs."""

    category: WasteCategory = Field(
        description="Nhóm phân loại rác: PLASTIC, PAPER, METAL hoặc OTHER."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Độ tin cậy dự đoán từ 0.0 đến 1.0.",
    )
    item_name: str = Field(
        min_length=1,
        max_length=80,
        description="Tên món rác bằng tiếng Việt ngắn gọn.",
    )


gemini_client: Optional[genai.Client] = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Khởi tạo và giải phóng Google GenAI client cùng vòng đời FastAPI."""
    global gemini_client
    if not GEMINI_API_KEY:
        logger.warning(
            "GEMINI_API_KEY chưa được thiết lập! Hãy tạo file .env hoặc export GEMINI_API_KEY trước khi gọi /classify."
        )
        gemini_client = None
    else:
        gemini_client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        logger.info("Đã khởi tạo Google GenAI Client (model=%s, api_version=v1beta)", GEMINI_MODEL)

    yield

    if gemini_client is not None:
        try:
            gemini_client.close()
        except Exception:
            pass
        gemini_client = None
        logger.info("Đã đóng kết nối Google GenAI Client.")


app = FastAPI(
    title="ESP32-CAM Smart Waste Classifier API",
    description="API nhận ảnh từ ESP32-CAM và phân loại rác bằng Gemini 2.5 Flash Structured Outputs",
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
    """Nhận diện MIME type từ magic bytes (ưu tiên cho ESP32 raw bytes) hoặc header."""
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
        detail="Dữ liệu gửi lên không phải định dạng ảnh hợp lệ (chỉ hỗ trợ JPEG, PNG, WEBP).",
    )


async def extract_image_from_request(request: Request) -> tuple[bytes, str, str]:
    """
    Hỗ trợ đồng thời 2 kiểu gửi ảnh từ ESP32-CAM / Client:
    1. multipart/form-data (field 'file', 'image', 'frame' hoặc field UploadFile bất kỳ)
    2. Raw binary bytes (Content-Type: image/jpeg, application/octet-stream, v.v.)
    """
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()

    if content_type == "multipart/form-data":
        try:
            form = await request.form()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Thiếu thư viện python-multipart để đọc multipart/form-data.",
            ) from exc

        upload = None
        for key in ("file", "image", "frame"):
            candidate = form.get(key)
            if candidate is not None and hasattr(candidate, "read"):
                upload = candidate
                break

        if upload is None:
            for value in form.values():
                if hasattr(value, "read"):
                    upload = value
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
            detail="Payload ảnh rỗng (0 bytes).",
        )

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Kích thước ảnh vượt giới hạn {MAX_IMAGE_BYTES // (1024 * 1024)} MB.",
        )

    mime_type = detect_image_mime_type(image_bytes, declared_mime)
    return image_bytes, mime_type, input_mode


@app.get("/health")
async def health_check():
    """Kiểm tra trạng thái server và kết nối API key."""
    return {
        "status": "ok",
        "model": GEMINI_MODEL,
        "gemini_configured": gemini_client is not None,
    }


@app.post(
    "/classify",
    response_model=WasteClassificationResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "file": {"type": "string", "format": "binary"}
                        },
                        "required": ["file"],
                    }
                },
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                },
            },
        }
    },
)
async def classify_waste(request: Request) -> WasteClassificationResponse:
    """Nhận ảnh từ ESP32-CAM và gọi Gemini 2.5 Flash phân loại rác theo JSON Schema."""
    req_start = time.perf_counter()
    client_ip = request.client.host if request.client else "unknown"

    if gemini_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server chưa cấu hình GEMINI_API_KEY.",
        )

    image_bytes, mime_type, input_mode = await extract_image_from_request(request)
    size_kb = len(image_bytes) / 1024.0

    gemini_start = time.perf_counter()
    try:
        response = await gemini_client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                "Hãy phân loại món rác chính trong ảnh theo đúng JSON Schema.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=WasteClassificationResponse,
                temperature=0.0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
    except genai_errors.APIError as exc:
        elapsed_ms = (time.perf_counter() - req_start) * 1000.0
        logger.error(
            "[CLASSIFY ERROR] client=%s mode=%s size=%.1fKB latency=%.1fms | Gemini API error (%s): %s",
            client_ip,
            input_mode,
            size_kb,
            elapsed_ms,
            exc.code,
            exc.message,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Lỗi Gemini API ({exc.code}): {exc.message}",
        ) from exc
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - req_start) * 1000.0
        logger.exception(
            "[CLASSIFY ERROR] client=%s latency=%.1fms | Lỗi không xác định: %s",
            client_ip,
            elapsed_ms,
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Không thể xử lý yêu cầu Gemini: {exc}",
        ) from exc

    gemini_ms = (time.perf_counter() - gemini_start) * 1000.0

    result: Optional[WasteClassificationResponse] = response.parsed
    if result is None:
        if not response.text:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Gemini trả về phản hồi rỗng.",
            )
        result = WasteClassificationResponse.model_validate_json(response.text)

    total_ms = (time.perf_counter() - req_start) * 1000.0
    logger.info(
        '[CLASSIFY OK] client=%s mode=%s mime=%s size=%.1fKB | category=%s confidence=%.2f item="%s" | gemini=%.1fms total=%.1fms',
        client_ip,
        input_mode,
        mime_type,
        size_kb,
        result.category.value,
        result.confidence,
        result.item_name,
        gemini_ms,
        total_ms,
    )
    return result
