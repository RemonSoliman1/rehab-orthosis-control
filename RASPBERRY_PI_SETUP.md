# Raspberry Pi Setup & Integration Guide (Pi 4 & Pi 5 Compatible)

This guide explains how to wire, program, test, and connect the Raspberry Pi to the web controller:
**Web App:** https://rehab-orthosis-control.vercel.app/

> `rehab_server.py` uses **`gpiozero` + `lgpio`**, so the **exact same code works on both Raspberry Pi 4 and Raspberry Pi 5** (unlike legacy `RPi.GPIO`, which fails on Pi 5).

---

## 1. How the Website & Raspberry Pi Communicate

1. The web app (`index.html`) tracks the user's hand(s) via MediaPipe in the browser and sends JSON over WebSocket to port **`8765`** at up to **20 Hz**.
2. **Browser → Raspberry Pi messages:**
   - Live tracking: `{"type": "live", "angles": [thumb, index, middle, ring, pinky], "cv_orthosis": [...]}`
   - Open hand (`0°`): `{"type": "cmd", "cmd": "OPEN"}`
   - Gentle fist (ramped, stops per-finger on touch): `{"type": "cmd", "cmd": "FIST"}`
   - Peace sign calibration sweep: `{"type": "cmd", "cmd": "CAL_SEQ"}`
   - Custom gestures: `{"type": "cmd", "cmd": "CUSTOM_1", "angles": [t, i, m, r, p]}`
3. **Raspberry Pi → Browser telemetry (sent at 20 Hz):**
   - `{"type": "telemetry", "flex": [thumb_deg, index_deg], "touch": [idx, mid, ring, pinky]}` (`0` or `1` per touch sensor)

---

## 2. Hardware Wiring Pinout

### A. I2C Bus (PCA9685 Servo Driver + ADS1115 ADC)
Both boards share the Pi's I2C bus:
| Raspberry Pi Pin | Function | PCA9685 | ADS1115 |
|---|---|---|---|
| **Pin 1** (`3.3V`) | Logic Power | `VCC` | `VDD` |
| **Pin 6** (`GND`) | Common Ground | `GND` | `GND` |
| **Pin 3** (`GPIO 2 / SDA`) | I2C Data | `SDA` | `SDA` |
| **Pin 5** (`GPIO 3 / SCL`) | I2C Clock | `SCL` | `SCL` |

> **CRITICAL POWER RULE:** Connect an **external 5V–6V (5A+) power supply** to the PCA9685 **`V+` / `GND` screw terminal** to power the 5 MG995 servos. **Never** power MG995 servos from the Raspberry Pi's 5V pin. Make sure the external PSU's `GND` is connected to the Pi's `GND` (common ground).

### B. PCA9685 Servo Channels
| Channel | Finger |
|---|---|
| `CH0` | Thumb MG995 |
| `CH1` | Index MG995 |
| `CH2` | Middle MG995 |
| `CH3` | Ring MG995 |
| `CH4` | Pinky MG995 |

### C. ADS1115 Analog Flex Sensors
Wire each flex sensor as a voltage divider (`3.3V` — Flex Sensor — `Ax` — Fixed Resistor `10kΩ–47kΩ` — `GND`):
| ADS1115 Input | Finger |
|---|---|
| `A0` (`P0`) | Thumb Flex Sensor |
| `A1` (`P1`) | Index Flex Sensor |

### D. 4 Palm Touch Sensors & 4 Feedback LEDs (BCM GPIO)
| Finger | Touch Sensor Input (BCM / Physical Pin) | Feedback LED Output (BCM / Physical Pin, via 220Ω–330Ω resistor to GND) |
|---|---|---|
| **Index** | `GPIO 17` (Pin 11) | `GPIO 5` (Pin 29) |
| **Middle** | `GPIO 27` (Pin 13) | `GPIO 6` (Pin 31) |
| **Ring** | `GPIO 22` (Pin 15) | `GPIO 13` (Pin 33) |
| **Pinky** | `GPIO 23` (Pin 16) | `GPIO 19` (Pin 35) |

- If your touch sensors output `3.3V` when touched (e.g. TTP223 or microswitch wired to `3.3V`), keep `TOUCH_ACTIVE_LOW = False` in `rehab_server.py`.
- If your microswitches short the GPIO pin to `GND` when pressed, set `TOUCH_ACTIVE_LOW = True` in `rehab_server.py`.

---

## 3. Raspberry Pi Software Setup (Pi 4 & Pi 5)

Run these commands in the Raspberry Pi terminal:

### Step 1: Check Pi model & enable I2C
```bash
cat /proc/device-tree/model
sudo apt update
sudo apt install -y git python3-venv python3-pip i2c-tools python3-lgpio swig liblgpio-dev
sudo raspi-config
```
Inside `raspi-config`: go to **Interface Options → I2C → Enable**, then reboot if prompted:
```bash
sudo reboot
```

Verify both I2C boards are detected (`0x40` = PCA9685, `0x48` = ADS1115):
```bash
i2cdetect -y 1
```

### Step 2: Clone this repository & install Python packages
```bash
git clone https://github.com/RemonSoliman1/rehab-orthosis-control.git
cd rehab-orthosis-control

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Step 3: Start the WebSocket server
```bash
source venv/bin/activate
python rehab_server.py
```
You should see:
`Rehab Orthosis WebSocket Server running on ws://0.0.0.0:8765`

---

## 4. Connect the Vercel Web App (`https://`) to the Pi (`wss://`)

Because `https://rehab-orthosis-control.vercel.app/` uses HTTPS, browsers block plain `ws://192.168.x.x:8765` by default (especially on phones). Use a free Cloudflare Quick Tunnel on the Raspberry Pi to get an encrypted `wss://` link:

### Install `cloudflared` on Raspberry Pi (64-bit Raspberry Pi OS)
```bash
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb -o cloudflared.deb
sudo dpkg -i cloudflared.deb
```
*(If using 32-bit Raspberry Pi OS, use `cloudflared-linux-arm.deb` or `cloudflared-linux-armhf.deb` instead.)*

### Run the tunnel (in a second terminal while `rehab_server.py` is running)
```bash
cloudflared tunnel --url http://localhost:8765
```
Cloudflare will print a URL like:
`https://random-words-here.trycloudflare.com`

1. Open **https://rehab-orthosis-control.vercel.app/** on your desktop or phone.
2. Paste `random-words-here.trycloudflare.com` (or `wss://random-words-here.trycloudflare.com`) into the Pi address box.
3. Click **Connect Pi**.

*(Optional desktop-only local Wi-Fi shortcut without Cloudflare: in desktop Chrome/Edge, click the tune/lock icon next to the Vercel URL → **Site settings** → **Insecure content** → **Allow**, then enter the Pi's local IP such as `192.168.1.50`.)*

---

## 5. Bench Safety Testing (Before Putting on a Human Hand!)

1. **Detach the tendon strings / servo horns first** so servos spin freely.
2. Connect the web app and test:
   - **Touch sensors:** Press each of the 4 palm touch sensors one by one and confirm the matching LED lights up and the `Palm Touch` badge (`I`, `M`, `R`, `P`) turns red in the web app.
   - **Flex sensors:** Bend Thumb & Index flex sensors and confirm `Flex (T, I)` updates in the web app.
   - **Servo direction:** Show an **Open** hand (`0°`) vs **Fist** (`140°–160°`). For any servo that pulls the wrong way, flip its entry in `INVERT_SERVO` from `False` to `True` in `rehab_server.py`.
3. **Reattach tendons gently**, hold a **Peace sign (`✌️`)** for ~1 second to run `CAL_SEQ` (calibrates `flex_min_v` and `flex_max_v`), and verify `MAX_SAFE_ANGLE` (`165` by default) does not over-pull any joint.
