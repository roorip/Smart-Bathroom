import RPi.GPIO as GPIO
from RPLCD.i2c import CharLCD
import time
import datetime
import smbus2
import spidev  # MCP3202

GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

# ==========================================================
# 0. GLOBAL STATE
# ==========================================================
current_mode = "IDLE"      # "IDLE", "MANUAL", "TIMER", "AUTO"
fan_state = False

last_temp = 0.0
last_humi = 0.0
last_dist = 0.0
last_light = 0

logs = []

timer_start_h = None
timer_start_m = None
timer_end_h = None
timer_end_m = None


def add_log(msg: str):
    global logs
    stamp = time.strftime("%H:%M:%S")
    logs.insert(0, f"[{stamp}] {msg}")
    if len(logs) > 60:
        logs.pop()


def set_mode(new_mode: str, source: str = "system"):
    global current_mode
    if current_mode != new_mode:
        current_mode = new_mode
        add_log(f"Mode → {new_mode} ({source})")


def set_timer_range(sh: int, sm: int, eh: int, em: int, source: str = "system"):
    global timer_start_h, timer_start_m, timer_end_h, timer_end_m
    timer_start_h = int(sh) % 24
    timer_start_m = int(sm) % 60
    timer_end_h = int(eh) % 24
    timer_end_m = int(em) % 60
    add_log(
        f"Timer set({source}): {timer_start_h:02d}:{timer_start_m:02d}~"
        f"{timer_end_h:02d}:{timer_end_m:02d}"
    )

# ==========================================================
# 1. GPIO – 조이스틱 & FAN 스위치
# ==========================================================
UP = 17
DOWN = 18
LEFT = 22
RIGHT = 5
MID = 15
SETBTN = 14
FAN_BUTTON = 6

for p in [UP, DOWN, LEFT, RIGHT, MID, SETBTN, FAN_BUTTON]:
    GPIO.setup(p, GPIO.IN, pull_up_down=GPIO.PUD_UP)

# ==========================================================
# 2. L298N 환풍기 모터
# ==========================================================
ENA = 13
IN1 = 19
IN2 = 26

GPIO.setup(ENA, GPIO.OUT)
GPIO.setup(IN1, GPIO.OUT)
GPIO.setup(IN2, GPIO.OUT)

fan_pwm = GPIO.PWM(ENA, 1000)
fan_pwm.start(0)


def fan_on(speed: int = 100):
    global fan_state
    GPIO.output(IN1, GPIO.HIGH)
    GPIO.output(IN2, GPIO.LOW)
    fan_pwm.ChangeDutyCycle(speed)
    if not fan_state:
        fan_state = True
        add_log(f"Fan ON ({speed}%)")


def fan_off():
    global fan_state
    fan_pwm.ChangeDutyCycle(0)
    GPIO.output(IN1, GPIO.LOW)
    GPIO.output(IN2, GPIO.LOW)
    if fan_state:
        fan_state = False
        add_log("Fan OFF")


# ==========================================================
# 3. 모드 LED (R/Y/G)
# ==========================================================
LED_MANUAL = 16
LED_TIMER = 20
LED_AUTO = 21

for x in [LED_MANUAL, LED_TIMER, LED_AUTO]:
    GPIO.setup(x, GPIO.OUT)


def set_mode_led(m, t, a):
    GPIO.output(LED_MANUAL, m)
    GPIO.output(LED_TIMER, t)
    GPIO.output(LED_AUTO, a)


# ==========================================================
# 4. LCD (I2C)
# ==========================================================
lcd = CharLCD(
    i2c_expander="PCF8574",
    address=0x27,
    port=1,
    cols=16,
    rows=2,
    charmap="A02",
)


def lcd_show(line1: str, line2: str = ""):
    lcd.clear()
    lcd.write_string(line1[:16])
    lcd.cursor_pos = (1, 0)
    lcd.write_string(line2[:16])


# ==========================================================
# 5. 디바운스
# ==========================================================
def is_pressed(pin: int) -> bool:
    if GPIO.input(pin) == GPIO.LOW:
        time.sleep(0.03)
        if GPIO.input(pin) == GPIO.LOW:
            while GPIO.input(pin) == GPIO.LOW:
                time.sleep(0.02)
            return True
    return False


# ==========================================================
# 6. HTU21D 온습도 센서
# ==========================================================
bus = smbus2.SMBus(1)
HTU_ADDR = 0x40
CMD_TEMP = 0xE3
CMD_HUMI = 0xE5


def read_temp_humi():
    global last_temp, last_humi
    try:
        t = bus.read_i2c_block_data(HTU_ADDR, CMD_TEMP, 3)
        rawt = ((t[0] << 8) | t[1]) & 0xFFFC
        last_temp = -46.85 + (175.72 * rawt / 65536.0)

        h = bus.read_i2c_block_data(HTU_ADDR, CMD_HUMI, 3)
        rawh = ((h[0] << 8) | h[1]) & 0xFFFC
        last_humi = -6 + (125.0 * rawh / 65536.0)
    except Exception:
        pass
    return last_temp, last_humi


# ==========================================================
# 7. 초음파 센서 HC-SR04
# ==========================================================
TRIG = 24
ECHO = 23

GPIO.setup(TRIG, GPIO.OUT)
GPIO.setup(ECHO, GPIO.IN)


def read_distance_cm():
    global last_dist
    try:
        GPIO.output(TRIG, False)
        time.sleep(0.0002)

        GPIO.output(TRIG, True)
        time.sleep(0.00001)
        GPIO.output(TRIG, False)

        start = time.time()
        timeout = start + 0.03
        while GPIO.input(ECHO) == 0:
            start = time.time()
            if start > timeout:
                last_dist = 999
                return last_dist

        end = time.time()
        timeout = end + 0.03
        while GPIO.input(ECHO) == 1:
            end = time.time()
            if end > timeout:
                last_dist = 999
                return last_dist

        last_dist = round((end - start) * 17150, 1)
    except Exception:
        pass
    return last_dist


# ==========================================================
# 8. MCP3202 조도센서 (SPI)
# ==========================================================
spi = spidev.SpiDev()
spi.open(0, 0)  # SPI0, CE0
spi.max_speed_hz = 1350000
last_light = 0


def _read_adc(channel: int) -> int:
    if channel < 0 or channel > 1:
        return 0
    adc = spi.xfer2([1, (8 + channel) << 4, 0])
    value = ((adc[1] & 3) << 8) + adc[2]
    return value


def read_light():
    global last_light
    try:
        last_light = _read_adc(0)  # CH0
    except Exception:
        pass
    return last_light


# ==========================================================
# 9. 조이스틱으로 시간 선택 (TIMER)
# ==========================================================
def select_time(title: str, init_h: int = 9, init_m: int = 0):
    h = init_h % 24
    m = init_m % 60
    part = 0  # 0: 시, 1: 분

    while True:
        if part == 0:
            line2 = f"[{h:02d}]:{m:02d} MID→MIN"
        else:
            line2 = f" {h:02d}:[{m:02d}] MID→H"

        lcd_show(title, line2)

        if is_pressed(UP):
            if part == 0:
                h = (h + 1) % 24
            else:
                m = (m + 1) % 60

        if is_pressed(DOWN):
            if part == 0:
                h = (h - 1) % 24
            else:
                m = (m - 1) % 60

        if is_pressed(MID):
            part = 1 - part

        if is_pressed(SETBTN):
            lcd_show(title, f"OK {h:02d}:{m:02d}")
            time.sleep(0.7)
            return h, m

        time.sleep(0.05)


def joystick_set_timer_range():
    sh, sm = select_time("Set START", 9, 0)
    eh, em = select_time("Set END", (sh + 1) % 24, sm)
    set_timer_range(sh, sm, eh, em, source="joystick")


# ==========================================================
# 10. IDLE 모드 – 센서 표시 + 모드 선택
# ==========================================================
def idle_mode():
    set_mode("IDLE")
    set_mode_led(False, False, False)

    options = ["AUTO", "MANUAL", "TIMER"]
    idx = 0
    last_upd = 0

    while current_mode == "IDLE":
        now = time.time()
        if now - last_upd >= 0.5:
            read_temp_humi()
            read_distance_cm()
            read_light()
            lcd_show(
                f"H{int(last_humi):2d} D{int(last_dist):2d} L{last_light:4d}",
                f"{options[idx]} MODE"
            )
            last_upd = now

        if is_pressed(UP):
            idx = (idx - 1) % 3
        if is_pressed(DOWN):
            idx = (idx + 1) % 3

        if is_pressed(SETBTN):
            set_mode(options[idx], "joystick")
            return

        time.sleep(0.05)


# ==========================================================
# 11. MANUAL 모드 – 수동 팬 조작 강화
# ==========================================================
def manual_mode():
    set_mode("MANUAL")
    set_mode_led(True, False, False)

    while current_mode == "MANUAL":
        read_temp_humi()
        read_distance_cm()
        read_light()

        lcd_show(
            f"MAN H{int(last_humi):2d} L{last_light:4d}",
            "Fan ON" if fan_state else "Fan OFF"
        )

        # FAN 버튼
        if is_pressed(FAN_BUTTON):
            if fan_state:
                add_log("Manual FAN_BUTTON -> OFF")
                fan_off()
            else:
                add_log("Manual FAN_BUTTON -> ON")
                fan_on()

        # 조이스틱 UP
        if is_pressed(UP):
            if fan_state:
                add_log("Manual JOY_UP -> OFF")
                fan_off()
            else:
                add_log("Manual JOY_UP -> ON")
                fan_on()

        # SET → IDLE 복귀
        if is_pressed(SETBTN):
            fan_off()
            set_mode("IDLE", "joystick")
            set_mode_led(False, False, False)
            return

        time.sleep(0.2)


# ==========================================================
# 12. TIMER 모드
# ==========================================================
def timer_mode():
    set_mode("TIMER")
    set_mode_led(False, True, False)

    global timer_start_h, timer_start_m, timer_end_h, timer_end_m
    if timer_start_h is None:
        joystick_set_timer_range()

    while current_mode == "TIMER":
        read_temp_humi()
        read_distance_cm()
        read_light()

        if is_pressed(MID):
            joystick_set_timer_range()

        if timer_start_h is not None:
            now = datetime.datetime.now()
            now_total = now.hour * 60 + now.minute
            start_total = timer_start_h * 60 + timer_start_m
            end_total = timer_end_h * 60 + timer_end_m

            if start_total < end_total:
                active = (start_total <= now_total < end_total)
            else:
                active = (now_total >= start_total) or (now_total < end_total)

            if active:
                fan_on()
                lcd_show(
                    f"T ON {now.hour:02d}:{now.minute:02d}",
                    f"{timer_start_h:02d}:{timer_start_m:02d}-{timer_end_h:02d}:{timer_end_m:02d}"
                )
            else:
                fan_off()
                lcd_show(
                    f"T OFF {now.hour:02d}:{now.minute:02d}",
                    f"{timer_start_h:02d}:{timer_start_m:02d}-{timer_end_h:02d}:{timer_end_m:02d}"
                )
        else:
            lcd_show("TIMER MODE", "시간 미설정")

        if is_pressed(SETBTN):
            fan_off()
            set_mode("IDLE", "joystick")
            set_mode_led(False, False, False)
            return

        time.sleep(0.2)


# ==========================================================
# 13. AUTO 모드 – 습도 + 인체 감지
# ==========================================================
def auto_mode():
    set_mode("AUTO")
    set_mode_led(False, False, True)
    fan_off()

    lcd_show("AUTO MODE", "Init...")
    time.sleep(1)

    occupied = False
    occ = 0
    empty = 0

    while current_mode == "AUTO":
        temp, humi = read_temp_humi()
        dist = read_distance_cm()
        read_light()

        # 사람 감지
        if dist < 15:
            occ += 1
            empty = 0
        elif dist > 25:
            empty += 1
            occ = 0

        if occ >= 2:
            occupied = True
        if empty >= 2:
            occupied = False

        humid_ok = humi >= 70
        dry_ok = humi <= 60

        if fan_state:
            if occupied or dry_ok:
                fan_off()
        else:
            if humid_ok and not occupied:
                fan_on()

        lcd_show(
            f"A H{int(humi):2d} D{int(dist):2d}",
            f"{'OCC' if occupied else 'EMPTY'} Fan {'ON' if fan_state else 'OFF'}"
        )

        if is_pressed(SETBTN):
            fan_off()
            set_mode("IDLE", "joystick")
            set_mode_led(False, False, False)
            return

        time.sleep(0.2)


# ==========================================================
# 14. 웹에서 읽어갈 상태
# ==========================================================
def get_status():
    if timer_start_h is None:
        t = "미설정"
    else:
        t = f"{timer_start_h:02d}:{timer_start_m:02d}~{timer_end_h:02d}:{timer_end_m:02d}"

    return {
        "mode": current_mode,
        "fan": fan_state,
        "temp": round(last_temp, 1),
        "humi": round(last_humi, 1),
        "dist": round(last_dist, 1),
        "light": int(last_light),
        "timer_range": t,
        "logs": logs,
    }


# ==========================================================
# 15. 메인 컨트롤 루프 (웹 서버에서 스레드로 호출)
# ==========================================================
def run_controller():
    try:
        while True:
            if current_mode == "IDLE":
                idle_mode()
            elif current_mode == "MANUAL":
                manual_mode()
            elif current_mode == "TIMER":
                timer_mode()
            elif current_mode == "AUTO":
                auto_mode()
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        fan_off()
        set_mode_led(False, False, False)
        lcd.clear()
        GPIO.cleanup()


# 단독 실행 테스트용 (보통은 web_server.py에서만 호출)
if __name__ == "__main__":
    try:
        run_controller()
    except KeyboardInterrupt:
        pass
