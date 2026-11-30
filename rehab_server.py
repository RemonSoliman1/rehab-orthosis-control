import asyncio
import json
import board
import busio
import websockets
from gpiozero import DigitalInputDevice, DigitalOutputDevice
from adafruit_pca9685 import PCA9685
from adafruit_motor import servo
import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn

# ================= HARDWARE CONFIGURATION =================
# Works on BOTH Raspberry Pi 4 and Raspberry Pi 5 via gpiozero + lgpio.

# 1. PCA9685 Servo Channels (0=Thumb, 1=Index, 2=Middle, 3=Ring, 4=Pinky)
# Set a finger to True if its tendon pulls when moving 180 -> 0 instead of 0 -> 180.
INVERT_SERVO = [False, False, False, False, False]
MAX_SAFE_ANGLE = 165  # Mechanical tendon travel limit (degrees)
FIST_STEP_DEG = 10    # Max degrees per 50ms tick during FIST so touch stops catch gently

# 2. ADS1115 Flex Sensors (P0=Thumb, P1=Index)
flex_min_v = [1.20, 1.20]  # Calibrated open-hand voltages (updated by CAL_SEQ)
flex_max_v = [2.40, 2.40]  # Calibrated closed-hand voltages (updated by CAL_SEQ)

# 3. 4 Digital Palm Touch Sensors & 4 Feedback LEDs (Index, Middle, Ring, Pinky)
TOUCH_PINS = [17, 27, 22, 23]  # BCM GPIO inputs
LED_PINS   = [5, 6, 13, 19]    # BCM GPIO outputs

# Set False for 3.3V active-HIGH modules (e.g. TTP223 or switch wired to 3.3V).
# Set True if using switches wired to GND (uses internal pull-up, triggers on LOW).
TOUCH_ACTIVE_LOW = False

# ================= INITIALIZE HARDWARE =================
i2c = busio.I2C(board.SCL, board.SDA)

pca = PCA9685(i2c)
pca.frequency = 50
servos = [servo.Servo(pca.channels[i], min_pulse=500, max_pulse=2500) for i in range(5)]

ads = ADS.ADS1115(i2c)
flex_channels = [AnalogIn(ads, ADS.P0), AnalogIn(ads, ADS.P1)]

touch_sensors = [DigitalInputDevice(pin, pull_up=TOUCH_ACTIVE_LOW) for pin in TOUCH_PINS]
leds = [DigitalOutputDevice(pin, initial_value=False) for pin in LED_PINS]

# ================= CONTROL STATE =================
current_angles = [0, 0, 0, 0, 0]
calibrating = False


def read_touch_and_update_leds():
    states = []
    for sensor, led in zip(touch_sensors, leds):
        is_closed = bool(sensor.is_active)
        if is_closed:
            led.on()
        else:
            led.off()
        states.append(1 if is_closed else 0)
    return states


def read_flex_angles():
    angles = []
    for i in range(2):
        v = flex_channels[i].voltage
        diff = flex_max_v[i] - flex_min_v[i]
        # Support both increasing and decreasing voltage-divider wiring
        if abs(diff) < 0.05:
            diff = 0.05 if diff >= 0 else -0.05
        deg = ((v - flex_min_v[i]) / diff) * 180.0
        angles.append(int(max(0, min(180, deg))))
    return angles


def apply_servo_angles(target_angles, touch_states, max_step=None):
    global current_angles
    for i in range(5):
        target = max(0, min(MAX_SAFE_ANGLE, int(target_angles[i])))

        if max_step is not None:
            delta = target - current_angles[i]
            if abs(delta) > max_step:
                target = current_angles[i] + (max_step if delta > 0 else -max_step)

        # Safety Stop: Fingers 1..4 (Index..Pinky) cannot pull further if palm touch is active
        if i >= 1:
            is_touching = touch_states[i - 1] == 1
            if is_touching and target > current_angles[i]:
                target = current_angles[i]

        hw_angle = (180 - target) if INVERT_SERVO[i] else target
        servos[i].angle = hw_angle
        current_angles[i] = target


async def run_calibration():
    global flex_min_v, flex_max_v, calibrating
    if calibrating:
        return
    calibrating = True
    try:
        print("Starting calibration sequence...")
        apply_servo_angles([0, 0, 0, 0, 0], read_touch_and_update_leds())
        await asyncio.sleep(1.2)
        flex_min_v = [flex_channels[0].voltage, flex_channels[1].voltage]

        for step in range(0, 150, 10):
            touches = read_touch_and_update_leds()
            apply_servo_angles([step] * 5, touches)
            await asyncio.sleep(0.1)

        flex_max_v = [flex_channels[0].voltage, flex_channels[1].voltage]
        await asyncio.sleep(0.5)

        apply_servo_angles([0, 0, 0, 0, 0], read_touch_and_update_leds())
        print(f"Calibration complete. Min V: {flex_min_v}, Max V: {flex_max_v}")
    finally:
        calibrating = False


async def telemetry_loop(websocket):
    """Stream ADS1115 flex + GPIO touch states at 20 Hz even when no hands are in frame."""
    while True:
        touches = read_touch_and_update_leds()
        telemetry = {
            "type": "telemetry",
            "flex": read_flex_angles(),
            "touch": touches,
        }
        await websocket.send(json.dumps(telemetry))
        await asyncio.sleep(0.05)


# ================= WEBSOCKET SERVER =================
async def handler(websocket):
    print("Browser controller connected.")
    telem_task = asyncio.create_task(telemetry_loop(websocket))
    try:
        async for message in websocket:
            if calibrating:
                continue
            data = json.loads(message)
            msg_type = data.get("type")
            touches = read_touch_and_update_leds()

            if msg_type == "live" and isinstance(data.get("angles"), list) and len(data["angles"]) == 5:
                apply_servo_angles(data["angles"], touches)

            elif msg_type == "cmd":
                cmd = data.get("cmd")
                if cmd == "OPEN":
                    apply_servo_angles([0, 0, 0, 0, 0], touches)
                elif cmd == "FIST":
                    apply_servo_angles([140, 160, 160, 160, 160], touches, max_step=FIST_STEP_DEG)
                elif cmd == "CAL_SEQ":
                    asyncio.create_task(run_calibration())
                elif isinstance(data.get("angles"), list) and len(data["angles"]) == 5:
                    apply_servo_angles(data["angles"], touches)

    except websockets.exceptions.ConnectionClosed:
        print("Browser controller disconnected.")
    finally:
        telem_task.cancel()
        apply_servo_angles([0, 0, 0, 0, 0], [0, 0, 0, 0])


async def main():
    apply_servo_angles([0, 0, 0, 0, 0], [0, 0, 0, 0])
    print("Rehab Orthosis WebSocket Server running on ws://0.0.0.0:8765")
    async with websockets.serve(handler, "0.0.0.0", 8765):
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        for s in touch_sensors:
            s.close()
        for led in leds:
            led.close()
        pca.deinit()
