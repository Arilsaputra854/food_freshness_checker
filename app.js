// Real-time Dashboard integration with Flask Backend
document.addEventListener('DOMContentLoaded', () => {
    
    // DOM Elements
    const tempValue = document.getElementById('temp-value');
    const tempStatus = document.getElementById('temp-status');
    const gasValue = document.getElementById('gas-value');
    const gasStatus = document.getElementById('gas-status');
    
    const statusCard = document.getElementById('main-status-card');
    const statusIcon = document.getElementById('status-icon');
    const statusHeading = document.getElementById('status-heading');
    const statusSubheading = document.getElementById('status-subheading');
    
    const foreignObjectValue = document.getElementById('foreign-object-value');
    const explanationText = document.getElementById('explanation-text');

    const btnResume = document.getElementById('btn-resume');
    const btnLive = document.getElementById('btn-live');

    // Fetch data from Flask API
    async function updateDashboardData() {
        try {
            const response = await fetch('/api/data');
            const data = await response.json();
            
            // Handle Arduino Port Info
            const portInfo = document.getElementById('arduino-port-info');
            if (portInfo && data.arduino_port) {
                portInfo.textContent = `Arduino Serial: ${data.arduino_port} @ 9600 baud`;
            }

            // Handle Resume Button Visibility
            if (data.system_state === "PAUSED") {
                btnResume.style.display = 'block';
                btnLive.textContent = "Berhenti";
                btnLive.classList.remove('active');
            } else {
                btnResume.style.display = 'none';
                btnLive.textContent = "Langsung";
                btnLive.classList.add('active');
            }

            // 1. Update Sensor Data
            if (data.sensor) {
                const temp = data.sensor.temp.toFixed(1);
                const gas = data.sensor.gas;
                
                tempValue.textContent = temp;
                gasValue.textContent = gas;
                
                if (temp > 35) {
                    tempStatus.textContent = "Hangat";
                    tempStatus.style.color = "var(--status-warning)";
                } else if (temp < 0) {
                    tempStatus.textContent = "Beku";
                    tempStatus.style.color = "var(--status-safe)";
                } else {
                    tempStatus.textContent = "Normal";
                    tempStatus.style.color = "var(--status-safe)";
                }
                
                if (gas > 450) {
                    gasStatus.textContent = "Tinggi";
                    gasStatus.style.color = "var(--status-danger)";
                } else {
                    gasStatus.textContent = "Segar";
                    gasStatus.style.color = "var(--status-safe)";
                }
            }

            // 2. Update AI & YOLO Status
            if (data.is_processing_api) {
                // Phase 1: Analyzing with Gemini
                statusCard.className = 'card status-card analyzing';
                statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>';
                statusHeading.textContent = "Menganalisis...";
                statusSubheading.textContent = "Mengirim ke Gemini Vision API";
                explanationText.textContent = "Memproses gambar di cloud...";
                foreignObjectValue.textContent = "--";
                foreignObjectValue.style.color = "inherit";
            } else if (data.ai && data.ai.final_status) {
                // Update Score Display
                const scoreEl = document.getElementById('decision-score');
                if (scoreEl) scoreEl.textContent = data.ai.score || 0;

                // Update Breakdown
                const breakdownRow = document.getElementById('breakdown-row');
                const breakdownEl = document.getElementById('score-breakdown');
                if (data.ai.score_breakdown && breakdownRow && breakdownEl) {
                    breakdownRow.style.display = 'flex';
                    const b = data.ai.score_breakdown;
                    breakdownEl.textContent = `Gas: +${b.gas} | Suhu: +${b.temp} | AI: +${b.visual}`;
                }

                // Result logic
                if (data.ai.final_status === "Aman") {
                    statusCard.className = 'card status-card safe';
                    statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>';
                    statusHeading.textContent = "AMAN";
                    statusSubheading.textContent = "Makanan Segar & Layak";
                    
                    foreignObjectValue.textContent = data.ai.ada_benda_asing ? (data.ai.benda_asing_detail || "Terdeteksi") : "Tidak Terdeteksi";
                    foreignObjectValue.style.color = "var(--status-safe)";
                } else if (data.ai.final_status === "Risiko") {
                    statusCard.className = 'card status-card warning';
                    statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>';
                    statusHeading.textContent = "RISIKO";
                    statusSubheading.textContent = "Perlu Perhatian Khusus";
                    
                    foreignObjectValue.textContent = data.ai.ada_benda_asing ? (data.ai.benda_asing_detail || "Terdeteksi") : "Tidak Terdeteksi";
                    foreignObjectValue.style.color = "var(--status-warning)";
                } else if (data.ai.final_status === "Bahaya") {
                    statusCard.className = 'card status-card danger';
                    statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>';
                    statusHeading.textContent = "BAHAYA";
                    statusSubheading.textContent = "Kontaminasi / Tidak Segar";
                    
                    foreignObjectValue.textContent = data.ai.ada_benda_asing ? (data.ai.benda_asing_detail || "Terdeteksi") : "Tidak Terdeteksi";
                    foreignObjectValue.style.color = "var(--status-danger)";
                }
                
                // FIXED: Update explanation text when analysis is successful
                explanationText.textContent = data.ai.penjelasan || "Analisis selesai.";
            } else {
                // Phase 0: Waiting or YOLO Detected
                statusCard.className = 'card status-card';
                if (data.yolo_status === "detected") {
                    statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
                    statusHeading.textContent = "Objek Terdeteksi";
                    statusSubheading.textContent = "Menahan posisi...";
                } else if (data.system_state === "IDLE") {
                    statusIcon.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>';
                    statusHeading.textContent = "Menunggu Objek";
                    statusSubheading.textContent = "Letakkan makanan di area kamera";
                }
                foreignObjectValue.textContent = "--";
                foreignObjectValue.style.color = "inherit";
                
                if (data.system_state === "PAUSED") {
                    explanationText.textContent = data.ai ? data.ai.penjelasan : "Analisis selesai.";
                } else {
                    explanationText.textContent = "Menunggu deteksi objek...";
                    const breakdownRow = document.getElementById('breakdown-row');
                    if (breakdownRow) breakdownRow.style.display = 'none';
                }
            }
        } catch (error) {
            console.error("Gagal mengambil data:", error);
        }
    }

    if (btnResume) {
        btnResume.addEventListener('click', async () => {
            try {
                await fetch('/api/resume');
                // Force immediate update
                updateDashboardData();
            } catch (err) {
                console.error("Failed to resume", err);
            }
        });
    }

    // Fetch data every 500ms for fast UI responsiveness
    setInterval(updateDashboardData, 500);

    const cameraSelect = document.getElementById('camera-select');
    if (cameraSelect) {
        cameraSelect.addEventListener('change', async (e) => {
            const index = e.target.value;
            try {
                await fetch(`/api/change_camera?index=${index}`);
            } catch (err) {
                console.error("Failed to change camera", err);
            }
        });
    }

    // 3. Dynamic Port Listing
    async function refreshPorts() {
        try {
            const response = await fetch('/api/list_ports');
            const data = await response.json();
            const arduinoSelect = document.getElementById('arduino-select');
            // Simpan value lama
            const currentVal = arduinoSelect.value;
            // Clear but keep AUTO
            arduinoSelect.innerHTML = '<option value="AUTO">Auto Detect</option>';
            data.ports.forEach(port => {
                const opt = document.createElement('option');
                opt.value = port;
                opt.textContent = port;
                arduinoSelect.appendChild(opt);
            });
            arduinoSelect.value = currentVal;
        } catch (err) {
            console.error("Failed to list ports", err);
        }
    }

    refreshPorts();

    const arduinoSelect = document.getElementById('arduino-select');
    if (arduinoSelect) {
        arduinoSelect.addEventListener('change', async (e) => {
            const port = e.target.value;
            try {
                const response = await fetch(`/api/change_arduino?port=${port}`);
                const res = await response.json();
                if (res.status === "error") {
                    alert(`Gagal menyambung ke Arduino di ${port}. Pastikan port benar.`);
                }
            } catch (err) {
                console.error("Failed to change arduino port", err);
            }
        });
    }

    // 4. Settings Modal Logic
    const settingsModal = document.getElementById('settings-modal');
    const openSettingsBtn = document.getElementById('open-settings');
    const closeSettingsBtn = document.getElementById('close-settings');

    if (openSettingsBtn && settingsModal) {
        openSettingsBtn.addEventListener('click', () => {
            settingsModal.classList.add('active');
            refreshPorts(); // Refresh ports when opening settings
        });
    }

    if (closeSettingsBtn && settingsModal) {
        closeSettingsBtn.addEventListener('click', () => {
            settingsModal.classList.remove('active');
        });
    }

    // Close modal when clicking outside content
    window.addEventListener('click', (e) => {
        if (e.target === settingsModal) {
            settingsModal.classList.remove('active');
        }
    });

    // 5. API Key Handling
    const saveKeyBtn = document.getElementById('save-key');
    const geminiInput = document.getElementById('gemini-key');
    
    if (saveKeyBtn) {
        saveKeyBtn.addEventListener('click', async () => {
            const key = geminiInput.value;
            if (!key) return alert("Masukkan API Key!");
            
            saveKeyBtn.textContent = "Saving...";
            saveKeyBtn.disabled = true;

            try {
                const response = await fetch('/api/set_api_key', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ api_key: key })
                });
                const res = await response.json();
                if (res.status === "success") {
                    alert("API Key Berhasil Disimpan & Dikonfigurasi!");
                    geminiInput.value = ""; // Clear for security
                } else {
                    alert("Gagal konfigurasi API Key.");
                }
            } catch (err) {
                console.error("Error saving API key", err);
                alert("Error koneksi ke server.");
            } finally {
                saveKeyBtn.textContent = "Save";
                saveKeyBtn.disabled = false;
            }
        });
    }
});
