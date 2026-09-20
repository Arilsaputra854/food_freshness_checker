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

    const skorValue = document.getElementById('skor-value');
    const rincianValue = document.getElementById('rincian-value');
    const bendaAsingValue = document.getElementById('benda-asing-value');
    const jenisValue = document.getElementById('jenis-value');
    const penjelasanText = document.getElementById('penjelasan-text');

    const snapshotImg = document.getElementById('snapshot-img');
    const snapshotPlaceholder = document.getElementById('snapshot-placeholder');

    const btnAnalisa = document.getElementById('btn-analisa');
    let prevState = null;

    function resetReport() {
        skorValue.textContent = '–';
        rincianValue.textContent = '–';
        bendaAsingValue.textContent = '–';
        bendaAsingValue.style.color = 'inherit';
        jenisValue.textContent = '–';
    }

    function refreshSnapshot() {
        if (!snapshotImg) return;
        snapshotImg.src = '/api/snapshot?t=' + Date.now();
        snapshotImg.style.display = 'block';
        if (snapshotPlaceholder) snapshotPlaceholder.style.display = 'none';
    }

    // Fetch data from Flask API
    async function updateDashboardData() {
        try {
            const response = await fetch('/api/data');
            const data = await response.json();

            // Handle Arduino Info
            const portInfo = document.getElementById('arduino-port-info');
            if (portInfo) {
                if (data.arduino_port && data.arduino_port !== 'Disconnected') {
                    portInfo.textContent = `Arduino: ${data.arduino_port} @ 9600 baud`;
                } else {
                    portInfo.textContent = 'Arduino: Tidak terhubung';
                }
            }

            // Handle Analisa Button state (single-button flow)
            if (btnAnalisa) {
                if (data.system_state === 'PAUSED') {
                    btnAnalisa.textContent = '🔄  Analisis Berikutnya';
                    btnAnalisa.classList.add('resume');
                    btnAnalisa.disabled = false;
                } else if (data.is_processing_api || data.system_state === 'ANALYZING') {
                    btnAnalisa.textContent = '⏳  Menganalisis...';
                    btnAnalisa.classList.remove('resume');
                    btnAnalisa.disabled = true;
                } else {
                    btnAnalisa.innerHTML = '📷&nbsp;&nbsp;Analisa Sekarang';
                    btnAnalisa.classList.remove('resume');
                    btnAnalisa.disabled = false;
                }
            }

            // 1. Update Sensor Data
            if (data.sensor) {
                const temp = data.sensor.temp.toFixed(1);
                const gas = data.sensor.gas;

                tempValue.textContent = temp;
                gasValue.textContent = gas;

                if (temp > 35) {
                    tempStatus.textContent = 'Hangat';
                    tempStatus.style.color = 'var(--status-warning)';
                } else if (temp < 0) {
                    tempStatus.textContent = 'Beku';
                    tempStatus.style.color = 'var(--status-safe)';
                } else {
                    tempStatus.textContent = 'Normal';
                    tempStatus.style.color = 'var(--status-safe)';
                }

                // Threshold gas dinamis dari Settings (fallback ke default backend)
                const gasMin = (data.config && data.config.gas_min != null) ? data.config.gas_min : 450;
                const gasMax = (data.config && data.config.gas_max != null) ? data.config.gas_max : 800;
                if (gas > gasMax) {
                    gasStatus.textContent = 'Tinggi';
                    gasStatus.style.color = 'var(--status-danger)';
                } else if (gas >= gasMin) {
                    gasStatus.textContent = 'Sedang';
                    gasStatus.style.color = 'var(--status-warning)';
                } else {
                    gasStatus.textContent = 'Segar';
                    gasStatus.style.color = 'var(--status-safe)';
                }
            }

            // 2. Update AI Status
            if (data.is_processing_api) {
                statusCard.className = 'card status-card analyzing';
                statusIcon.textContent = '⏳';
                statusHeading.textContent = 'Menganalisis...';
                statusSubheading.textContent = 'Mengirim ke Gemini Vision API';
                penjelasanText.textContent = 'Memproses gambar di cloud...';
                resetReport();
            } else if (data.ai && data.ai.final_status) {
                skorValue.textContent = data.ai.score != null ? data.ai.score : '–';

                if (data.ai.score_breakdown) {
                    const b = data.ai.score_breakdown;
                    rincianValue.textContent = `Gas: +${b.gas} | Suhu: +${b.temp} | AI: +${b.visual}`;
                } else {
                    rincianValue.textContent = '–';
                }

                const asing = data.ai.ada_benda_asing
                    ? (data.ai.benda_asing_detail || 'Terdeteksi')
                    : 'Tidak Terdeteksi';
                bendaAsingValue.textContent = asing;
                jenisValue.textContent = data.ai.jenis_makanan || '–';

                if (data.ai.final_status === 'Aman') {
                    statusCard.className = 'card status-card safe';
                    statusIcon.textContent = '✅';
                    statusHeading.textContent = 'AMAN';
                    statusSubheading.textContent = 'Makanan Segar & Layak';
                    bendaAsingValue.style.color = 'var(--status-safe)';
                } else if (data.ai.final_status === 'Risiko') {
                    statusCard.className = 'card status-card warning';
                    statusIcon.textContent = '⚠️';
                    statusHeading.textContent = 'RISIKO';
                    statusSubheading.textContent = 'Perlu Perhatian Khusus';
                    bendaAsingValue.style.color = 'var(--status-warning)';
                } else if (data.ai.final_status === 'Bahaya') {
                    statusCard.className = 'card status-card danger';
                    statusIcon.textContent = '⛔';
                    statusHeading.textContent = 'BAHAYA';
                    statusSubheading.textContent = 'Kontaminasi / Tidak Segar';
                    bendaAsingValue.style.color = 'var(--status-danger)';
                }

                penjelasanText.textContent = data.ai.penjelasan || 'Analisis selesai.';

                // Baru masuk PAUSED -> tampilkan snapshot terakhir
                if (data.system_state === 'PAUSED' && prevState !== 'PAUSED') {
                    refreshSnapshot();
                }
            } else {
                // Phase 0: Siap
                statusCard.className = 'card status-card';
                if (data.system_state === 'IDLE') {
                    statusIcon.textContent = '📷';
                    statusHeading.textContent = 'Siap';
                    statusSubheading.textContent = 'Klik tombol Analisa untuk memulai';
                    penjelasanText.textContent = '';
                    resetReport();
                } else if (data.system_state === 'PAUSED') {
                    penjelasanText.textContent = data.ai ? data.ai.penjelasan : 'Analisis selesai.';
                }
            }

            prevState = data.system_state;
        } catch (error) {
            console.error('Gagal mengambil data:', error);
        }
    }

    if (btnAnalisa) {
        btnAnalisa.addEventListener('click', async () => {
            try {
                // Mode PAUSED: tombol berfungsi sebagai Resume
                const stateRes = await fetch('/api/data');
                const stateData = await stateRes.json();
                if (stateData.system_state === 'PAUSED') {
                    await fetch('/api/resume');
                    updateDashboardData();
                    return;
                }
                btnAnalisa.disabled = true;
                const response = await fetch('/api/capture', { method: 'POST' });
                const res = await response.json();
                if (res.status !== 'success') {
                    alert(res.message || 'Gagal analisa.');
                    btnAnalisa.disabled = false;
                }
                updateDashboardData();
            } catch (err) {
                console.error('Failed to analyse', err);
                alert('Error koneksi ke server.');
                btnAnalisa.disabled = false;
            }
        });
    }

    // Fetch data every 500ms for fast UI responsiveness
    setInterval(updateDashboardData, 500);
    updateDashboardData();

    const cameraSelect = document.getElementById('camera-select');
    if (cameraSelect) {
        cameraSelect.addEventListener('change', async (e) => {
            const index = e.target.value;
            try {
                await fetch(`/api/change_camera?index=${index}`);
            } catch (err) {
                console.error('Failed to change camera', err);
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
            console.error('Failed to list ports', err);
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
                if (res.status === 'error') {
                    alert(`Gagal menyambung ke Arduino di ${port}. Pastikan port benar.`);
                }
            } catch (err) {
                console.error('Failed to change arduino port', err);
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
            loadConfig(); // Sinkronkan input gas + model aktif
            loadModels(); // Isi picker model otomatis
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

    // 5. API Key + Model + Gas Threshold Handling
    const saveKeyBtn = document.getElementById('save-key');
    const testApiBtn = document.getElementById('test-api');
    const testResult = document.getElementById('test-result');
    const geminiInput = document.getElementById('gemini-key');
    const geminiModelSelect = document.getElementById('gemini-model');
    const refreshModelsBtn = document.getElementById('refresh-models');
    const modelStatus = document.getElementById('model-status');
    const gasMinInput = document.getElementById('gas-min');
    const gasMaxInput = document.getElementById('gas-max');
    const saveGasBtn = document.getElementById('save-gas');
    const gasHint = document.getElementById('gas-hint');

    function setModelStatus(text, mode) {
        if (!modelStatus) return;
        modelStatus.textContent = text || '';
        modelStatus.className = 'model-status' + (mode ? ' ' + mode : '');
    }

    // Isi picker model dari backend (otomatis terpanggil setelah save API key)
    async function loadModels() {
        if (!geminiModelSelect) return;
        setModelStatus('memuat...', 'loading');
        try {
            const response = await fetch('/api/list_models');
            const res = await response.json();
            const models = res.models || [];
            const current = res.current || '';
            geminiModelSelect.innerHTML = '';
            models.forEach(name => {
                const opt = document.createElement('option');
                opt.value = name;
                opt.textContent = name;
                geminiModelSelect.appendChild(opt);
            });
            if (current) {
                geminiModelSelect.value = current;
                setModelStatus('● ' + current, '');
            } else {
                setModelStatus('', '');
            }
            if (res.status === 'need_key') {
                setModelStatus('simpan API key dulu', 'error');
            } else if (res.status === 'fallback') {
                setModelStatus('● ' + current + ' (offline list)', 'loading');
            }
        } catch (err) {
            console.error('Gagal memuat model', err);
            setModelStatus('gagal memuat', 'error');
        }
    }

    // Muat threshold gas + model aktif ke form settings
    async function loadConfig() {
        try {
            const response = await fetch('/api/get_config');
            const cfg = await response.json();
            if (gasMinInput && cfg.gas_min != null) gasMinInput.value = cfg.gas_min;
            if (gasMaxInput && cfg.gas_max != null) gasMaxInput.value = cfg.gas_max;
            if (gasHint) {
                gasHint.innerHTML = `Aktif: &lt; ${cfg.gas_min} = Segar (skor +0) | ${cfg.gas_min}–${cfg.gas_max} = Sedang (skor +1) | &gt; ${cfg.gas_max} = Tinggi (skor +2).`;
            }
            // Pastikan opsi model aktif ada di picker
            if (geminiModelSelect && cfg.model) {
                const exists = Array.from(geminiModelSelect.options).some(o => o.value === cfg.model);
                if (!exists) {
                    const opt = document.createElement('option');
                    opt.value = cfg.model;
                    opt.textContent = cfg.model;
                    geminiModelSelect.appendChild(opt);
                }
                geminiModelSelect.value = cfg.model;
                setModelStatus('● ' + cfg.model, '');
            }
        } catch (err) {
            console.error('Gagal memuat config', err);
        }
    }

    if (refreshModelsBtn) {
        refreshModelsBtn.addEventListener('click', async () => {
            refreshModelsBtn.disabled = true;
            await loadModels();
            refreshModelsBtn.disabled = false;
        });
    }

    if (geminiModelSelect) {
        geminiModelSelect.addEventListener('change', async (e) => {
            const model = e.target.value;
            if (!model) return;
            setModelStatus('menyimpan...', 'loading');
            try {
                const response = await fetch('/api/set_model', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ model })
                });
                const res = await response.json();
                if (res.status === 'success') {
                    setModelStatus('● ' + res.model, '');
                } else {
                    setModelStatus('gagal simpan', 'error');
                    alert('Gagal mengganti model: ' + (res.message || 'unknown error'));
                }
            } catch (err) {
                console.error('Error set model', err);
                setModelStatus('error koneksi', 'error');
            }
        });
    }

    if (saveGasBtn) {
        saveGasBtn.addEventListener('click', async () => {
            const gasMin = parseInt(gasMinInput.value, 10);
            const gasMax = parseInt(gasMaxInput.value, 10);
            if (isNaN(gasMin) || isNaN(gasMax)) return alert('Isi Min dan Max gas dengan angka!');
            if (gasMin >= gasMax) return alert('Min harus lebih kecil dari Max!');
            saveGasBtn.textContent = 'Menyimpan...';
            saveGasBtn.disabled = true;
            try {
                const response = await fetch('/api/set_gas_threshold', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ gas_min: gasMin, gas_max: gasMax })
                });
                const res = await response.json();
                if (res.status === 'success') {
                    alert(`Threshold gas tersimpan: Min=${res.gas_min}, Max=${res.gas_max}`);
                    loadConfig();
                } else {
                    alert('Gagal simpan: ' + (res.message || 'unknown error'));
                }
            } catch (err) {
                console.error('Error saving gas threshold', err);
                alert('Error koneksi ke server.');
            } finally {
                saveGasBtn.textContent = 'Simpan Threshold Gas';
                saveGasBtn.disabled = false;
            }
        });
    }

    if (testApiBtn) {
        testApiBtn.addEventListener('click', async () => {
            const key = geminiInput.value.trim(); // kosong = test key yang tersimpan
            const model = geminiModelSelect ? geminiModelSelect.value : '';
            testApiBtn.textContent = '...';
            testApiBtn.disabled = true;
            if (testResult) {
                testResult.textContent = 'Menghubungi Gemini...';
                testResult.style.color = 'var(--text-secondary)';
            }
            try {
                const response = await fetch('/api/test_api', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ api_key: key, model })
                });
                const res = await response.json();
                if (testResult) {
                    if (res.status === 'success') {
                        testResult.textContent = `✅ API OK — ${res.model} (${res.latency_ms}ms, balas: "${res.reply}")`;
                        testResult.style.color = 'var(--status-safe)';
                    } else {
                        testResult.textContent = `❌ Gagal: ${res.message || 'unknown error'}`;
                        testResult.style.color = 'var(--status-danger)';
                    }
                }
            } catch (err) {
                console.error('Error test API', err);
                if (testResult) {
                    testResult.textContent = '❌ Error koneksi ke server.';
                    testResult.style.color = 'var(--status-danger)';
                }
            } finally {
                testApiBtn.textContent = 'Test';
                testApiBtn.disabled = false;
            }
        });
    }

    if (saveKeyBtn) {
        saveKeyBtn.addEventListener('click', async () => {
            const key = geminiInput.value;
            if (!key) return alert('Masukkan API Key!');

            saveKeyBtn.textContent = 'Saving...';
            saveKeyBtn.disabled = true;

            try {
                const response = await fetch('/api/set_api_key', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ api_key: key })
                });
                const res = await response.json();
                if (res.status === 'success') {
                    alert('API Key Berhasil Disimpan & Dikonfigurasi!');
                    geminiInput.value = ''; // Clear for security
                    await loadModels(); // Otomatis isi picker model dari key yang baru
                } else {
                    alert('Gagal konfigurasi API Key.');
                }
            } catch (err) {
                console.error('Error saving API key', err);
                alert('Error koneksi ke server.');
            } finally {
                saveKeyBtn.textContent = 'Save';
                saveKeyBtn.disabled = false;
            }
        });
    }

    // Muat config + model saat pertama kali dibuka (agar picker tidak kosong)
    loadConfig();
    loadModels();
});
