"""Download the local ranking model. Idempotent; verifies size and SHA-256."""
from pathlib import Path
import hashlib, sys
from huggingface_hub import hf_hub_download

BASE = Path(__file__).resolve().parent
MODELS = BASE / 'models'
FILES = {
    'model_quantized.onnx': ('onnx/model_quantized.onnx',
                             'afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1'),
    'tokenizer.json': ('tokenizer.json',
                       'da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0'),
}
REPO = 'Xenova/all-MiniLM-L6-v2'

def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    MODELS.mkdir(exist_ok=True)
    for local, (remote, want) in FILES.items():
        dest = MODELS / local
        if dest.exists() and sha256(dest) == want:
            print('ok       ', local)
            continue
        path = hf_hub_download(REPO, remote)
        data = Path(path).read_bytes()
        dest.write_bytes(data)
        got = sha256(dest)
        if got != want:
            dest.unlink()
            sys.exit('Checksum mismatch for %s: got %s. Refusing to use the file.' % (local, got))
        print('downloaded', local)
    print('Model ready. No network is needed after this step.')

if __name__ == '__main__':
    main()
