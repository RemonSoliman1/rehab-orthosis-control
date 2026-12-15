# InMoov Rehabilitation Hand Orthosis — Complete Project, Code & Digital Electronics Guide

**Live Web App:** https://rehab-orthosis-control.vercel.app/  
**GitHub Repository:** https://github.com/RemonSoliman1/rehab-orthosis-control  

---

## 1. Project Overview, Medical Motivation & Neurorehabilitation Principle

### Target Clinical Conditions
This system is an **active-assistive robotic hand orthosis** built to support motor recovery in patients with **unilateral upper-limb impairment**, including:
- **Post-stroke hemiparesis & flexor spasticity (hypertonia):** Weakness or partial paralysis on one side of the body, often leaving the fingers involuntarily curled and resistant to opening.
- **Peripheral nerve injuries** (median, ulnar, or radial nerve palsy), **incomplete spinal cord injury (SCI)**, **traumatic brain injury (TBI)**, and **post-surgical tendon stiffness**.

### Therapeutic Mechanism: Bilateral Mirror-Guided Neuroplasticity
Rather than running blind pre-programmed loops, the orthosis uses **master–slave bilateral mirror control**:
- The patient’s **healthy (dominant) hand** acts as the **master reference**.
- The **affected (paretic) hand** wears the 3D-printed orthosis (**slave**).
- As the patient opens, closes, or performs functional grips with their healthy hand in front of a webcam, the orthosis synchronously reproduces the motion on the impaired hand.

Combining **voluntary motor intent** with **real-time visual, proprioceptive, and tactile feedback** activates **mirror neuron networks** and promotes **Hebbian neuroplasticity** (*"neurons that fire together, wire together"*), helping re-establish corticospinal motor pathways.

---

## 2. Anatomical & Mechanical Design

In human hand anatomy, finger articulation relies on an **agonist–antagonist** muscle-tendon pair acting across the **MCP** (knuckle), **PIP** (middle), and **DIP** (distal) joints:
- **Flexion (closing):** Driven on the palmar side by *flexor digitorum superficialis (FDS)*, *flexor digitorum profundus (FDP)*, and *flexor pollicis longus (FPL)*.
- **Extension (opening):** Driven on the dorsal side by *extensor digitorum* and *extensor pollicis longus*.

The mechanical orthosis mimics this anatomy safely with **one active pulling direction and one passive elastic return**:
- **Active Flexion (Palm-Mounted Tendon Actuators):** Five **MG995 servo motors** mounted on the palm wind tendon cables routed along the palmar finger rings to pull the **Thumb, Index, Middle, Ring, and Pinky** into flexion.
- **Passive Extension (Dorsal Elastic Bands):** Elastic bands on the back of the orthosis continuously apply gentle extension tension. When the servos release toward $0^\circ$, the elastic bands return the fingers to an open posture without risking rigid mechanical hyperextension injury.

---

## 3. Repository Contents

| File | Purpose |
|---|---|
| `index.html` | Browser-based Computer Vision (MediaPipe Hands) controller, gesture classifier, telemetry UI, CSV data logger, WebSocket client, and PWA install prompt. |
| `manifest.json` | Web App Manifest (`RehabHand`, `standalone` mode, icons) enabling installation on desktop and mobile home screens. |
| `sw.js` | Network-first Service Worker caching the app shell for PWA installability and immediate Vercel updates. |
| `icon-192.png`, `icon-512.png` | PNG app icons required by browser PWA install criteria. |
| `rehab_server.py` | Raspberry Pi 4 & Pi 5 Python WebSocket server (`ws://0.0.0.0:8765`) driving PCA9685 servos, reading ADS1115 flex sensors and GPIO palm touch sensors, lighting LEDs, and enforcing safety clamps. |
| `requirements.txt` | Python dependencies for Raspberry Pi (`websockets`, `gpiozero`, `lgpio`, `adafruit-blinka`, `adafruit-circuitpython-pca9685`, `adafruit-circuitpython-motor`, `adafruit-circuitpython-ads1x15`). |
| `RASPBERRY_PI_SETUP.md` | Hardware wiring tables, I2C setup, Cloudflare `wss://` tunnel guide, and bench safety testing steps. |
| `PROJECT_GUIDE.md` | This complete technical, medical, code, and BIS 471 guide. |

---

## 4. End-to-End System Architecture

```text
[Webcam 1280x720]
       │
       ▼
[MediaPipe Hands (Browser)] ──► 21 Landmarks per hand (Master=Green, Orthosis=Blue)
       │
       ▼
[ang() & getAngles()] ──► Raw flexion angles (0°–180°)
       │
       ▼
[EMA Filter (α = 0.25)] ──► Smoothed reference θ_ref & CV feedback θ_cv
       │
       ▼
[Gesture State Machine + 20 Hz Rate Limiter (50 ms)]
       │
       ▼  WebSocket JSON (ws:// or wss:// port 8765)
[Raspberry Pi: rehab_server.py (asyncio)]
   ├──► [I2C Bus] ──► PCA9685 (12-bit PWM @ 50 Hz) ──► 5× MG995 Servos (Palm Tendons)
   ├──► [I2C Bus] ◄── ADS1115 (16-bit ΔΣ ADC + MUX) ◄── 2× Flex Sensors (Thumb, Index)
   └──► [GPIO]    ◄── 4× Palm Touch Sensors ──► Safety Clamp + 4× Feedback LEDs
       │
       ▼  20 Hz Telemetry JSON (flex + touch)
[Browser UI + CSV Logger] ──► Displays live Flex/Touch + logs (time, θ_ref, θ_cv, θ_flex, touch_idx)
```

---

## 5. Browser & Computer Vision Code Walkthrough (`index.html`)

### 5.1 Explicit DOM References (`L188–L197`)
- **How:** Every UI element (`statusEl`, `detectEl`, `gestureEl`, `connectBtn`, `humanAnglesEl`, `robotAnglesEl`, `flexAnglesEl`, etc.) is fetched via `document.getElementById(...)`.
- **Why:** In browser JavaScript, `window.status` is a reserved built-in string property. Using an implicit global `status.innerText = ...` silently fails on `<h4 id="status">`; explicit `getElementById` prevents that bug.

### 5.2 WebSocket Transport & 20 Hz Rate Limiting (`L229–L308`)
- **How:**
  - `buildWsUrl(raw)` (`L229–L239`) supports bare local IPv4 addresses (`192.168.1.50` → `ws://192.168.1.50:8765`), full `ws://`/`wss://` URLs, or tunnel hostnames (`*.trycloudflare.com` → `wss://...` when served over HTTPS). `localStorage` saves the last entered address (`rehab_pi_addr`).
  - `send(payloadObj, force = false)` (`L302–L308`) drops outgoing packets if `performance.now() - lastSendTime < SEND_INTERVAL_MS` (`50 ms`), unless `force === true`.
- **Why:**
  - Vercel serves the app over `https://`, and browsers block unencrypted `ws://` requests from HTTPS pages as **Mixed Content**—so `wss://` tunnel support is required for mobile and cross-device use.
  - Webcams run at $30\text{–}60\text{ FPS}$, whereas MG995 servos run at $50\text{ Hz}$ and mechanical tendons move much slower. Throttling commands to **20 Hz** ($T_s = 50\text{ ms}$) prevents WebSocket congestion and I2C queue lag on the Pi while smoothly tracking human motion ($<5\text{ Hz}$).
  - `force = true` guarantees one-shot triggers such as `CAL_SEQ` (`L467`) are never skipped by the rate limiter.

### 5.3 Camera Stream & MediaPipe Hands (`L327–L341`, `L515–L522`)
- **How:** `new Camera(video, ...)` feeds $1280 \times 720$ frames into MediaPipe `Hands` configured with `maxNumHands: 2`, `modelComplexity: 1`, `minDetectionConfidence: 0.7`, `minTrackingConfidence: 0.7`, and `selfieMode: true`. MediaPipe returns **21 landmarks per hand** (`0` = wrist, `1–4` = thumb, `5–8` = index, `9–12` = middle, `13–16` = ring, `17–20` = pinky).
- **Why:** `<video>` includes `autoplay muted playsinline` (`L179`) because iOS Safari and Android Chrome block unmuted autoplay and force fullscreen playback without `playsinline`. `selfieMode: true` mirrors landmark coordinates horizontally to align with the CSS-flipped `<video>` (`scaleX(-1)`).

### 5.4 Dominant (Master) vs. Slave Hand Locking (`L427–L451`)
- **How:**
  - If no hands are detected (`L433–L437`), `commandWrist` resets to `null`.
  - On the first detected frame (`commandWrist === null`), landmark `0` (wrist) of `h[0]` is stored as `commandWrist` and assigned to `human` (master, green `#00ff00`).
  - On subsequent frames, `dist(h[i][0], commandWrist)` (`L446–L450`) finds the wrist closest to `commandWrist` so it stays `human`, and if two hands are present (`h.length === 2`), the remaining hand becomes `robot` (orthosis CV feedback, blue `#00aaff`).
- **Why:** MediaPipe does not guarantee consistent array indexing between frames (`h[0]` vs `h[1]` can swap). Anchoring to the master wrist prevents the controller from swapping master and slave hands mid-session.

### 5.5 Finger Angle Geometry (`ang` & `getAngles`, `L369–L386`)
- **How:**
  - `ang(a, b, c)` computes the angle at joint vertex $b$ using the vector dot product between $\overrightarrow{ba} = a - b$ and $\overrightarrow{bc} = c - b$:
    $$\theta_{\text{joint}} = \arccos\!\left(\mathrm{clamp}\!\left(\frac{\overrightarrow{ba} \cdot \overrightarrow{bc}}{\|\overrightarrow{ba}\|\,\|\overrightarrow{bc}\|},\; -1,\; 1\right)\right) \cdot \frac{180}{\pi}$$
  - `getAngles(lm)` evaluates `ang(1,2,4)`, `ang(5,6,8)`, `ang(9,10,12)`, `ang(13,14,16)`, and `ang(17,18,20)` and maps each to a $0^\circ\text{–}180^\circ$ servo flexion target:
    $$\theta_{\text{raw}} = \min\!\big(\max\!\big((180 - \theta_{\text{joint}}) \times 1.5,\; 0\big),\; 180\big)$$
- **Why:**
  - Joint angles are **scale-invariant** (unaffected by distance from the webcam).
  - The $1.5\times$ gain compensates for 2D camera projection where a closed fist still leaves $\theta_{\text{joint}} \approx 60^\circ\text{–}80^\circ$, ensuring full $180^\circ$ travel.
  - Guarding `denom === 0` and clamping the cosine to `[-1, 1]` prevents floating-point rounding (`1.0000000000000002`) from producing `NaN`, which would permanently poison the smoothing filter.

### 5.6 Discrete-Time EMA Low-Pass Filter (`L438–L449`)
- **How:**
  ```js
  smoothHuman[i] = ALPHA * raw[i] + (1 - ALPHA) * smoothHuman[i]; // ALPHA = 0.25
  ```
- **Why:** This **1st-order discrete IIR low-pass filter** ($H(z) = \frac{0.25}{1 - 0.75z^{-1}}$) smooths out frame-to-frame webcam landmark jitter with minimal memory (1 sample) and low latency, preventing servo chatter and overheating.

### 5.7 Gesture State Machine & Tracking Error (`L315–L324`, `L388–L396`, `L455–L513`)
- **How (evaluated in priority order each frame):**
  1. **Calibration (`isPeace`, `L455–L473`):** Holding a Peace sign for $> 800\text{ ms}$ (`HOLD_TIME`) sends `{"type":"cmd","cmd":"CAL_SEQ"}`.
  2. **Custom Trained Gestures (`L475–L482`):** `train()` saves a snapshot of `smoothHuman`. `match()` checks if the Manhattan distance $\sum_{i=0}^4 |\text{cur}_i - \text{tpl}_i| < 70$ (average $< 14^\circ$/finger) and sends the saved pose.
  3. **Fist / Open (`L484–L496`):** Threshold checks send discrete `"FIST"` or `"OPEN"` commands.
  4. **Continuous Mirroring (`LIVE`, `L498–L512`):** Streams rounded `smoothHuman` angles and `cv_orthosis`. `poseError(lastCommand, smoothRobot)` checks whether mean error exceeds `ACCEPT_ERR = 12°` and reports `"Orthosis matched pose"` or `"Adjusting finger <n>"`.
- **Why:** Requiring an $800\text{ ms}$ hold prevents accidental calibration during normal movement, and discrete `FIST`/`OPEN` commands allow the Pi to apply specialized safety ramping.

### 5.8 CSV Data Logging & PWA Installability (`L399–L424`, `L524–L568`)
- **How:** When `robot` is visible, `recordData()` logs `[time, theta_ref, theta_cv, theta_flex, touch_idx]` into `rehab_control_data.csv` via `downloadCSV()`. The PWA script listens for `beforeinstallprompt` to pop up `#installBanner` on desktop/Android (with an iOS Safari banner fallback) and registers `/sw.js`.
- **Why:** Logging reference, CV output, hardware flex sensor, and touch state together provides complete experimental data for step-response and tracking-error plots.

---

## 6. Raspberry Pi Code Walkthrough (`rehab_server.py`)

### 6.1 Hardware Initialization & Pi 4 / Pi 5 Compatibility (`L1–L45`)
- **How:**
  - Uses `gpiozero` (`DigitalInputDevice`, `DigitalOutputDevice`) backed by `lgpio` (`L6`, `L43–L44`).
  - Initializes I2C (`busio.I2C(board.SCL, board.SDA)`), configures `PCA9685` at `50 Hz` (`min_pulse=500, max_pulse=2500` µs on channels `0–4`), and sets up `ADS1115` channels `P0` (Thumb) and `P1` (Index).
- **Why:**
  - Raspberry Pi 5 replaced the older GPIO controller with the RP1 chip, which breaks `RPi.GPIO`. `gpiozero` + `lgpio` runs identically on **both Pi 4 and Pi 5**.
  - `TOUCH_ACTIVE_LOW` (`L31`) configures internal pull-down (`False`) or pull-up (`True`) resistors so touch inputs never float.

### 6.2 Touch Sensing & Coupled LED Feedback (`read_touch_and_update_leds`, `L51–L60`)
- **How:** Reads each `DigitalInputDevice`, turns the matching GPIO LED (`GPIO 5, 6, 13, 19`) on or off immediately, and returns `[0/1, 0/1, 0/1, 0/1]`.
- **Why:** Driving the LEDs directly inside the Pi's local loop gives instant visual confirmation of palm contact without waiting for browser round-trip latency.

### 6.3 Signed Flex Sensor Calibration (`read_flex_angles`, `L63–L73`)
- **How:**
  ```python
  diff = flex_max_v[i] - flex_min_v[i]
  if abs(diff) < 0.05:
      diff = 0.05 if diff >= 0 else -0.05
  deg = ((v - flex_min_v[i]) / diff) * 180.0
  ```
- **Why:** Depending on whether the flex sensor is wired on the $3.3\text{ V}$ side or $\text{GND}$ side of its voltage divider, bending it can either *increase* or *decrease* voltage. Using a signed `diff` works for both orientations, while the `0.05 V` guard prevents division by zero.

### 6.4 Four-Layer Safety Clamping (`apply_servo_angles`, `L76–L94`)
Every servo command passes through four sequential protections before reaching `servos[i].angle`:
1. **Hard Mechanical Limit (`MAX_SAFE_ANGLE = 165`):** Prevents tendon snap or joint hyperflexion.
2. **Slew-Rate Limiting (`max_step`):** During `FIST`, `FIST_STEP_DEG = 10` limits motion to $\le 10^\circ$ per $50\text{ ms}$ tick so fingers close gently.
3. **One-Way Palm Touch Hard Stop (`L87–L90`):**
   ```python
   if i >= 1:
       is_touching = touch_states[i - 1] == 1
       if is_touching and target > current_angles[i]:
           target = current_angles[i]
   ```
   When palm contact is detected (`1`), further flexion (`target > current_angles[i]`) is blocked, while opening (`target < current_angles[i]`) remains allowed so a finger never locks closed.
4. **Spool Direction Inversion (`INVERT_SERVO`, `L92`):** Maps `180 - target` per channel if a tendon winds onto the opposite side of the servo horn.

### 6.5 Non-Blocking Calibration, Async Telemetry & Fail-Safe (`L97–L165`)
- **How:**
  - `CAL_SEQ` launches `run_calibration()` asynchronously via `asyncio.create_task()` (`L157`) and sets `calibrating = True` while sampling open (`flex_min_v`) and flexed (`flex_max_v`) voltages. During calibration, incoming `live` messages are discarded (`L141–L142`).
  - `telemetry_loop()` (`L122–L132`) runs concurrently at `20 Hz` (`await asyncio.sleep(0.05)`), streaming `flex` and `touch` states to the browser.
  - The `finally:` block in `handler()` (`L163–L165`) cancels telemetry and commands `[0, 0, 0, 0, 0]`.
- **Why:**
  - Ignoring `live` frames during calibration prevents queued WebSocket packets from snapping the hand shut once calibration ends.
  - An independent `telemetry_loop` keeps UI sensor readouts updating even when no hands are visible in the webcam.
  - Resetting servos to `0°` on disconnect acts as a **communication-loss fail-safe** to release tendon tension automatically.

---

## 7. Digital Control System Summary

The system implements a **hybrid multi-loop sampled-data digital control architecture** ($f_s = 20\text{ Hz}$, $T_s = 50\text{ ms}$):
- **Reference Signal $r[k]$:** Master hand CV angles (`smoothHuman`) filtered by the discrete IIR EMA filter ($\alpha = 0.25$).
- **Plant:** MG995 actuators + palmar tendon transmission + human finger impedance + dorsal elastic return springs.
- **Inner Actuator Loop:** Internal potentiometer position feedback inside each MG995 tracking the $50\text{ Hz}$ PWM pulse ($500\text{–}2500\,\mu\text{s}$).
- **Outer Supervisory & Safety Loops:**
  - **Digital State Feedback:** 4 binary palm touch switches ($u_i \in \{0, 1\}$) acting as a one-way saturation/anti-windup safety interlock.
  - **Analog Feedback:** Quantized flex angles ($\theta_{\text{flex}}$ on Thumb & Index) plus secondary CV pose error (`poseError`) logged alongside $\theta_{\text{ref}}$.

---

## 8. Digital Electronics Components & BIS 471 Course Mapping

Your **BIS 471 Digital Electronic Systems (1)** assignment focuses on **Part 1: Data Conversion (ADC/DAC)** and **Part 2: Signal Routing & Control (MUX/DEMUX)**. Every core IC in this project maps directly to those topics:

### 8.1 ADS1115 — Data Conversion + Internal Analog Multiplexing (Part 1 & Part 2)
The **ADS1115** digitizes the two analog **flex sensor voltage dividers** (Thumb on `P0`, Index on `P1`):
- **Internal 4:1 CMOS Analog Multiplexer (Part 2 — Signal Routing):** Rather than wiring two separate ADC chips, the ADS1115 uses an internal I2C-controlled analog MUX to route multiple analog input channels sequentially into **one shared ADC core**—directly answering *"Why use a MUX instead of multiple ADCs?"* (lower cost, smaller footprint, lower power, and zero inter-ADC gain mismatch).
- **16-bit Sigma-Delta ($\Delta\Sigma$) ADC Architecture (Part 1 — ADC):**
  - Uses an oversampling $\Delta\Sigma$ modulator and digital decimation filter. Because biomechanical finger motion is slow ($<5\text{–}10\text{ Hz}$), **high precision and $50/60\text{ Hz}$ noise rejection** matter far more than MHz conversion speed (the speed-vs-resolution trade-off in BIS 471 Part 1).
  - **Resolution & Quantization Error:** In single-ended mode (15 magnitude bits, $2^{15} = 32{,}768$ levels) with default Programmable Gain Amplifier (PGA) full-scale $\pm 4.096\text{ V}$:
    $$\text{LSB size} = \frac{4.096\text{ V}}{32{,}768} = 125\,\mu\text{V}, \qquad e_q \le \pm\frac{1}{2}\text{LSB} = \pm 62.5\,\mu\text{V}$$
  - **Sampling Rate & Nyquist Theorem:** Polling at $f_s = 20\text{ Hz}$ yields a Nyquist frequency of $f_N = 10\text{ Hz}$, safely above the $1\text{–}5\text{ Hz}$ rehabilitation bandwidth without aliasing.

### 8.2 PCA9685 — Serial-to-Parallel PWM Distribution (Control & Demultiplexing Concept)
- Raspberry Pi lacks 5 independent hardware PWM pins, and software-timed PWM jitters under Linux multitasking.
- The **PCA9685** receives serial channel addresses and 12-bit duty-cycle registers over a **2-wire I2C bus** and drives **16 independent latched hardware PWM outputs** (`CH0–CH4` used for the 5 MG995 servos).
- **12-Bit PWM Resolution at $50\text{ Hz}$ ($T = 20\text{ ms}$):**
  $$4096\text{ counts per } 20\text{ ms} \implies \Delta t_{\text{LSB}} = \frac{20{,}000\,\mu\text{s}}{4096} \approx 4.88\,\mu\text{s/step}$$
  Across the $500\text{–}2500\,\mu\text{s}$ ($2000\,\mu\text{s}$) servo range, this provides $\approx 410$ discrete steps ($\approx 0.44^\circ$ angular resolution).

### 8.3 GPIO Digital Touch Sensors, Feedback LEDs & I2C Bus
- **4 Digital Touch Sensors (`GPIO 17, 27, 22, 23`):** Threshold palm contact into a **1-bit binary logic state** (`0` or `1`) using CMOS GPIO input buffers with internal pull-down or pull-up resistors.
- **4 Feedback LEDs (`GPIO 5, 6, 13, 19`):** Digital GPIO outputs driving indicator LEDs through $220\text{–}330\,\Omega$ current-limiting resistors for immediate hardware safety indication.
- **I2C Bus (`GPIO 2 / SDA`, `GPIO 3 / SCL`):** Open-drain bidirectional serial bus with pull-up resistors to $3.3\text{ V}$, addressing `0x40` (PCA9685) and `0x48` (ADS1115) over two shared wires.
