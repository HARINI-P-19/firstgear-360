# AI engine (Machine 1: Ryzen 7000 + RTX 4050 6 GB, 16 GB RAM)

The AI runs **locally**: Tesseract OCR + OpenCV preprocessing in the backend, and Gemma served by Ollama on Machine 1.
The backend calls Ollama over the LAN (`OLLAMA_URL`). If Ollama is down, the backend falls back to a transparent
regex extractor; if Tesseract is missing, staff type values manually. The rest of the app is unaffected.

## 1. Install (Windows on Machine 1)
```powershell
winget install Ollama.Ollama
winget install UB-Mannheim.TesseractOCR        # then add C:\Program Files\Tesseract-OCR to PATH
ollama pull gemma3:4b                           # ~3.3 GB download. If it does not fit, use gemma3:1b
nvidia-smi                                      # confirm the RTX 4050 is visible
```
Linux: `curl -fsSL https://ollama.com/install.sh | sh` and `sudo apt install tesseract-ocr`.

## 2. Expose Ollama to the LAN only
Ollama listens on 127.0.0.1 by default. To let Machine 3 (backend) reach it:
```powershell
setx OLLAMA_HOST 0.0.0.0:11434      # then restart Ollama from the tray
# Allow ONLY the backend machine through the firewall (replace with Machine 3's IP):
New-NetFirewallRule -DisplayName "Ollama LAN (backend only)" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 192.168.1.30 -Action Allow
```
Ollama has no authentication: never port-forward 11434 on the router or expose it publicly.

## 3. Verify and measure
```bash
pip install httpx
python make_sample_document.py        # creates a clearly-fake demo ID card (needs pillow)
python check_ai.py                    # GPU, OCR, Ollama, model, timed extraction, VRAM used
```
Record the measured VRAM / RAM and time in `docs/ENVIRONMENT_REPORT.md`. Gemma 3 4B (Q4) typically needs ~3-4 GB
VRAM; if the 4050's 6 GB is tight alongside CARLA, switch `OLLAMA_MODEL=gemma3:1b`.

## How extraction stays honest
1. File type checked by magic bytes, size capped, stored under a random name, text never logged.
2. OCR -> Gemma with a JSON schema and temperature 0.
3. **Grounding:** every value Gemma returns must appear in the OCR text (dates in any common format), otherwise it is
   dropped and reported as missing. This blocks invented values.
4. A person confirms or edits every field; only confirmed values are saved. Nothing is submitted to any authority.
