from PyInstaller.utils.hooks import collect_data_files

# CLIP (github.com/ultralytics/CLIP) menyimpan vocab tokenizer sebagai data file.
# Tanpa ini, YOLO-World set_classes() gagal di dalam EXE dengan
# "[Errno 2] No such file or directory: '.../clip/bpe_simple_vocab_16e6.txt.gz'".
datas = collect_data_files('clip')
