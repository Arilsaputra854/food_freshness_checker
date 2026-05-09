from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# Mengumpulkan semua file non-python (seperti default.yaml) dari ultralytics
datas = collect_data_files('ultralytics')

# Mengumpulkan semua library tersembunyi yang mungkin tidak terdeteksi otomatis
hiddenimports = collect_submodules('ultralytics')