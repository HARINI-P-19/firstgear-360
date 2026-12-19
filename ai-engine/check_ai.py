"""Run on Machine 1 to verify the local AI stack end to end.

    python check_ai.py                       # uses OLLAMA_URL / OLLAMA_MODEL env or defaults
    python check_ai.py --image sample_documents/demo_identity_card.png

Checks: NVIDIA GPU, Tesseract, Ollama reachable, model installed, a timed JSON extraction.
"""
import argparse
import json
import os
import shutil
import subprocess
import time

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--url", default=os.environ.get("OLLAMA_URL", "http://localhost:11434"))
ap.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "gemma3:4b"))
ap.add_argument("--image", default=os.path.join(os.path.dirname(__file__), "sample_documents", "demo_identity_card.png"))
a = ap.parse_args()


def step(name, ok, detail=""):
    print(f"[{'OK' if ok else '!!'}] {name}{': ' + detail if detail else ''}")


smi = shutil.which("nvidia-smi")
if smi:
    out = subprocess.run([smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
    step("NVIDIA GPU", True, out)
else:
    step("NVIDIA GPU", False, "nvidia-smi not found (Gemma will run on CPU, slower)")
tess = shutil.which("tesseract")
step("Tesseract OCR", bool(tess), tess or "install it (see README)")
try:
    tags = httpx.get(f"{a.url}/api/tags", timeout=5).json()
    names = [m["name"] for m in tags.get("models", [])]
    step("Ollama reachable", True, a.url)
    step(f"Model {a.model} installed", a.model in names, ", ".join(names) or "no models")
except Exception as e:
    step("Ollama reachable", False, str(e))
    raise SystemExit(1)

text = "Name: Kavya Raman\nDOB: 14/08/2001\nAddress: 22, Lake View Road, Anna Nagar, Chennai 600040"
if tess and os.path.exists(a.image):
    text = subprocess.run([tess, a.image, "stdout", "--psm", "6"], capture_output=True, text=True).stdout
    step("OCR on sample image", bool(text.strip()), f"{len(text)} chars")
fields = ["full_name", "date_of_birth", "address", "document_type", "document_number", "father_or_guardian_name"]
schema = {"type": "object", "properties": {f: {"type": ["string", "null"]} for f in fields}, "required": fields}
t = time.time()
r = httpx.post(f"{a.url}/api/generate", timeout=180, json={"model": a.model, "stream": False, "format": schema, "options": {"temperature": 0},
               "prompt": "Extract the fields as JSON (YYYY-MM-DD dates, null if absent, never guess):\n" + text})
dt = time.time() - t
step("Gemma JSON extraction", r.status_code == 200, f"{dt:.1f}s")
print(json.dumps(json.loads(r.json()["response"]), indent=2))
if smi:
    print(subprocess.run([smi, "--query-gpu=memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip(), "VRAM in use after inference")
