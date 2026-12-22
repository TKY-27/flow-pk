"""Download model weights into the Hugging Face cache. Usage: uv run python fetch_models.py <repo> ..."""
import sys
from huggingface_hub import snapshot_download

for repo in sys.argv[1:]:
    path = snapshot_download(repo, ignore_patterns=["*.pt", "*.bin", "*.pth", "*.ckpt", "*.gguf", "*.onnx"])
    print(repo, path, flush=True)
