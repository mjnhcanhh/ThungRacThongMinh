-- ============================================================================
-- ĐỒ ÁN IOT: THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY
-- HỆ CƠ SỞ DỮ LIỆU POSTGRESQL NÂNG CAO - HỆ THỐNG SMART CITY FLEET
-- Nhóm 13: Võ Minh Cảnh (2001230065) & Hồ Thị Thanh Nhã (2001230592)
-- ============================================================================

-- 1. BẢNG QUẢN LÝ THIẾT BỊ (DEVICES) - TÍCH HỢP TỌA ĐỘ GIS VÀ CẢM BIẾN MÔI TRƯỜNG
CREATE TABLE IF NOT EXISTS devices (
    device_id VARCHAR(50) PRIMARY KEY,
    location VARCHAR(255) NOT NULL DEFAULT 'Khuôn viên A - Giảng đường 1',
    latitude NUMERIC(9, 6) DEFAULT 10.801800,   -- Tọa độ GPS phục vụ Bản đồ số Leaflet
    longitude NUMERIC(9, 6) DEFAULT 106.638500,
    is_online BOOLEAN NOT NULL DEFAULT FALSE,
    last_seen TIMESTAMP WITH TIME ZONE,
    distance_cm NUMERIC(6, 2) DEFAULT 30.00,
    fill_percent NUMERIC(6, 2) DEFAULT 0.00,
    bin_status VARCHAR(20) NOT NULL DEFAULT 'NORMAL' CHECK (bin_status IN ('NORMAL', 'NEAR_FULL', 'FULL')),
    lid_state VARCHAR(20) NOT NULL DEFAULT 'CLOSED' CHECK (lid_state IN ('OPEN', 'CLOSED')),
    measure_quality VARCHAR(20) NOT NULL DEFAULT 'OK' CHECK (measure_quality IN ('OK', 'ERROR')),
    maintenance_mode BOOLEAN NOT NULL DEFAULT FALSE,
    post_collect_low_count INT NOT NULL DEFAULT 0, -- Đếm 3 chu kỳ liên tiếp < 20%
    battery_pct INT DEFAULT 96,                    -- Pin / Năng lượng mặt trời (%)
    temperature_c NUMERIC(4, 1) DEFAULT 29.5,      -- Cảm biến nhiệt độ (°C)
    est_weight_kg NUMERIC(5, 2) DEFAULT 0.0,       -- Ước lượng khối lượng rác (kg)
    predicted_full_mins INT DEFAULT NULL,          -- Dự báo AI: số phút nữa sẽ đầy
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 2. BẢNG LƯU TRỮ LỊCH SỬ ĐO TELEMETRY (TELEMETRY_LOGS)
CREATE TABLE IF NOT EXISTS telemetry_logs (
    id BIGSERIAL PRIMARY KEY,
    device_id VARCHAR(50) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    distance_cm NUMERIC(6, 2),
    fill_percent NUMERIC(6, 2),
    bin_status VARCHAR(20) NOT NULL,
    lid_state VARCHAR(20) NOT NULL,
    measure_quality VARCHAR(20) NOT NULL,
    battery_pct INT DEFAULT 96,
    temperature_c NUMERIC(4, 1) DEFAULT 29.5,
    est_weight_kg NUMERIC(5, 2) DEFAULT 0.0,
    seq_num BIGINT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_telemetry_logs_device_created 
ON telemetry_logs(device_id, created_at DESC);

-- 3. BẢNG QUẢN LÝ SỰ KIỆN CẢNH BÁO ĐẦY RÁC (ALERT_EVENTS)
CREATE TABLE IF NOT EXISTS alert_events (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(50) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED')),
    fill_percent_at_trigger NUMERIC(6, 2) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    resolved_at TIMESTAMP WITH TIME ZONE,
    last_notified_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alert_events_open 
ON alert_events(device_id, status) WHERE status = 'OPEN';

-- 4. BẢNG QUẢN LÝ CÔNG VIỆC THU GOM RÁC (COLLECTION_TASKS)
CREATE TABLE IF NOT EXISTS collection_tasks (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(50) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    task_type VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED' CHECK (task_type IN ('SCHEDULED', 'PRIORITY')),
    scheduled_time VARCHAR(10),
    assignee VARCHAR(100) DEFAULT 'Chưa phân công',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (status IN (
        'PENDING', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_VERIFY', 'COMPLETED', 'NEEDS_CHECK'
    )),
    fill_before NUMERIC(6, 2),
    fill_after NUMERIC(6, 2),
    qr_verified BOOLEAN DEFAULT FALSE, -- Xác thực quét QR tại thùng khi thu gom
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_collection_tasks_status 
ON collection_tasks(device_id, status);

-- ============================================================================
-- DỮ LIỆU KHỞI TẠO HỆ THỐNG SMART CITY (FLEET MANAGEMENT: BIN_01, BIN_02, BIN_03)
-- ============================================================================

INSERT INTO devices (
    device_id, location, latitude, longitude, is_online, distance_cm, fill_percent, bin_status, lid_state, measure_quality, battery_pct, temperature_c, est_weight_kg
) VALUES 
(
    'BIN_01', 'Khuôn viên A - Giảng đường 1', 10.801800, 106.638500, FALSE, 30.00, 0.00, 'NORMAL', 'CLOSED', 'OK', 96, 29.5, 0.0
),
(
    'BIN_02', 'Thư viện Trung tâm', 10.803200, 106.639700, TRUE, 12.00, 72.00, 'NEAR_FULL', 'CLOSED', 'OK', 92, 28.0, 8.6
),
(
    'BIN_03', 'Nhà ăn & Căn-tin sinh viên', 10.800900, 106.637200, TRUE, 6.00, 96.00, 'FULL', 'CLOSED', 'OK', 88, 31.2, 11.5
)
ON CONFLICT (device_id) DO NOTHING;

-- Khởi tạo các mốc lịch thu gom định kỳ và ưu tiên
INSERT INTO collection_tasks (
    device_id, task_type, scheduled_time, assignee, status, fill_before, notes
) VALUES 
('BIN_01', 'SCHEDULED', '07:00', 'Nguyễn Văn A (Ca sáng)', 'PENDING', 0.0, 'Kiểm tra đầu ca sáng và độ sạch cảm biến BIN_01'),
('BIN_02', 'SCHEDULED', '11:30', 'Trần Thị B (Ca trưa)', 'ACCEPTED', 72.0, 'Thu gom định kỳ thư viện sau giờ học buổi sáng'),
('BIN_03', 'PRIORITY', NULL, 'Lê Văn C (Ca chiều)', 'PENDING', 96.0, 'ƯU TIÊN: Căn-tin đạt mức FULL (96%) - Cần thu gom khẩn cấp')
ON CONFLICT DO NOTHING;
