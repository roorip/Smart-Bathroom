from flask import Flask, render_template, redirect, url_for, request, jsonify
import threading
import app  # 같은 폴더의 app.py

app_web = Flask(__name__)

# -------------------------
# 1. 메인 페이지
# -------------------------
@app_web.route("/")
def index():
    status = app.get_status()
    return render_template("index.html", **status)

# -------------------------
# 2. 수동 팬 ON/OFF
# -------------------------
@app_web.route("/fan_on", methods=["POST"])
def fan_on_route():
    app.fan_on()
    app.add_log("Fan ON (from WEB)")
    return redirect(url_for("index"))


@app_web.route("/fan_off", methods=["POST"])
def fan_off_route():
    app.fan_off()
    app.add_log("Fan OFF (from WEB)")
    return redirect(url_for("index"))

# -------------------------
# 3. 모드 변경
# -------------------------
@app_web.route("/mode/auto", methods=["POST"])
def mode_auto():
    app.set_mode("AUTO", "web")
    return redirect(url_for("index"))


@app_web.route("/mode/manual", methods=["POST"])
def mode_manual():
    app.set_mode("MANUAL", "web")
    return redirect(url_for("index"))


@app_web.route("/mode/timer", methods=["POST"])
def mode_timer():
    app.set_mode("TIMER", "web")
    return redirect(url_for("index"))


@app_web.route("/mode/idle", methods=["POST"])
def mode_idle():
    app.set_mode("IDLE", "web")
    return redirect(url_for("index"))

# -------------------------
# 4. 타이머 설정 (웹 → app)
# -------------------------
@app_web.route("/timer_set", methods=["POST"])
def timer_set():
    try:
        sh = int(request.form.get("start_h", 0))
        sm = int(request.form.get("start_m", 0))
        eh = int(request.form.get("end_h", 0))
        em = int(request.form.get("end_m", 0))
    except ValueError:
        app.add_log("Timer set failed (invalid input)")
        return redirect(url_for("index"))

    app.set_timer_range(sh, sm, eh, em, source="web")
    return redirect(url_for("index"))

# -------------------------
# 5. 센서 상태 JSON (그래프/상태 갱신)
# -------------------------
@app_web.route("/status")
def status():
    return jsonify(app.get_status())

# -------------------------
# 6. 컨트롤러 + 웹 서버 실행
# -------------------------
def start_controller():
    app.run_controller()


if __name__ == "__main__":
    t = threading.Thread(target=start_controller, daemon=True)
    t.start()
    app_web.run(host="0.0.0.0", port=5000)
