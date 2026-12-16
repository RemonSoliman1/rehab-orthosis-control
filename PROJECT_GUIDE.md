# InMoov Rehabilitation Hand Orthosis — Complete Technical, Control & Digital Electronics Guide

**Live Web App:** https://rehab-orthosis-control.vercel.app/  
**GitHub Repository:** https://github.com/RemonSoliman1/rehab-orthosis-control  
**Latest Raspberry Pi Controller:** `rehab_server_adaptive_pid.py`  

---

## 1. Project Overview, Medical Motivation & Neurorehabilitation Principle

### Target Clinical Conditions
This system is an **active-assistive robotic hand orthosis** designed to support motor recovery in patients with **unilateral upper-limb impairment**, including:
- **Post-stroke hemiparesis & flexor spasticity (hypertonia):** Weakness or partial paralysis on one side of the body, frequently accompanied by involuntary finger curling and resistance to extension.
- **Peripheral nerve injuries** (median, ulnar, or radial nerve palsy), **incomplete spinal cord injury (SCI)**, **traumatic brain injury (TBI)**, and **post-surgical tendon stiffness**.

### Therapeutic Mechanism: Bilateral Mirror-Guided Neuroplasticity
Instead of executing blind pre-programmed loops, the orthosis uses **master–slave bilateral mirror control**:
- The patient’s **healthy (dominant) hand** serves as the **master reference**.
- The **affected (paretic) hand** wears the 3D-printed orthosis (**slave**).
- As the patient opens, closes, or performs grips with their healthy hand in front of a camera, the orthosis reproduces the motion on the impaired hand in real time.

Combining **voluntary motor intent** with **synchronized visual, proprioceptive, and tactile feedback** activates **mirror neuron networks** and drives **Hebbian neuroplasticity** (*"neurons that fire together, wire together"*), helping re-establish corticospinal motor pathways.

---

## 2. Anatomical & Mechanical Design

In human hand anatomy, finger articulation relies on an **agonist–antagonist** muscle-tendon pair acting across the **MCP** (knuckle), **PIP** (middle), and **DIP** (distal) joints:
- **Flexion (closing):** Driven on the palmar side by *flexor digitorum superficialis (FDS)*, *flexor digitorum profundus (FDP)*, and *flexor pollicis longus (FPL)*.
- **Extension (opening):** Driven on the dorsal side by *extensor digitorum* and *extensor pollicis longus*.

The mechanical orthosis mimics this anatomy safely with **one active pulling actuator and one passive elastic return**:
- **Active Flexion (Palm-Mounted Tendon Actuators):** Five **MG995 servo motors** mounted on the palm wind tendon cables routed through palmar rings to pull **Thumb, Index, Middle, Ring, and Pinky** into flexion.
- **Passive Extension (Dorsal Elastic Bands):** Elastic bands on the dorsal side apply continuous gentle restoring tension. When the servos release toward $0^\circ$, the elastic bands return the fingers toward extension without risking rigid mechanical hyperextension injury.

---

## 3. Repository & Hardware Mapping Summary

### Current File Roles
| Component / File | Role |
|---|---|
| `index.html` | Browser Computer Vision (MediaPipe Hands), gesture state machine, EMA smoothing, angle mapping, CSV logger, WebSocket client, and PWA install shell. |
| `manifest.json`, `sw.js`, icons | Progressive Web App (PWA) configuration for desktop and mobile installation. |
| `rehab_server_adaptive_pid.py` | Latest Raspberry Pi 4 & Pi 5 WebSocket server (`ws://0.0.0.0:8765`) implementing CV-based adaptive external PID, adaptive slew-rate limiting, 3-point flex calibration, and palm-touch safety stops. |

### Exact Hardware Channel & Pin Mapping (`rehab_server_adaptive_pid.py`)
| Subsystem | Assignment in Latest Code |
|---|---|
| **Servos (PCA9685 I2C `0x40`, 50 Hz)** | Thumb=`CH3`, Index=`CH0`, Middle=`CH1`, Ring=`CH7`, Pinky=`CH5` (`INVERT_SERVO = [True, True, True, True, True]`) |
| **Flex Sensors (ADS1115 I2C `0x48`)** | `A0` = **Middle** (`MIDDLE_CAL`), `A1` = **Index** (`INDEX_CAL`) |
| **Touch Sensors (`gpiozero`, active-HIGH)** | Index=`GPIO23` (Pin 16, enabled), Middle=`GPIO17` (Pin 11, disabled—faulty sensor), Ring=`GPIO22` (Pin 15, enabled), Pinky=`GPIO27` (Pin 13, enabled) |
| **Power Supply** | **DC-DC Buck Converter** (5V–6V high-current external rail for 5× MG995 servos, sharing common `GND` with Raspberry Pi & PCA9685) |

> **Note on Telemetry Label in `index.html`:** `rehab_server_adaptive_pid.py` streams `flex` in order `[Middle, Index]` (along with `flex_voltage`, `flex_raw`, and `touch: [Index, Middle, Ring, Pinky]`), whereas the current `index.html` label displays `hwFlex[0], hwFlex[1]` as `Flex (T, I)`.

---

## 4. End-to-End Multi-Loop System Architecture

```text
[Webcam 1280x720]
       │
       ▼
[MediaPipe Hands (Browser)] ──► 21 Landmarks/hand (Master=Green, Orthosis=Blue)
       │
       ▼
[ang() & getAngles()] ──► Vector dot-product angle -> (180 - θ)*1.5 clamped [0°, 180°]
       │
       ▼
[EMA Filter (α = 0.25)] ──► Smoothed reference θ_ref & Orthosis CV θ_cv
       │
       ▼
[Gesture State Machine + 20 Hz Rate Limiter (50 ms)]
       │
       ▼  WebSocket JSON (ws:// or wss:// port 8765)
[Raspberry Pi: rehab_server_adaptive_pid.py (asyncio)]
   ├──► [Speed Estimator] ──► v_CV = Δθ_CV / Δt (deg/s)
   │
   ├──► [Thumb, Ring, Pinky]: Direct CV + Adaptive Step Limiter (6°–20°/step)
   │
   ├──► [Index (CH0) & Middle (CH1)]:
   │       CV Reference + Adaptive External PID(Kp, Ki, Kd scheduled by speed & error)
   │       ◄── Feedback from ADS1115 Flex Sensors (A1=Index, A0=Middle)
   │
   ├──► [Touch Safety Clamp]: Blocks further closing if active + resets PID
   │
   └──► [I2C Bus] ──► PCA9685 (12-bit PWM @ 50 Hz) ──► 5× MG995 Servos (Buck-powered)
```

---

## 5. Browser Code: Angle Extraction, Smoothing & Control (`index.html`)

### 5.1 MediaPipe Landmark & Dominant/Slave Locking (`L327–L451`)
- MediaPipe Hands runs at $1280 \times 720$ with `maxNumHands: 2`, `minDetectionConfidence: 0.7`, `minTrackingConfidence: 0.7`, and `selfieMode: true`.
- When hands first appear (`commandWrist === null`), landmark `0` (wrist) of `h[0]` is locked as `commandWrist` (**human/master**, green `#00ff00`).
- On every subsequent frame, `dist(h[i][0], commandWrist)` selects the nearest wrist as `human`, and if two hands are visible, assigns the other hand to `robot` (orthosis CV feedback, blue `#00aaff`).
- **Why:** MediaPipe does not guarantee consistent array ordering across frames; locking to the master wrist prevents master and slave hands from swapping if hands move or cross.

### 5.2 Joint Angle Calculation & Gain Scaling (`ang` & `getAngles`, `L369–L386`)
For each finger, `ang(a, b, c)` takes three landmarks (proximal, middle joint vertex $b$, distal) and forms two 2D vectors $\overrightarrow{ba} = a - b$ and $\overrightarrow{bc} = c - b$:
$$\theta_{\text{joint}} = \arccos\!\left(\mathrm{clamp}\!\left(\frac{\overrightarrow{ba} \cdot \overrightarrow{bc}}{\|\overrightarrow{ba}\|\,\|\overrightarrow{bc}\|},\; -1,\; 1\right)\right) \cdot \frac{180}{\pi}$$
- Clamping the cosine to $[-1, 1]$ and checking `denom === 0` prevents floating-point rounding (`1.0000000000000002`) from producing `NaN`, which would permanently poison the smoothing filter.
- `getAngles(lm)` evaluates `[1,2,4]` (Thumb), `[5,6,8]` (Index), `[9,10,12]` (Middle), `[13,14,16]` (Ring), and `[17,18,20]` (Pinky), and converts each angle to a servo flexion target:
  $$\theta_{\text{raw}} = \min\!\big(\max\!\big((180 - \theta_{\text{joint}}) \times 1.5,\; 0\big),\; 180\big)$$
- **Why the $1.5\times$ factor:** In a 2D camera projection, a natural closed fist rarely reaches $\theta_{\text{joint}} = 0^\circ$ (typically $60^\circ\text{–}80^\circ$). Multiplying $(180 - \theta_{\text{joint}})$ by $1.5$ scales the physical finger range smoothly across the full $0^\circ\text{–}180^\circ$ actuator command range, while clamping keeps the command strictly bounded.

### 5.3 Discrete-Time EMA Smoothing Filter (`ALPHA = 0.25`, `L438–L449`)
Before angles are displayed or transmitted, both hands pass through a **1st-order discrete-time IIR Exponential Moving Average (EMA)** filter:
$$y[n] = \alpha\, x[n] + (1 - \alpha)\, y[n - 1], \qquad \alpha = 0.25$$
Its $z$-domain transfer function and cutoff behavior:
$$H(z) = \frac{0.25}{1 - 0.75\, z^{-1}}, \qquad \text{DC gain} = \frac{0.25}{1 - 0.75} = 1$$
- **Why we use it:** Webcam landmarks jitter from frame to frame by several degrees due to lighting and pixel quantization. Without smoothing, that jitter causes high-frequency servo chatter, gear wear, and current spikes. With $\alpha = 0.25$, noise is attenuated smoothly using only 1 sample of state memory, and the time constant at $30\text{ FPS}$ ($T \approx 33\text{ ms}$) is $\tau \approx \frac{T}{\alpha} \approx 133\text{ ms}$—fast enough for natural human mirroring.

### 5.4 Gesture Classification & 20 Hz Rate Limiter (`L302–L308`, `L455–L513`)
- Outgoing packets are rate-limited to `SEND_INTERVAL_MS = 50` ($20\text{ Hz}$) so the WebSocket and Pi I2C bus are never overloaded.
- Priority order: `CAL_SEQ` (Peace sign held $> 800\text{ ms}$, forced immediately) $\to$ custom trained gestures (`match()` sum error $< 70^\circ$) $\to$ `FIST` (`[180,180,180,180,180]`) $\to$ `OPEN` (`[0,0,0,0,0]`) $\to$ `LIVE` (continuous 5-finger angles).
- `poseError()` compares `lastCommand` with `smoothRobot` (`ACCEPT_ERR = 12°`), and `recordData()` logs `[time, theta_ref, theta_cv, theta_flex, touch_idx]` to `rehab_control_data.csv`.

---

## 6. Raspberry Pi Control: Adaptive External PID & Why We Use It (`rehab_server_adaptive_pid.py`)

### 6.1 Why Standard Open-Loop CV Control Is Not Enough (And Why We Added PID)
Sending CV angles straight to the servos assumes the patient’s actual finger moves identically to the motor horn angle. In a real orthosis, **mechanical non-idealities** create steady-state error and lag:
1. **Tendon slack & elasticity:** Cables stretch slightly and wrap differently across finger sizes.
2. **Patient flexor spasticity & dorsal elastic tension:** Stiffness opposes servo flexion, pulling the finger short of the CV target.
3. **Varying motion speed:** A fixed aggressive controller overshoots during fast hand movements, whereas a gentle controller leaves steady-state droop during slow holds.

Because **Index (`A1`)** and **Middle (`A0`)** have real flex sensors measuring the **actual orthosis finger angle**, `rehab_server_adaptive_pid.py` closes an **outer feedback loop** on top of the CV command!

### 6.2 Control Structure: Feedforward CV + Bounded External PID (`L420–L438`)
Instead of asking the PID to drive the entire $0^\circ\text{–}180^\circ$ motion from zero, the CV angle acts as the **main feedforward reference**, and the PID adds a **bounded corrective trim** ($\pm 15^\circ$, `PID_OUTPUT_LIMIT_DEG = 15.0`):
$$u_{\text{target}}[k] = \theta_{\text{CV}}[k] + \Delta u_{\text{PID}}[k], \qquad \Delta u_{\text{PID}}[k] \in [-15^\circ,\; +15^\circ]$$
- **Why feedforward + bounded outer trim?**
  - **Fast response:** $\theta_{\text{CV}}[k]$ immediately puts the servo near the target without waiting for the integrator to wind up.
  - **Safety:** Even if a flex sensor disconnects or reads noisy data, the PID can alter the servo target by at most $\pm 15^\circ$, preventing wild motor swings on a patient’s hand.
  - **Uniformity:** Thumb, Ring, and Pinky (which lack flex sensors) still operate seamlessly under direct CV control (`target = cv_to_servo(...)`).

### 6.3 Step-by-Step Math Inside `AdaptivePID.update()` (`L187–L277`)

1. **Measurement Low-Pass Filter (`PID_MEASUREMENT_FILTER = 0.25`):**
   $$y_f[k] = 0.25\, y[k] + 0.75\, y_f[k - 1]$$
   Removes ADC/flex-sensor ripple before computing error and derivative.

2. **Clamped Time Step & Filtered Derivative-on-Measurement:**
   $$\Delta t = \mathrm{clamp}(t_k - t_{k-1},\; 0.02,\; 0.15)\;\text{s}$$
   $$v_m[k] = \frac{y_f[k] - y_f[k - 1]}{\Delta t}, \qquad d_f[k] = 0.25\, v_m[k] + 0.75\, d_f[k - 1]$$
   - **Why Derivative-on-Measurement (`- kd * d_f`) instead of Derivative-on-Error (`+ kd * de/dt`)?**  
     When the user suddenly snaps their master hand from $0^\circ$ to $120^\circ$, $e[k] = r[k] - y_f[k]$ jumps instantaneously, producing a massive **"derivative kick"** spike. Differentiating only the measured finger angle $y_f[k]$ (with an EMA filter $\alpha=0.25$ on $d_f$) gives pure physical velocity damping without spiking on reference jumps.

3. **Tracking Error:**
   $$e[k] = \theta_{\text{CV}}[k] - y_f[k]$$

4. **Adaptive Gain Scheduling (`L217–L240`):**
   First, `calculate_cv_speeds()` (`L362–L389`) computes the master CV speed $v_{\text{CV}} = \frac{\Delta \theta_{\text{CV}}}{\Delta t}$ in deg/s, and normalizes speed and error to $[0, 1]$:
   $$s = \mathrm{clamp}\!\left(\frac{|v_{\text{CV}}|}{180.0},\; 0,\; 1\right), \qquad \varepsilon = \mathrm{clamp}\!\left(\frac{|e[k]|}{90.0},\; 0,\; 1\right)$$
   Then the base gains ($K_{p0}=0.30,\; K_{i0}=0.010,\; K_{d0}=0.020$) are dynamically scheduled:
   $$K_p(s,\varepsilon) = K_{p0}\,(0.80 + 0.40\,s)\,(0.75 + 0.25\,\varepsilon) \;\in\; [0.18,\; 0.36]$$
   $$K_i(s) = K_{i0}\,(1.00 - 0.70\,s) \;\in\; [0.003,\; 0.010]$$
   $$K_d(s) = K_{d0}\,(0.80 + 0.80\,s) \;\in\; [0.016,\; 0.032]$$
   - **Why schedule gains this way?**
     - **During fast CV motion ($s \to 1$):** $K_p$ and $K_d$ increase to track fast changes and damp overshoot, while $K_i$ drops by $70\%$ so the integrator doesn't accumulate huge lag error during rapid motion.
     - **During slow motion / static holding ($s \to 0$):** $K_p$ and $K_d$ relax for calm stability, while $K_i$ rises to its full $0.010$ value to eliminate steady-state droop caused by elastic band pull or tendon friction.

5. **Conditional Integration Anti-Windup & Clamping (`L243–L272`):**
   - Proposed integral is clamped to `±250.0` (`PID_INTEGRAL_LIMIT`).
   - Output law:
     $$u_{\text{raw}}[k] = K_p\,e[k] + K_i\,I_{\text{prop}}[k] - K_d\,d_f[k]$$
   - **Conditional anti-windup:** If `output > +15° and error > 0` (pushing high while saturated) OR `output < -15° and error < 0` (pushing low while saturated), `self.integral` is **frozen** rather than updated.
   - **Why:** If a patient's finger hits mechanical resistance or spasticity and cannot move further, a naive integrator keeps summing error indefinitely (*windup*), causing dangerous delayed overshoot when the hand relaxes. Freezing `self.integral` prevents windup completely.

### 6.4 Touch Safety Stop & Adaptive Slew-Rate Limiter (`L441–L485`)
1. **One-Way Touch Safety + PID Reset (`L441–L451`):** If an enabled palm touch sensor reads `1` and `target > current_angles[i]`, closing is frozen at `current_angles[i]` and the corresponding PID (`Index` or `Middle`) calls `.reset()` so integral error does not build up while blocked. Opening (`target < current_angles[i]`) remains unrestricted.
2. **Adaptive CV Movement Limiter (`L455–L470`):** Applies to **all 5 fingers**:
   $$\Delta \theta_{\max}(s) = 6.0 + (20.0 - 6.0)\,s \quad \text{(degrees per update)}$$
   Slow hand movements are capped at $6^\circ/\text{update}$ for smooth rehabilitation; fast hand movements unlock up to $20^\circ/\text{update}$ so tracking doesn't feel sluggish.
3. **Hardware Direction Inversion (`L477–L481`):** `hardware_angle = 180.0 - target` when `INVERT_SERVO[i]` is `True`.

---

## 7. Electronics Hardware, Components & Mathematical Modeling

This section details every electronic subsystem in the orthosis, its internal components, and the mathematical equations governing conversion between physical, analog, and digital domains.

---

### 7.1 DC–DC Buck Converter (External Servo Power Rail)

#### Why We Use a Buck Converter (Instead of Pi 5V or Linear Regulator)
Five **MG995** servos under load or stall can draw $1.0\text{–}2.5\text{ A}$ each ($5\text{–}10\text{ A}$ peak combined). Powering them from the Raspberry Pi's 5V header causes brownouts and reboots. Dropping a $12\text{ V}$ adapter/battery down to $5\text{–}6\text{ V}$ using a linear regulator (e.g., 7805) wastes $P_{\text{loss}} = (V_{\text{in}} - V_{\text{out}}) I_{\text{load}} = (12 - 6)\times 4\text{ A} = 24\text{ W}$ as pure heat ($\eta = 50\%$). A **switching DC–DC Buck Converter** achieves **85%–95% efficiency** by storing and releasing energy in reactive components ($L, C$) rather than burning it in resistance.

#### Core Components & Functions
1. **High-Side Switching Element ($Q_1$, Power MOSFET/BJT):** Rapidly switches $V_{\text{in}}$ on and off at switching frequency $f_{\text{sw}}$ (typically $50\text{–}500\text{ kHz}$).
2. **Freewheeling Schottky Catch Diode ($D_1$) (or Low-Side Synchronous MOSFET):** Provides a low-drop current path to keep inductor current flowing continuously when $Q_1$ turns off.
3. **Power Inductor ($L$):** Smooths switched voltage pulses into a continuous triangular current waveform by resisting instantaneous $\frac{di}{dt}$.
4. **Input & Output Capacitors ($C_{\text{in}}, C_{\text{out}}$):** $C_{\text{in}}$ supplies fast switching current pulses; $C_{\text{out}}$ filters inductor ripple current into a low-ripple DC bus for the servos.
5. **PWM Feedback Controller & Voltage Divider ($R_1, R_2$):** Compares a scaled fraction of $V_{\text{out}}$ against an internal precision reference $V_{\text{ref}}$ and adjusts duty cycle $D$ automatically as servo load changes.

#### Mathematical Modeling (Continuous Conduction Mode, CCM)
Let switching period $T_s = \frac{1}{f_{\text{sw}}}$ and duty cycle $D = \frac{t_{\text{on}}}{T_s} \in (0, 1)$:
- **State 1 — Switch ON ($0 \le t < D T_s$):** $Q_1$ conducts, $D_1$ is reverse-biased. Voltage across the inductor is $V_L = V_{\text{in}} - V_{\text{out}} > 0$, so inductor current ramps up linearly:
  $$\frac{di_L}{dt} = \frac{V_{\text{in}} - V_{\text{out}}}{L} \implies \Delta I_{L,\text{on}} = \frac{(V_{\text{in}} - V_{\text{out}})\, D}{f_{\text{sw}}\, L}$$
- **State 2 — Switch OFF ($D T_s \le t < T_s$):** $Q_1$ opens, inductor polarity reverses forward-biasing $D_1$. Neglecting diode drop $V_D$, $V_L = -V_{\text{out}}$, so current ramps down:
  $$\frac{di_L}{dt} = \frac{-V_{\text{out}}}{L} \implies \Delta I_{L,\text{off}} = \frac{-V_{\text{out}}\, (1 - D)}{f_{\text{sw}}\, L}$$
- **Steady-State Inductor Volt-Second Balance ($\langle V_L \rangle = 0$):**
  $$\int_0^{T_s} V_L(t)\,dt = 0 \implies D(V_{\text{in}} - V_{\text{out}}) - (1 - D)V_{\text{out}} = 0 \implies \boxed{V_{\text{out}} = D \cdot V_{\text{in}}}$$
- **Output Voltage Ripple ($\Delta V_{\text{out}}$):** Assuming triangular current ripple $\Delta I_L$ integrates into $C_{\text{out}}$:
  $$\Delta I_L = \frac{V_{\text{out}}(1 - D)}{f_{\text{sw}}\, L}, \qquad \boxed{\Delta V_{\text{out}} = \frac{\Delta I_L}{8\, f_{\text{sw}}\, C_{\text{out}}}}$$
- **Feedback Resistor Calculation:**
  $$V_{\text{out}} = V_{\text{ref}}\left(1 + \frac{R_1}{R_2}\right)$$
  *(For example, on an LM2596 with $V_{\text{ref}} = 1.23\text{ V}$, choosing $R_2 = 1\,\text{k}\Omega$ and $R_1 = 3.88\,\text{k}\Omega$ sets $V_{\text{out}} = 1.23(1 + 3.88) \approx 6.0\text{ V}$.)*
- **Mandatory Common Ground:** The Buck converter's negative output (`GND`) must be wired to both the PCA9685 `GND` and Raspberry Pi `GND` so the PWM signal voltage has a shared $0\text{ V}$ reference.

---

### 7.2 ADS1115 — 16-Bit $\Delta\Sigma$ ADC & Internal 4:1 Analog Multiplexer

#### Why We Use the ADS1115
The Raspberry Pi has **no built-in ADC**—its GPIO pins only detect digital `0` or `1`. The ADS1115 connects via 2-wire **I2C (`0x48`)** and provides four analog channels (`A0–A3`) with 16-bit precision, low noise, and a programmable gain amplifier.

#### Internal Architecture & Components
1. **4:1 CMOS Input Multiplexer (MUX):** Routes `A0` (Middle flex) or `A1` (Index flex) sequentially into a **single shared ADC core** under I2C control—saving PCB area, cost, and channel-to-channel gain drift compared to separate ADCs.
2. **Programmable Gain Amplifier (PGA):** Scales input voltage range (default gain = 1 in `adafruit_ads1x15` sets full-scale range $\text{FSR} = \pm 4.096\text{ V}$).
3. **2nd-Order $\Delta\Sigma$ (Delta-Sigma) Modulator:** Contains an analog difference node, switched-capacitor integrator, 1-bit comparator (1-bit quantizer), and 1-bit feedback DAC running at a high oversampling clock $f_{\text{mod}}$. It outputs a high-speed 1-bit PDM (pulse-density modulated) stream whose average density equals the analog input voltage.
4. **Digital Decimation & Sinc Filter:** Averages and low-pass filters the 1-bit stream, pushing quantization noise to high frequencies (*noise shaping*) and decimating down to a high-resolution 16-bit signed integer.

#### Mathematical Modeling of Analog-to-Digital Conversion
1. **Single-Ended Resolution & LSB Size:**  
   In single-ended mode ($0\text{ V} \le V_{\text{in}} \le V_{CC} = 3.3\text{ V}$), only the positive half of the 16-bit signed range ($0$ to $2^{15} - 1 = 32{,}767$) is used:
   $$\boxed{\text{LSB} = \frac{V_{\text{FSR}}}{2^{15}} = \frac{4.096\,\text{V}}{32{,}768} = 125\,\mu\text{V/count}}$$
2. **Analog Voltage $\leftrightarrow$ Digital Code Conversion:**
   $$N_{\text{ADC}} = \mathrm{round}\!\left(\frac{V_{\text{in}}}{\text{LSB}}\right), \qquad V_{\text{measured}} = N_{\text{ADC}} \times 125\,\mu\text{V}$$
   Using your exact calibration points from `rehab_server_adaptive_pid.py`:
   - **Middle straight ($0^\circ$):** $V = 1.463\,\text{V} \implies N_{\text{ADC}} = \frac{1.463}{1.25 \times 10^{-4}} \approx 11{,}704\text{ counts}$
   - **Middle bent ($180^\circ$):** $V = 0.993\,\text{V} \implies N_{\text{ADC}} = \frac{0.993}{1.25 \times 10^{-4}} \approx 7{,}944\text{ counts}$
   - **Index straight ($0^\circ$):** $V = 0.890\,\text{V} \implies N_{\text{ADC}} = 7{,}120\text{ counts}$
   - **Index bent ($180^\circ$):** $V = 0.595\,\text{V} \implies N_{\text{ADC}} = 4{,}760\text{ counts}$
3. **Quantization Error & SQNR:**
   $$|e_q| \le \frac{1}{2}\text{LSB} = 62.5\,\mu\text{V}, \qquad e_{q,\text{rms}} = \frac{\text{LSB}}{\sqrt{12}} \approx 36.1\,\mu\text{V}$$
   $$\text{SQNR}_{\text{15-bit}} \approx 6.02(15) + 1.76 = 92.06\,\text{dB}$$
4. **Sampling Rate & Nyquist Criterion:**  
   Telemetry and control run at $f_s = 20\text{ Hz}$ ($T_s = 50\text{ ms}$), giving Nyquist frequency $f_N = \frac{f_s}{2} = 10\text{ Hz}$. Since human finger rehabilitation motion stays within $1\text{–}5\text{ Hz}$, $f_s > 2 f_{\max}$ is satisfied without aliasing.

#### Flex Sensor Voltage Divider & Piecewise-Linear Calibration (`voltage_to_angle`, `L297–L313`)
Each flex sensor acts as a bend-dependent resistor $R_{\text{flex}}(\theta)$ in a voltage divider powered from $3.3\text{ V}$:
$$V_{\text{out}}(\theta) = V_{CC} \cdot \frac{R_{\text{fixed}}}{R_{\text{flex}}(\theta) + R_{\text{fixed}}}$$
Notice that in both `MIDDLE_CAL` and `INDEX_CAL`, **$V_{\text{out}}$ decreases as bending increases** ($1.463 \to 1.098 \to 0.993\,\text{V}$ and $0.890 \to 0.727 \to 0.595\,\text{V}$). Because flex resistance increases nonlinearly with bend angle, `rehab_server_adaptive_pid.py` uses **3-point piecewise-linear calibration** (`0°`, `90°`, `180°`):
$$\theta(V) = \theta_{\text{high}} + \frac{V_{\text{high}} - V}{V_{\text{high}} - V_{\text{low}}}\,(\theta_{\text{low}} - \theta_{\text{high}})$$
- *Example (Middle at $V = 1.280\,\text{V}$, between $1.463\,\text{V}$ and $1.098\,\text{V}$):*
  $$\theta = 0 + \frac{1.463 - 1.280}{1.463 - 1.098} \times (90 - 0) = \frac{0.183}{0.365} \times 90 \approx 45.1^\circ$$

---

### 7.3 PCA9685 — 16-Channel 12-Bit I2C PWM Controller

#### Why We Use the PCA9685
Linux on a Raspberry Pi is non-real-time: software-timed GPIO PWM suffers microsecond jitter whenever the OS schedules background tasks, causing servos to twitch. The **PCA9685** offloads PWM generation completely into dedicated hardware over **I2C (`0x40`)**, acting as a **serial-to-parallel latched PWM expander**.

#### Internal Architecture & Components
1. **I2C Slave Interface & Register Bank:** Receives serial address/data bytes over `SDA`/`SCL`.
2. **Internal $25\text{ MHz}$ Oscillator & `PRE_SCALE` Divider:** Sets the global PWM frame frequency ($50\text{ Hz}$).
3. **12-Bit Free-Running Counter ($0 \to 4095$):** Cycles once every PWM period ($20\text{ ms}$).
4. **16 Channel Register Pairs (`LEDn_ON`, `LEDn_OFF`) & Digital Comparators:** For each channel $n$, the output flips HIGH when `counter == LEDn_ON` and flips LOW when `counter == LEDn_OFF`.

#### Mathematical Modeling of Digital-to-PWM Conversion
1. **Prescale Register Calculation ($f_{\text{osc}} = 25\text{ MHz}$, $f_{\text{PWM}} = 50\text{ Hz}$):**
   $$\text{prescale} = \mathrm{round}\!\left(\frac{f_{\text{osc}}}{4096 \cdot f_{\text{PWM}}}\right) - 1 = \mathrm{round}\!\left(\frac{25 \times 10^6}{4096 \times 50}\right) - 1 = 121$$
2. **PWM Period & Time Resolution (12-Bit = 4096 Ticks):**
   $$T_{\text{PWM}} = \frac{1}{50\,\text{Hz}} = 20{,}000\,\mu\text{s}, \qquad \boxed{\Delta t_{\text{LSB}} = \frac{20{,}000\,\mu\text{s}}{4096} \approx 4.883\,\mu\text{s/tick}}$$
3. **Target Angle $\to$ Pulse Width $\to$ 12-Bit Register Count:**  
   With `SERVO_MIN_PULSE_US = 500` ($0^\circ$) and `SERVO_MAX_PULSE_US = 2500` ($180^\circ$):
   $$t_{\text{pulse}}(\theta_{\text{hw}}) = 500 + \frac{\theta_{\text{hw}}}{180} \times 2000\;\mu\text{s}, \qquad \text{OFF\_COUNT} = \mathrm{round}\!\left(\frac{t_{\text{pulse}}}{4.883\,\mu\text{s}}\right)$$
   - At $\theta_{\text{hw}} = 0^\circ$: $t_{\text{pulse}} = 500\,\mu\text{s} \implies \text{OFF\_COUNT} \approx 102$ ($2.5\%$ duty cycle)
   - At $\theta_{\text{hw}} = 90^\circ$: $t_{\text{pulse}} = 1500\,\mu\text{s} \implies \text{OFF\_COUNT} \approx 307$ ($7.5\%$ duty cycle)
   - At $\theta_{\text{hw}} = 180^\circ$: $t_{\text{pulse}} = 2500\,\mu\text{s} \implies \text{OFF\_COUNT} \approx 512$ ($12.5\%$ duty cycle)
   - **Effective Angular Resolution:** $\frac{2000\,\mu\text{s}}{4.883\,\mu\text{s}} \approx 410\text{ discrete steps} \implies \frac{180^\circ}{410} \approx 0.44^\circ/\text{step}$.

---

### 7.4 MG995 Servo Motors (Internal Electromechanical Plant)

Each MG995 is itself a **self-contained closed-loop analog/digital actuator** containing:
1. **Brushed DC Motor & Metal Gear Train:** Converts electrical power into high torque ($\approx 9.4\text{–}11\text{ kg}\cdot\text{cm}$ at $4.8\text{–}6\text{ V}$) at lower shaft speed.
2. **Feedback Potentiometer:** Mechanically coupled to the output horn, producing $V_{\text{pot}} \propto \theta_m$.
3. **Internal Control IC & H-Bridge:** Demodulates the incoming $50\text{ Hz}$ PWM pulse width into a reference voltage $V_{\text{ref}} \propto t_{\text{pulse}}$ and drives the DC motor via an H-bridge proportional to position error $V_{\text{err}} = V_{\text{ref}} - V_{\text{pot}}$.

**Electromechanical Differential Equations:**
$$V_a(t) = I_a(t) R_a + L_a \frac{dI_a}{dt} + K_e \dot{\theta}_m(t)$$
$$J \ddot{\theta}_m(t) + B \dot{\theta}_m(t) = K_t I_a(t) - \tau_{\text{tendon}}(\theta_m) - \tau_{\text{elastic}}(\theta_m)$$
where $R_a, L_a$ are armature resistance/inductance, $K_e, K_t$ are back-EMF and torque constants, $J, B$ are rotor/gear inertia and damping, and $\tau_{\text{tendon}} + \tau_{\text{elastic}}$ represent the opposing patient finger stiffness and dorsal elastic band load—which is precisely why the outer **Adaptive PID** loop is needed to correct steady-state deflection errors!

---

### 7.5 Digital Touch Sensors, GPIO Inputs & I2C Bus Electrical Model

- **Palm Touch Sensors (`GPIO 23, 17, 22, 27`):** Convert physical palm contact into a **1-bit binary state** (`0` or `1`) using capacitive sensing IC comparator/Schmitt-trigger logic (or tactile switch closure) read by CMOS GPIO input buffers. `TOUCH_ACTIVE_LOW = False` enables internal pull-down resistors via `gpiozero` + `lgpio` (compatible with both Raspberry Pi 4 and Pi 5) so inputs stay cleanly at $0\text{ V}$ when untouched.
- **I2C Bus (`GPIO 2 / SDA`, `GPIO 3 / SCL`):** Uses **open-drain** drivers pulled up to $3.3\text{ V}$ through pull-up resistors $R_p$. Devices only pull lines LOW (`0 V`); $R_p$ charges the bus capacitance $C_{\text{bus}}$ back to $3.3\text{ V}$ with RC rise time $t_r \approx 0.8473\, R_p C_{\text{bus}}$ (must satisfy $t_r \le 1000\text{ ns}$ at $100\text{ kHz}$ or $300\text{ ns}$ at $400\text{ kHz}$).

---

## 8. Mapping Everything to BIS 471 Digital Electronic Systems (1)

| BIS 471 Requirement | Project Implementation & Mathematical Justification |
|---|---|
| **Part 1 — ADC Architecture & Trade-offs** | **ADS1115 (16-bit $\Delta\Sigma$ ADC):** Chosen over a Flash ADC because biomechanical finger flexion is slow ($1\text{–}5\text{ Hz}$), prioritizing high precision ($\text{LSB} = 125\,\mu\text{V}$, $e_q \le \pm 62.5\,\mu\text{V}$, $\text{SQNR} \approx 92\text{ dB}$) and $50/60\text{ Hz}$ noise rejection over MHz speed. |
| **Part 1 — Sampling & Nyquist Theorem** | Control & telemetry sample at $f_s = 20\text{ Hz}$ ($T_s = 50\text{ ms}$, $f_N = 10\text{ Hz} > 2 \times 5\text{ Hz}$), capturing all voluntary/rehab hand dynamics without aliasing. |
| **Part 2 — Multiplexers (MUX)** | **ADS1115 Internal 4:1 CMOS Analog MUX:** Routes Middle (`A0`) and Index (`A1`) flex voltage dividers sequentially into one $\Delta\Sigma$ ADC core—saving hardware cost, board space, power, and avoiding multi-ADC gain mismatch. |
| **Part 2 — Signal Distribution / Expansion** | **PCA9685 16-Channel PWM Controller:** Receives serial I2C commands across 2 Pi pins (`SDA`/`SCL`) and outputs 5 parallel, jitter-free 12-bit hardware PWM waveforms ($4.88\,\mu\text{s}$ resolution at $50\text{ Hz}$) to the MG995 servos. |

---

## 9. Clarifying the 4 Feedback Loops & Editable Diagrams

In the physical system, **Computer Vision (`index.html`) acts upstream as the Commander/Reference**, driving `Raspberry Pi → I2C → PCA9685 → 5× MG995 Servos → Orthosis/Hand Plant`. **All feedback sensors lie downstream (after motor actuation)** and feed back upstream:

| # | Feedback Loop | Measured Variable | Where It Goes & What It Does in Code |
|---|---|---|---|
| **1** | **Internal Servo Potentiometer Loop** | Motor horn shaft angle $\theta_m$ | Stays inside each **MG995 servo**; internal H-bridge error amplifier holds the PCA9685 PWM target ($500\text{–}2500\,\mu\text{s}$). *(Does not send a signal back to the Pi.)* |
| **2** | **4× Digital Palm Touch Sensors** | Binary palm closure contact (`0`/`1`) on Index (`GPIO23`), Middle (`GPIO17`, disabled in config due to faulty sensor), Ring (`GPIO22`), Pinky (`GPIO27`) | Sent **from hand → Raspberry Pi GPIO**: freezes further closing (`target = current_angles[i]`) and resets `Index`/`Middle` PID; also forwarded at 20 Hz to Browser UI. |
| **3** | **2× Analog Flex Sensors (Index `A1` & Middle `A0`)** | Real orthosis finger bend voltage $\to \theta_{\text{flex}}$ (`0°–180°`) | Digitized by **ADS1115 (I2C `0x48`) → Raspberry Pi `AdaptivePID`**: closes the outer PID control loop ($e = \theta_{\text{CV}} - \theta_{\text{flex}}$) adding $\pm 15^\circ$ trim; also forwarded at 20 Hz to Browser UI & CSV. |
| **4** | **Computer Vision Slave Hand (`robot`)** | Visually observed orthosis finger angles $\theta_{\text{cv}}$ | Sent **from Orthosis Hand → Webcam → Browser (`index.html`)**: computes `poseError(lastCommand, smoothRobot)` (`ACCEPT_ERR = 12°`), displays `"Adjusting finger N"` / `"Orthosis matched pose"`, and logs `theta_cv` alongside `theta_ref` & `theta_flex` in CSV. *(Note: in the current code, `AdaptivePID` on the Pi uses **Flex sensor** feedback; `cv_orthosis` is used for **visual monitoring, CSV logging, and human-in-the-loop correction** rather than inside `AdaptivePID`.)* |

### Editable Diagram Files
- **Interactive Browser Diagram Editor:** `diagrams.html` (live at `https://rehab-orthosis-control.vercel.app/diagrams.html`) — drag blocks, double-click text, add arrows/blocks, switch between **Block Diagram** and **Flowchart**, and export **SVG** or **2× PNG**.
- **Draw.io File:** `system_diagrams.drawio` — 2-page editable XML file ready for https://app.diagrams.net/ or VS Code Draw.io.
