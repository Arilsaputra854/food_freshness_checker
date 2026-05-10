import cv2
import os
import sys
import serial
import serial.tools.list_ports
import time
import json
import threading
import google.generativeai as genai
import numpy as np
from PIL import Image
from ultralytics import YOLO
from flask import Flask, Response, jsonify, request
import certifi

# Fix SSL for PyInstaller
os.environ['SSL_CERT_FILE'] = certifi.where()
os.environ['REQUESTS_CA_BUNDLE'] = certifi.where()

# ==========================================
# KONFIGURASI & HELPER EXE
# ==========================================
def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# Variable Global Konfigurasi (Bisa diupdate via UI)
GOOGLE_API_KEY = "AIzaSyBTjOCBMl_e6GWSeJ8hB0__S5T_puFinoo" 
model_gemini = None # Akan diisi objek model setelah konfigurasi
ser = None 
ARDUINO_PORT = "AUTO" 

def configure_gemini(api_key):
    global GOOGLE_API_KEY, model_gemini
    try:
        GOOGLE_API_KEY = api_key
        genai.configure(api_key=GOOGLE_API_KEY)
        model_gemini = genai.GenerativeModel('gemini-3.1-flash-lite')
        print("Gemini AI berhasil dikonfigurasi.")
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

YOLO_MODEL_PATH = "yolov8s-worldv2.pt" # Menggunakan YOLO-World untuk deteksi tanpa training

# Setup YOLO
print("Memuat model YOLO-World...")
model_yolo = YOLO(YOLO_MODEL_PATH)

# Set target deteksi secara dinamis (Zero-Shot)
try:
    model_yolo.set_classes(["stainless steel tray"])
    print("YOLO-World siap: Target deteksi 'stainless steel tray'")
except Exception as e:
    print(f"Catatan: Gunakan pip install ultralytics --upgrade jika set_classes error. Error: {e}")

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
    
    # 1. Gas Score
    if gas < 1200:
        breakdown["gas"] = 0
    elif 1200 <= gas <= 2000:
        breakdown["gas"] = 1
    else: # > 2000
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

    if not model_gemini:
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
      "penjelasan": "jelaskan apa yang kamu lihat"
    }
    """

    try:
        response = model_gemini.generate_content([prompt, img])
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
# VIDEO STREAM GENERATOR
# ==========================================
# Variabel Logika Trigger
food_present_start_time = None
analysis_done_for_this_object = False
yolo_status = "idle"
camera_index = 0

def generate_frames():
    global food_present_start_time, analysis_done_for_this_object, is_processing_api, ai_analysis_result, yolo_status, camera_index, system_state, last_snapshot_bytes
    cap = cv2.VideoCapture(camera_index)
    current_idx = camera_index
    
    while True:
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
            cv2.putText(frame, f"Kamera {camera_index} tidak ditemukan", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            time.sleep(0.5)
            if current_idx == camera_index:
                cap.release()
                cap = cv2.VideoCapture(camera_index)
            results = []
            annotated_frame = frame.copy()
            food_detected_now = False
        else:
            # 1. Jalankan YOLO Lokal (Mencari Tray)
            results = model_yolo(frame, verbose=False, conf=0.45) 
            annotated_frame = frame.copy()
            food_detected_now = False
        
        for r in results:
            boxes = r.boxes
            if len(boxes) > 0:
                food_detected_now = True
                for box in boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    # Gambar kotak Cyan untuk Tray
                    cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (255, 255, 0), 2)
                    cv2.putText(annotated_frame, "TRAY DETECTED", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

        # 2. Logika Trigger (Hanya jika IDLE)
        if system_state == "IDLE":
            if food_detected_now:
                yolo_status = "detected"
                if food_present_start_time is None:
                    food_present_start_time = time.time()
                    
                elif time.time() - food_present_start_time > 3 and not analysis_done_for_this_object and not is_processing_api:
                    filename = "snapshot_food.jpg"
                    try:
                        cv2.imwrite(filename, frame)
                        print(f"Snapshot berhasil disimpan ke {os.path.abspath(filename)}")
                    except Exception as e:
                        print(f"GAGAL simpan snapshot: {e}")
                        ai_analysis_result = {"status": "error", "penjelasan": f"Gagal simpan snapshot: {e}"}
                        continue
                    
                    # Simpan snapshot untuk mode PAUSED
                    ret_snap, buffer_snap = cv2.imencode('.jpg', annotated_frame)
                    if ret_snap:
                        last_snapshot_bytes = buffer_snap.tobytes()
                        
                    api_thread = threading.Thread(target=analyze_food_with_gemini, args=(filename,))
                    api_thread.start()
                    analysis_done_for_this_object = True
            else:
                yolo_status = "idle"
                food_present_start_time = None
                analysis_done_for_this_object = False
                if not is_processing_api:
                    ai_analysis_result = None

        # Encode frame jadi JPEG
        ret, buffer = cv2.imencode('.jpg', annotated_frame)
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

@app.route('/api/data')
def get_data():
    current_port = ser.port if (ser and ser.is_open) else "Disconnected"
    return jsonify({
        "sensor": last_sensor_data,
        "ai": ai_analysis_result,
        "is_processing_api": is_processing_api,
        "yolo_status": yolo_status,
        "system_state": system_state,
        "arduino_port": current_port
    })

@app.route('/api/resume')
def resume_system():
    global system_state, ai_analysis_result, food_present_start_time, analysis_done_for_this_object
    system_state = "IDLE"
    ai_analysis_result = None
    food_present_start_time = None
    analysis_done_for_this_object = False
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
    success = configure_gemini(api_key)
    return jsonify({"status": "success" if success else "error"})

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