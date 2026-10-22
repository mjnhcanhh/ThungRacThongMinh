import os
import sys
import json
import time

if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

# Load diagram.json
with open('diagram.json', 'r', encoding='utf-8') as f:
    diagram = json.load(f)

# Build HTML page
html_template = """<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Wokwi Simulator - BIN_01 Latest Circuit</title>
    <script type="module" src="https://cdn.jsdelivr.net/npm/@wokwi/elements@1.9.2/+esm"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0;
            padding: 0;
            background: #0f172a;
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            color: #f8fafc;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
        }
        #wokwi-board {
            position: relative;
            width: 1280px;
            height: 860px;
            background-color: #151824;
            background-image: 
                radial-gradient(circle, #2a3346 1.2px, transparent 1.2px);
            background-size: 20px 20px;
            border-radius: 16px;
            border: 2px solid #334155;
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.7);
            overflow: hidden;
        }
        #board-header {
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 48px;
            background: rgba(15, 23, 42, 0.9);
            backdrop-filter: blur(8px);
            border-bottom: 1px solid #334155;
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 20px;
            z-index: 100;
        }
        .header-title {
            font-size: 14px;
            font-weight: 800;
            letter-spacing: 0.5px;
            color: #38bdf8;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .header-badge {
            font-size: 11px;
            font-family: monospace;
            background: rgba(34, 197, 94, 0.15);
            color: #4ade80;
            border: 1px solid rgba(34, 197, 94, 0.4);
            padding: 2px 8px;
            border-radius: 6px;
            font-weight: 700;
        }
        .header-meta {
            font-size: 11px;
            color: #94a3b8;
            font-family: monospace;
        }
        .part-container {
            position: absolute;
            z-index: 10;
        }
        .part-label {
            position: absolute;
            bottom: -22px;
            left: 50%;
            transform: translateX(-50%);
            font-size: 10px;
            font-weight: 700;
            color: #cbd5e1;
            background: rgba(15, 23, 42, 0.85);
            border: 1px solid #475569;
            padding: 1px 6px;
            border-radius: 4px;
            white-space: nowrap;
            pointer-events: none;
            z-index: 20;
        }
        #wires-svg {
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            z-index: 5;
            pointer-events: none;
        }
        /* Custom Relay Element */
        .relay-card {
            width: 90px;
            height: 110px;
            background: #0284c7;
            border: 2px solid #0369a1;
            border-radius: 8px;
            box-shadow: 0 4px 10px rgba(0,0,0,0.5);
            position: relative;
            padding: 6px;
            color: white;
            font-size: 9px;
            font-weight: bold;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .relay-cube {
            background: #0369a1;
            border: 1px solid #38bdf8;
            border-radius: 4px;
            height: 48px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            font-size: 8px;
            line-height: 1.1;
        }
        .terminal-block {
            display: flex;
            justify-content: space-around;
            background: #1e293b;
            border-radius: 4px;
            padding: 2px;
        }
        .terminal-pin {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background: #94a3b8;
            border: 1px solid #475569;
        }
    </style>
</head>
<body>
    <div id="wokwi-board">
        <div id="board-header">
            <div class="header-title">
                <i class="fa-solid fa-microchip"></i>
                WOKWI SIMULATION - SƠ ĐỒ MẠCH ĐIỆN TỬ THÙNG RÁC THÔNG MINH BIN_01 (ESP32)
            </div>
            <div style="display: flex; gap: 12px; align-items: center;">
                <span class="header-badge">● 20 MODULES HOÀN CHỈNH</span>
                <span class="header-meta">Nhóm 13: Võ Minh Cảnh & Hồ Thị Thanh Nhã</span>
            </div>
        </div>

        <svg id="wires-svg"></svg>
        <div id="parts-layer"></div>
    </div>

    <script>
        const diagramData = DIAGRAM_DATA_PLACEHOLDER;
        const OFFSET_X = 490;
        const OFFSET_Y = 320;

        const partsLayer = document.getElementById('parts-layer');
        const wiresSvg = document.getElementById('wires-svg');

        // Create parts
        diagramData.parts.forEach(part => {
            const container = document.createElement('div');
            container.id = 'container_' + part.id;
            container.className = 'part-container';
            container.style.left = (part.left + OFFSET_X) + 'px';
            container.style.top = (part.top + OFFSET_Y) + 'px';

            let el;
            if (part.type === 'wokwi-relay-module') {
                el = document.createElement('div');
                el.id = part.id;
                el.className = 'relay-card';
                el.innerHTML = `
                    <div class="terminal-block">
                        <span style="font-size:7px;">VCC</span>
                        <span style="font-size:7px;">GND</span>
                        <span style="font-size:7px;">IN</span>
                    </div>
                    <div class="relay-cube">RELAY 5V<br>10A 250VAC</div>
                    <div class="terminal-block">
                        <span style="font-size:7px;">NO</span>
                        <span style="font-size:7px;">COM</span>
                        <span style="font-size:7px;">NC</span>
                    </div>
                `;
                // custom pinInfo
                el.pinInfo = [
                    { name: 'VCC', x: 20, y: 5 },
                    { name: 'GND', x: 45, y: 5 },
                    { name: 'IN', x: 70, y: 5 },
                    { name: 'NO', x: 20, y: 105 },
                    { name: 'COM', x: 45, y: 105 },
                    { name: 'NC', x: 70, y: 105 }
                ];
            } else {
                el = document.createElement(part.type);
                el.id = part.id;
                if (part.attrs) {
                    for (let key in part.attrs) {
                        el.setAttribute(key, part.attrs[key]);
                    }
                }
            }

            container.appendChild(el);

            // Add Label if defined
            const labelText = (part.attrs && part.attrs.label) ? part.attrs.label : part.id.toUpperCase();
            if (part.type !== 'wokwi-resistor') {
                const lbl = document.createElement('div');
                lbl.className = 'part-label';
                lbl.innerText = labelText;
                container.appendChild(lbl);
            }

            partsLayer.appendChild(container);
        });

        // Function to draw wires after custom elements are loaded
        window.drawWires = function() {
            wiresSvg.innerHTML = '';
            const COLOR_MAP = {
                'red': '#ef4444',
                'black': '#1e293b',
                'cyan': '#06b6d4',
                'magenta': '#d946ef',
                'orange': '#f97316',
                'gold': '#eab308',
                'yellow': '#facc15',
                'green': '#22c55e',
                'purple': '#a855f7',
                'blue': '#3b82f6',
                'white': '#f8fafc'
            };

            const partMap = {};
            diagramData.parts.forEach(p => {
                partMap[p.id] = {
                    part: p,
                    el: document.getElementById(p.id),
                    container: document.getElementById('container_' + p.id)
                };
            });

            function getPinPos(endpoint) {
                const parts = endpoint.split(':');
                const partId = parts[0];
                const pinName = parts[1];

                const pInfo = partMap[partId];
                if (!pInfo) return null;

                const cX = pInfo.part.left + OFFSET_X;
                const cY = pInfo.part.top + OFFSET_Y;

                let px = 20, py = 20;
                if (pInfo.el && pInfo.el.pinInfo) {
                    const pin = pInfo.el.pinInfo.find(p => p.name === pinName);
                    if (pin) {
                        px = pin.x;
                        py = pin.y;
                    }
                }
                return { x: cX + px, y: cY + py };
            }

            diagramData.connections.forEach(conn => {
                const fromEp = conn[0];
                const toEp = conn[1];
                const colorKey = conn[2] || 'green';
                const strokeColor = COLOR_MAP[colorKey] || colorKey;

                const p1 = getPinPos(fromEp);
                const p2 = getPinPos(toEp);
                if (!p1 || !p2) return;

                // Bezier curve wire
                const dx = p2.x - p1.x;
                const dy = p2.y - p1.y;
                const cx1 = p1.x + dx * 0.25;
                const cy1 = p1.y + dy * 0.75 + (Math.abs(dx) > Math.abs(dy) ? 30 : 0);
                const cx2 = p1.x + dx * 0.75;
                const cy2 = p1.y + dy * 0.25 - (Math.abs(dx) > Math.abs(dy) ? 30 : 0);

                const d = `M ${p1.x} ${p1.y} C ${cx1} ${cy1}, ${cx2} ${cy2}, ${p2.x} ${p2.y}`;

                // Outer glow / border
                const pathGlow = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                pathGlow.setAttribute('d', d);
                pathGlow.setAttribute('fill', 'none');
                pathGlow.setAttribute('stroke', '#090d16');
                pathGlow.setAttribute('stroke-width', '4.5');
                pathGlow.setAttribute('stroke-linecap', 'round');
                wiresSvg.appendChild(pathGlow);

                // Main wire
                const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                path.setAttribute('d', d);
                path.setAttribute('fill', 'none');
                path.setAttribute('stroke', strokeColor);
                path.setAttribute('stroke-width', '2.5');
                path.setAttribute('stroke-linecap', 'round');
                wiresSvg.appendChild(path);

                // End terminals
                [p1, p2].forEach(p => {
                    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
                    circle.setAttribute('cx', p.x);
                    circle.setAttribute('cy', p.y);
                    circle.setAttribute('r', '3');
                    circle.setAttribute('fill', '#e2e8f0');
                    circle.setAttribute('stroke', '#0f172a');
                    circle.setAttribute('stroke-width', '1');
                    wiresSvg.appendChild(circle);
                });
            });
        };
    </script>
</body>
</html>"""

html_content = html_template.replace('DIAGRAM_DATA_PLACEHOLDER', json.dumps(diagram))
viewer_path = os.path.abspath('wokwi_diagram_viewer.html')
with open(viewer_path, 'w', encoding='utf-8') as f:
    f.write(html_content)

print(f"[INFO] Đã tạo file viewer: {viewer_path}")

# Run headless selenium to render and capture
options = Options()
options.add_argument('--headless=new')
options.add_argument('--window-size=1400,980')
options.add_argument('--disable-gpu')
options.add_argument('--no-sandbox')
options.add_argument('--hide-scrollbars')

driver = webdriver.Chrome(options=options)
try:
    driver.get('file:///' + viewer_path.replace('\\', '/'))
    time.sleep(3) # Wait for web components

    # Execute wire drawing
    driver.execute_script("window.drawWires();")
    time.sleep(1)

    # Capture the board element
    board_el = driver.find_element("id", "wokwi-board")
    output_png = os.path.join(os.path.dirname(__file__), "screenshots", "08_wokwi_full_circuit_simulation.png")
    board_el.screenshot(output_png)
    print(f"[SUCCESS] Đã chụp ảnh sơ đồ Wokwi mới nhất từ diagram.json:")
    print(f"  + File: {output_png} ({os.path.getsize(output_png)/1024:.1f} KB)")
finally:
    driver.quit()
