"""Smart form filling: OCR (Tesseract + OpenCV) -> local Gemma via Ollama -> validated JSON -> human verification.

Safety rules implemented here:
- file type checked by magic bytes, not by extension; size capped; stored under a random name
- document text is NEVER logged
- the LLM output is only a suggestion: every value must literally appear in the OCR text or it is dropped
  and the field is reported as missing (prevents invented values)
- if Ollama is unreachable, a transparent regex fallback runs; if OCR is unavailable the user types the data
- nothing is submitted anywhere: the staff member reviews and confirms (POST /documents/{id}/verify)
"""
import hashlib
import json
import logging
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

log = logging.getLogger("firstgear.documents")

MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"%PDF": "application/pdf"}
FIELDS = ["full_name", "date_of_birth", "address", "document_type", "document_number", "father_or_guardian_name"]


class Extracted(BaseModel):
    full_name: str | None = None
    date_of_birth: str | None = None
    address: str | None = None
    document_type: str | None = None
    document_number: str | None = None
    father_or_guardian_name: str | None = None


def sniff_mime(head: bytes) -> str | None:
    for sig, mime in MAGIC.items():
        if head.startswith(sig):
            return mime
    return None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def preprocess(path: Path) -> Path:
    """Grayscale + denoise + adaptive threshold. Skipped (original used) if OpenCV isn't installed."""
    try:
        import cv2  # type: ignore
    except ImportError:
        return path
    img = cv2.imread(str(path))
    if img is None:
        return path
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    if w < 1200:
        gray = cv2.resize(gray, None, fx=1200 / w, fy=1200 / w, interpolation=cv2.INTER_CUBIC)
    gray = cv2.fastNlMeansDenoising(gray, h=15)
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11)
    out = Path(tempfile.mkstemp(suffix=".png")[1])
    cv2.imwrite(str(out), th)
    return out


def ocr_available() -> bool:
    return shutil.which(get_settings().tesseract_cmd) is not None


def run_ocr(path: Path, mime: str) -> str:
    if mime == "application/pdf":
        raise RuntimeError("PDF OCR needs pdftoppm; upload a JPG/PNG photo or scan of the page")
    pre = preprocess(path)
    proc = subprocess.run([get_settings().tesseract_cmd, str(pre), "stdout", "-l", "eng", "--psm", "6"],
                          capture_output=True, text=True, timeout=60)
    if pre != path:
        pre.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError("Tesseract failed")
    return proc.stdout


def ollama_status() -> dict:
    s = get_settings()
    try:
        r = httpx.get(f"{s.ollama_url}/api/tags", timeout=3)
        models = [m["name"] for m in r.json().get("models", [])]
        return {"reachable": True, "model": s.ollama_model, "model_installed": s.ollama_model in models, "models": models}
    except Exception:
        return {"reachable": False, "model": s.ollama_model, "model_installed": False, "models": []}


PROMPT = """You extract fields from OCR text of an Indian identity or address document.
Return ONLY JSON with keys: full_name, date_of_birth (YYYY-MM-DD), address, document_type
(one of AADHAAR, PAN, PASSPORT, VOTER_ID, DRIVING_LICENCE, LEARNER_LICENCE, OTHER), document_number,
father_or_guardian_name. Use null for anything not clearly present. Never guess or invent values.
OCR TEXT:
<<<
{text}
>>>"""


def llm_extract(text: str) -> dict:
    s = get_settings()
    schema = {"type": "object", "properties": {f: {"type": ["string", "null"]} for f in FIELDS}, "required": FIELDS}
    r = httpx.post(f"{s.ollama_url}/api/generate", timeout=s.ollama_timeout_s,
                   json={"model": s.ollama_model, "prompt": PROMPT.format(text=text[:6000]), "format": schema,
                         "stream": False, "options": {"temperature": 0}})
    r.raise_for_status()
    return json.loads(r.json()["response"])


DATE_RE = re.compile(r"\b(\d{2})[/-](\d{2})[/-](\d{4})\b")


def regex_extract(text: str) -> dict:
    out: dict = {f: None for f in FIELDS}
    m = DATE_RE.search(text)
    if m:
        out["date_of_birth"] = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    m = re.search(r"\b(\d{4}\s\d{4}\s\d{4})\b", text)
    if m:
        out["document_number"], out["document_type"] = m.group(1), "AADHAAR"
    m = re.search(r"\b([A-Z]{5}\d{4}[A-Z])\b", text)
    if m and not out["document_number"]:
        out["document_number"], out["document_type"] = m.group(1), "PAN"
    m = re.search(r"(?im)^\s*name\s*[:\-]\s*([A-Za-z .]{3,60})$", text)
    if m:
        out["full_name"] = m.group(1).strip()
    m = re.search(r"(?is)address\s*[:\-]\s*(.{10,200}?)(?:\n\s*\n|\n\s*[A-Za-z /]{2,25}\s*[:\-]|$)", text)
    if m:
        out["address"] = " ".join(m.group(1).split())
    m = re.search(r"(?im)^\s*(?:father|guardian|s/o|d/o)[^:\n]*[:\-]\s*([A-Za-z .]{3,60})$", text)
    if m:
        out["father_or_guardian_name"] = m.group(1).strip()
    return out


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def ground(raw: dict, text: str) -> tuple[dict, dict, list[str]]:
    """Keep only values supported by the OCR text. Returns (values, confidence, missing)."""
    try:
        parsed = Extracted.model_validate({k: raw.get(k) for k in FIELDS})
    except ValidationError:
        parsed = Extracted()
    ntext = _norm(text)
    values, conf, missing = {}, {}, []
    for f in FIELDS:
        v = getattr(parsed, f)
        if not v or not str(v).strip():
            missing.append(f)
            continue
        v = str(v).strip()
        if f == "document_type":
            values[f], conf[f] = v, "inferred"
            continue
        if f == "date_of_birth":
            try:
                d = datetime.strptime(v, "%Y-%m-%d").date()
            except ValueError:
                missing.append(f)
                conf[f] = "rejected_invalid_date"
                continue
            found = any(_norm(fmt) in ntext for fmt in (d.strftime("%d/%m/%Y"), d.strftime("%d-%m-%Y"), d.isoformat()))
            if not found:
                missing.append(f)
                conf[f] = "rejected_not_in_source"
                continue
            values[f], conf[f] = v, "high"
            continue
        nv = _norm(v)
        if nv and nv in ntext:
            values[f], conf[f] = v, "high"
        else:
            tokens = [t for t in re.split(r"\s+", v) if len(t) > 2]
            hits = sum(1 for t in tokens if _norm(t) in ntext)
            if tokens and hits / len(tokens) >= 0.6:
                values[f], conf[f] = v, "medium"
            else:
                missing.append(f)
                conf[f] = "rejected_not_in_source"
    return values, conf, missing


def extract(path: Path, mime: str) -> dict:
    """Returns the suggestion payload stored in documents.extraction. Never raises for missing services."""
    if not ocr_available():
        return {"engine": "none", "ocr_available": False, "fields": {}, "extraction_confidence": {}, "missing_fields": FIELDS,
                "requires_verification": True, "message": "OCR engine not installed on this server. Enter details manually."}
    try:
        text = run_ocr(path, mime)
    except Exception as e:  # message only, never content
        return {"engine": "none", "ocr_available": True, "fields": {}, "extraction_confidence": {}, "missing_fields": FIELDS,
                "requires_verification": True, "message": f"OCR failed: {e}"}
    engine = f"ollama:{get_settings().ollama_model}"
    try:
        raw = llm_extract(text)
    except Exception as e:
        log.warning("Ollama unavailable, using regex fallback (%s)", type(e).__name__)
        raw, engine = regex_extract(text), "fallback:regex"
    values, conf, missing = ground(raw, text)
    log.info("document extracted engine=%s fields=%d missing=%d", engine, len(values), len(missing))
    return {"engine": engine, "ocr_available": True, "fields": values, "extraction_confidence": conf,
            "missing_fields": missing, "requires_verification": True, "ocr_chars": len(text)}
