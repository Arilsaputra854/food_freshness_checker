import cv2
import os
import sys
import serial
import serial.tools.list_ports
import time
import json
import threading
from google import genai
import numpy as np
from PIL import Image
from flask import Flask, Response, jsonify, request
import certifi

# Fix SSL for PyInstaller
os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()

# ==========================================
# KONFIGURASI & HELPER EXE
# ==========================================
def app_dir():
    """Folder tempat EXE/cwd berjalan — untuk .env & log.txt (tahan restart)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(".")

APP_DIR = app_dir()
ENV_PATH = os.path.join(APP_DIR, ".env")
LOG_PATH = os.path.join(APP_DIR, "log.txt")

# Alihkan semua print/log ke file (EXE berjalan windowed tanpa console)
try:
    _log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    _log_file.write(f"\n===== Food Freshness Checker started {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    sys.stdout = _log_file
    sys.stderr = _log_file
except Exception:
    pass

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def load_env_file():
    """Baca .env sederhana (tanpa dependensi tambahan)."""
    vals = {}
    try:
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"Gagal baca .env: {e}")
    return vals

def save_env_file():
    """Simpan konfigurasi saat ini ke .env agar tahan restart."""
    try:
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write(f"GOOGLE_API_KEY={GOOGLE_API_KEY}\n")
            f.write(f"GEMINI_MODEL_NAME={GEMINI_MODEL_NAME}\n")
            f.write(f"GAS_THRESHOLD_MIN={GAS_THRESHOLD_MIN}\n")
            f.write(f"GAS_THRESHOLD_MAX={GAS_THRESHOLD_MAX}\n")
        print(f"Konfigurasi disimpan ke {ENV_PATH}")
        return True
    except Exception as e:
        print(f"Gagal simpan .env: {e}")
        return False

# Variable Global Konfigurasi (Bisa diupdate via UI, tersimpan di .env)
GOOGLE_API_KEY = "AIzaSyBTjOCBMl_e6GWSeJ8hB0__S5T_puFinoo" 
GEMINI_MODEL_NAME = "gemini-2.0-flash"
gemini_client = None # Akan diisi objek Client setelah konfigurasi
ser = None 
ARDUINO_PORT = "AUTO" 

# Threshold gas manual (bisa diubah via UI Settings)
# Logika: gas < MIN => Segar (skor 0) | MIN <= gas <= MAX => Sedang (skor 1) | gas > MAX => Tinggi (skor 2)
# Default disesuaikan range analog MQ (0-1023): 450 & 800
GAS_THRESHOLD_MIN = 450
GAS_THRESHOLD_MAX = 800

# Muat konfigurasi tersimpan (.env) agar setting tahan restart
_saved = load_env_file()
if _saved.get("GOOGLE_API_KEY"):
    GOOGLE_API_KEY = _saved["GOOGLE_API_KEY"]
if _saved.get("GEMINI_MODEL_NAME"):
    GEMINI_MODEL_NAME = _saved["GEMINI_MODEL_NAME"]
try:
    if _saved.get("GAS_THRESHOLD_MIN") is not None:
        GAS_THRESHOLD_MIN = int(_saved["GAS_THRESHOLD_MIN"])
    if _saved.get("GAS_THRESHOLD_MAX") is not None:
        GAS_THRESHOLD_MAX = int(_saved["GAS_THRESHOLD_MAX"])
except ValueError:
    pass
if _saved:
    print(f"Konfigurasi dimuat dari {ENV_PATH}")

# Daftar fallback jika list_models API gagal / belum ada key
FALLBACK_GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]

def configure_gemini(api_key=None, model_name=None, persist=True):
    global GOOGLE_API_KEY, GEMINI_MODEL_NAME, gemini_client
    try:
        if api_key:
            GOOGLE_API_KEY = api_key
        if model_name:
            GEMINI_MODEL_NAME = model_name
        if not GOOGLE_API_KEY:
            print("Gemini API Key kosong.")
            return False
        gemini_client = genai.Client(api_key=GOOGLE_API_KEY)
        print(f"Gemini AI berhasil dikonfigurasi. Model: {GEMINI_MODEL_NAME}")
        if persist:
            save_env_file()
        return True
    except Exception as e:
        print(f"Gagal konfigurasi Gemini: {e}")
        return False

# Jalankan konfigurasi otomatis jika API Key sudah diisi di code
if GOOGLE_API_KEY:
    configure_gemini(GOOGLE_API_KEY)

# Setup Arduino (Fungsi untuk mempermudah koneksi dinamis)
def connect_arduino(port):
    global ser
    if ser and ser.is_open:
        ser.close()
    try:
        if port == "AUTO":
            # Cari port otomatis
            ports = list(serial.tools.list_ports.comports())
            for p in ports:
                # Cari keyword umum Arduino/Serial
                if "Arduino" in p.description or "CH340" in p.description or "USB Serial" in p.description:
                    port = p.device
                    break
            if port == "AUTO": # Jika masih AUTO, gagal
                return False

        ser = serial.Serial(port, 9600, timeout=1)
        print(f"Berhasil konek Arduino di {port}")
        return True
    except Exception as e:
        print(f"Gagal konek Arduino di {port}: {e}")
        ser = None
        return False

# Jalankan koneksi awal (Coba AUTO dulu)
connect_arduino("AUTO")

# Variabel Global untuk menampung data
last_sensor_data = {"temp": 0.0, "gas": 0, "updated": False}
ai_analysis_result = None
is_processing_api = False
system_state = "IDLE" # IDLE, ANALYZING, PAUSED
last_snapshot_bytes = None

# Flask Setup
app = Flask(__name__, static_folder=resource_path('.'), static_url_path='')

# ==========================================
# FUNGSI THREADING BACA ARDUINO
# ==========================================
def read_arduino_thread():
    global last_sensor_data
    while True:
        if ser and ser.in_waiting > 0:
            try:
                data = ser.readline().decode('utf-8').strip()
                # Format Arduino: T:35.5|G:420
                if "|" in data and "T:" in data:
                    parts = data.split('|')
                    last_sensor_data["temp"] = float(parts[0].split(':')[1])
                    last_sensor_data["gas"] = int(parts[1].split(':')[1])
                    last_sensor_data["updated"] = True
            except:
                pass
        time.sleep(0.1)

# (Thread start moved to main block)

# ==========================================
# FUNGSI HIT API GEMINI
# ==========================================
import pyttsx3

# ==========================================
# KONFIGURASI TTS (Offline)
# ==========================================
engine = pyttsx3.init()
voices = engine.getProperty('voices')
# Cari suara Indonesia (biasanya ID-ID)
for voice in voices:
    if "indonesia" in voice.name.lower() or "id_id" in voice.id.lower():
        engine.setProperty('voice', voice.id)
        break
engine.setProperty('rate', 160) # Kecepatan bicara

def speak_status(text):
    def run_speak():
        engine.say(text)
        engine.runAndWait()
    
    # Jalankan di thread supaya tidak memblokir server
    threading.Thread(target=run_speak, daemon=True).start()

# ==========================================
# FUNGSI HIT API GEMINI & SCORING
# ==========================================
def calculate_freshness_score(gas, temp, visual_status):
    breakdown = {"gas": 0, "temp": 0, "visual": 0}
    
    # 1. Gas Score (pakai threshold manual dari Settings)
    if gas < GAS_THRESHOLD_MIN:
        breakdown["gas"] = 0
    elif gas <= GAS_THRESHOLD_MAX:
        breakdown["gas"] = 1
    else: # > MAX
        breakdown["gas"] = 2
        
    # 2. Temperature Score
    if temp == -127.0 or temp == 0.0: # Sensor error or disconnected
        breakdown["temp"] = 1 # Warning score for invalid data
    elif temp > 60:
        breakdown["temp"] = 0
    elif 30 <= temp <= 60:
        breakdown["temp"] = 1
    else: # Termasuk < 30 (range 5-30 di gambar)
        breakdown["temp"] = 2
        
    # 3. Visual Score
    if visual_status == "bahaya":
        breakdown["visual"] = 1
    else:
        breakdown["visual"] = 0
        
    breakdown["total"] = breakdown["gas"] + breakdown["temp"] + breakdown["visual"]
    return breakdown

def analyze_food_with_gemini(image_path):
    global ai_analysis_result, is_processing_api, system_state
    is_processing_api = True
    system_state = "ANALYZING"
    ai_analysis_result = "...Sedang Menganalisis ke Cloud..."

    if not gemini_client:
        ai_analysis_result = {"status": "error", "penjelasan": "API Key Gemini belum disetting!"}
        is_processing_api = False
        return

    print("Mengirim gambar ke Gemini...")
    img = Image.open(image_path)

    prompt = """
    Analisis gambar makanan ini. 
    Tugas utama: Deteksi Benda Asing yang tidak wajar dan berbahaya.
    Juga deteksi kesegaran makanan secara visual (apakah warnanya normal atau mencurigakan/gelap/busuk).
    
    Berikan output HARUS dalam format JSON murni:
    {
      "status": "aman" atau "bahaya",
      "ada_benda_asing": true atau false,
      "benda_asing_detail": "sebutkan bendanya jika ada, jika tidak isi null",
      "jenis_makanan": "nama makanan yang terlihat (misal 'nasi goreng', 'apel'), jika tidak jelas isi null",
      "penjelasan": "jelaskan apa yang kamu lihat"
    }
    """

    try:
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL_NAME,
            contents=[prompt, img]
        )
        text_response = response.text.strip()
        cleaned_json = text_response.replace("```json", "").replace("```", "")
        ai_res = json.loads(cleaned_json)
        
        # Hitung skor berdasarkan data sensor terakhir + hasil visual AI
        gas = last_sensor_data["gas"]
        temp = last_sensor_data["temp"]
        visual_status = ai_res.get("status", "aman")
        
        score_data = calculate_freshness_score(gas, temp, visual_status)
        ai_res["score_breakdown"] = score_data
        total_score = score_data["total"]
        ai_res["score"] = total_score
        
        # Tentukan status akhir berdasarkan skor
        if total_score == 0:
            final_status = "Aman"
            speech_text = "Makanan aman untuk dikonsumsi."
        elif 1 <= total_score <= 3:
            final_status = "Risiko"
            speech_text = "Waspada, makanan memiliki risiko kesehatan."
        else:
            final_status = "Bahaya"
            speech_text = "Bahaya, jangan konsumsi makanan ini."
            
        ai_res["final_status"] = final_status
        ai_analysis_result = ai_res
        
        # Tambahkan catatan jika ada sensor error
        if temp == -127.0 or temp == 0.0:
             ai_res["penjelasan"] += " (Catatan: Sensor suhu terbaca tidak valid, pastikan kabel tersambung)."
        
        # Suarakan status
        speak_status(speech_text)
        
        system_state = "PAUSED"
        print(f"Analisis Selesai. Skor: {total_score}, Status: {final_status}")
    except Exception as e:
        print(f"Error API: {e}")
        ai_analysis_result = {
            "status": "error",
            "score": 0,
            "final_status": "Error",
            "penjelasan": f"Gagal menghubungi AI: {str(e)}"
        }
    
    is_processing_api = False

# ==========================================
# VIDEO STREAM (MANUAL)
# Analisis dipicu via tombol Capture -> POST /api/capture
# ==========================================
camera_index = 0
latest_frame = None
frame_lock = threading.Lock()

def generate_frames():
    global camera_index, system_state, last_snapshot_bytes, latest_frame
    cap = cv2.VideoCapture(camera_index)
    current_idx = camera_index

    while True:
        # Saat PAUSED: tampilkan snapshot beku hasil capture
        if system_state == "PAUSED" and last_snapshot_bytes:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + last_snapshot_bytes + b'\r\n')
            time.sleep(0.1)
            continue

        if current_idx != camera_index:
            cap.release()
            cap = cv2.VideoCapture(camera_index)
            current_idx = camera_index

        ret, frame = cap.read()
        if not ret:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, f"Kamera {camera_index} tidak tersedia", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            time.sleep(0.5)
            if current_idx == camera_index:
                cap.release()
                cap = cv2.VideoCapture(camera_index)

        # Simpan frame terakhir untuk kebutuhan tombol Capture
        with frame_lock:
            latest_frame = frame.copy()

        # Encode frame jadi JPEG
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue

        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

# ==========================================
# FLASK ROUTES
# ==========================================
@app.route('/')
def index():
    return app.send_static_file('index.html')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/snapshot')
def get_snapshot():
    """Gambar snapshot terakhir untuk panel 'Snapshot Terakhir'."""
    if last_snapshot_bytes:
        return Response(last_snapshot_bytes, mimetype='image/jpeg')
    return ("", 204)

@app.route('/api/data')
def get_data():
    current_port = ser.port if (ser and ser.is_open) else "Disconnected"
    return jsonify({
        "sensor": last_sensor_data,
        "ai": ai_analysis_result,
        "is_processing_api": is_processing_api,
        "system_state": system_state,
        "arduino_port": current_port,
        "config": {
            "gas_min": GAS_THRESHOLD_MIN,
            "gas_max": GAS_THRESHOLD_MAX,
            "model": GEMINI_MODEL_NAME,
            "api_key_configured": bool(GOOGLE_API_KEY and gemini_client)
        }
    })

@app.route('/api/resume')
def resume_system():
    global system_state, ai_analysis_result
    system_state = "IDLE"
    ai_analysis_result = None
    return jsonify({"status": "success"})

@app.route('/api/capture', methods=['POST'])
def capture_food():
    """Tombol Capture manual: snapshot frame terakhir & kirim ke Gemini."""
    global last_snapshot_bytes
    if is_processing_api or system_state == "ANALYZING":
        return jsonify({"status": "error", "message": "Masih menganalisis, tunggu selesai."}), 400
    with frame_lock:
        frame = latest_frame.copy() if latest_frame is not None else None
    if frame is None:
        return jsonify({"status": "error", "message": "Kamera belum siap."}), 400
    filename = "snapshot_food.jpg"
    try:
        cv2.imwrite(filename, frame)
        print(f"Snapshot manual disimpan ke {os.path.abspath(filename)}")
    except Exception as e:
        print(f"GAGAL simpan snapshot: {e}")
        return jsonify({"status": "error", "message": f"Gagal simpan snapshot: {e}"}), 500
    ret_snap, buffer_snap = cv2.imencode('.jpg', frame)
    if ret_snap:
        last_snapshot_bytes = buffer_snap.tobytes()
    threading.Thread(target=analyze_food_with_gemini, args=(filename,), daemon=True).start()
    return jsonify({"status": "success"})

@app.route('/api/change_camera')
def change_camera():
    global camera_index
    idx = request.args.get('index', default=0, type=int)
    camera_index = idx
    return jsonify({"status": "success", "camera_index": camera_index})

@app.route('/api/change_arduino')
def change_arduino():
    port = request.args.get('port', default="AUTO")
    success = connect_arduino(port)
    return jsonify({"status": "success" if success else "error", "port": port})

@app.route('/api/list_ports')
def list_ports():
    ports = [p.device for p in serial.tools.list_ports.comports()]
    return jsonify({"ports": ports})

@app.route('/api/set_api_key', methods=['POST'])
def set_api_key():
    data = request.json
    api_key = data.get('api_key', '')
    model_name = data.get('model', None)  # opsional: sekalian set model
    success = configure_gemini(api_key, model_name)
    return jsonify({"status": "success" if success else "error", "model": GEMINI_MODEL_NAME})

@app.route('/api/get_config')
def get_config():
    return jsonify({
        "gas_min": GAS_THRESHOLD_MIN,
        "gas_max": GAS_THRESHOLD_MAX,
        "model": GEMINI_MODEL_NAME,
        "api_key_configured": bool(GOOGLE_API_KEY and gemini_client)
    })

@app.route('/api/test_api', methods=['POST'])
def test_api():
    """Test koneksi API key (yang diketik / yang tersimpan) dengan 1 request teks kecil.
    Tidak mengubah konfigurasi yang sedang berjalan."""
    data = request.json or {}
    key = (data.get('api_key') or '').strip() or GOOGLE_API_KEY
    model = (data.get('model') or '').strip() or GEMINI_MODEL_NAME
    if not key:
        return jsonify({"status": "error", "message": "API key kosong."}), 400
    try:
        t0 = time.time()
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(
            model=model,
            contents="Balas hanya dengan kata: OK"
        )
        latency_ms = int((time.time() - t0) * 1000)
        reply = (resp.text or '').strip()
        print(f"Test API OK. Model: {model}, {latency_ms}ms, reply: {reply[:50]}")
        return jsonify({"status": "success", "model": model, "latency_ms": latency_ms, "reply": reply})
    except Exception as e:
        print(f"Test API gagal: {e}")
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/api/set_gas_threshold', methods=['POST'])
def set_gas_threshold():
    global GAS_THRESHOLD_MIN, GAS_THRESHOLD_MAX
    try:
        data = request.json or {}
        gas_min = int(data.get('gas_min', GAS_THRESHOLD_MIN))
        gas_max = int(data.get('gas_max', GAS_THRESHOLD_MAX))
        if gas_min < 0 or gas_max < 0:
            return jsonify({"status": "error", "message": "Threshold tidak boleh negatif"}), 400
        if gas_min >= gas_max:
            return jsonify({"status": "error", "message": "Min harus lebih kecil dari Max"}), 400
        GAS_THRESHOLD_MIN = gas_min
        GAS_THRESHOLD_MAX = gas_max
        print(f"Threshold gas diupdate: MIN={gas_min} MAX={gas_max}")
        save_env_file()
        return jsonify({"status": "success", "gas_min": gas_min, "gas_max": gas_max})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/api/set_model', methods=['POST'])
def set_model():
    data = request.json or {}
    model_name = (data.get('model', '') or '').strip()
    if not model_name:
        return jsonify({"status": "error", "message": "Nama model kosong"}), 400
    success = configure_gemini(None, model_name)
    return jsonify({"status": "success" if success else "error", "model": GEMINI_MODEL_NAME})

@app.route('/api/list_models')
def list_models():
    """Ambil daftar model Gemini yang tersedia untuk API key saat ini.
    Dipakai untuk mengisi picker model otomatis setelah user share/save API key."""
    try:
        if not GOOGLE_API_KEY:
            return jsonify({"status": "need_key", "models": FALLBACK_GEMINI_MODELS, "current": GEMINI_MODEL_NAME})
        client = gemini_client or genai.Client(api_key=GOOGLE_API_KEY)
        models = []
        for m in client.models.list():
            try:
                actions = list(getattr(m, 'supported_actions', None) or []) or \
                          list(getattr(m, 'supported_generation_methods', None) or [])
                name = getattr(m, 'name', '') or ''
                if name.startswith('models/'):
                    name = name.replace('models/', '')
                # Jika info actions tidak ada, terima semua model gemini (defensive)
                if not actions or 'generateContent' in actions:
                    models.append(name)
            except Exception:
                continue
        # Filter hanya yang relevan (gemini) & urutkan, pastikan model aktif ikut
        models = sorted(set([x for x in models if 'gemini' in x.lower()]))
        if GEMINI_MODEL_NAME not in models:
            models.append(GEMINI_MODEL_NAME)
        if not models:
            models = list(FALLBACK_GEMINI_MODELS)
        return jsonify({"status": "success", "models": models, "current": GEMINI_MODEL_NAME})
    except Exception as e:
        print(f"Gagal list models: {e}")
        models = list(FALLBACK_GEMINI_MODELS)
        if GEMINI_MODEL_NAME not in models:
            models.insert(0, GEMINI_MODEL_NAME)
        return jsonify({"status": "fallback", "models": models, "current": GEMINI_MODEL_NAME, "error": str(e)})

import webview

def run_flask():
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)

if __name__ == "__main__":
    # Start Arduino thread
    threading.Thread(target=read_arduino_thread, daemon=True).start()
    
    # Start Flask in a background thread
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    # Create and start the webview window
    print("Membuka Jendela Aplikasi...")
    webview.create_window(
        'Food Freshness Checker', 
        'http://127.0.0.1:5000',
        width=1280,
        height=800,
        min_size=(1024, 768)
    )
    webview.start()