import io

from app.services import documents as d


def test_rejects_wrong_type(client, staff):
    r = client.post("/api/v1/documents/upload", headers=staff, data={"doc_type": "AADHAAR"},
                    files={"file": ("x.jpg", io.BytesIO(b"MZ" + b"0" * 500), "image/jpeg")})
    assert r.status_code == 415


def test_rejects_oversize(client, staff):
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (9 * 1024 * 1024)
    r = client.post("/api/v1/documents/upload", headers=staff, data={"doc_type": "AADHAAR"}, files={"file": ("a.png", io.BytesIO(big), "image/png")})
    assert r.status_code == 413


def test_extract_without_ai_services_degrades_gracefully(client, staff, world, monkeypatch):
    monkeypatch.setattr(d, "ocr_available", lambda: False)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 500
    r = client.post("/api/v1/documents/extract", headers=staff, data={"doc_type": "AADHAAR", "student_id": str(world["st"].id)},
                    files={"file": ("a.png", io.BytesIO(png), "image/png")})
    assert r.status_code == 201
    ex = r.json()["extraction"]
    assert ex["requires_verification"] and ex["fields"] == {} and "manually" in ex["message"]


def test_ollama_down_uses_regex_fallback(monkeypatch, tmp_path):
    text = "GOVERNMENT OF INDIA\nName: Asha Krishnan\nDOB: 01/01/2000\n1234 5678 9012\n"
    monkeypatch.setattr(d, "ocr_available", lambda: True)
    monkeypatch.setattr(d, "run_ocr", lambda p, m: text)
    out = d.extract(tmp_path / "x.png", "image/png")
    assert out["engine"] == "fallback:regex"
    assert out["fields"]["full_name"] == "Asha Krishnan" and out["fields"]["date_of_birth"] == "2000-01-01"


def test_grounding_drops_invented_values():
    text = "Name: Asha Krishnan\nDOB 01/01/2000"
    vals, conf, missing = d.ground({"full_name": "Asha Krishnan", "date_of_birth": "1999-05-05", "address": "12 Fake Street, Mumbai"}, text)
    assert vals["full_name"] == "Asha Krishnan"
    assert "date_of_birth" in missing and conf["date_of_birth"] == "rejected_not_in_source"
    assert "address" in missing


def test_llm_output_is_grounded(monkeypatch, tmp_path):
    text = "Name: Bala Murugan\nDOB: 05/06/1999\nAddress: 4 Lake View Road, Chennai"
    monkeypatch.setattr(d, "ocr_available", lambda: True)
    monkeypatch.setattr(d, "run_ocr", lambda p, m: text)
    monkeypatch.setattr(d, "llm_extract", lambda t: {"full_name": "Bala Murugan", "date_of_birth": "1999-06-05",
                                                     "address": "4 Lake View Road, Chennai", "document_number": "X9999"})
    out = d.extract(tmp_path / "x.png", "image/png")
    assert out["engine"].startswith("ollama:")
    assert out["fields"]["date_of_birth"] == "1999-06-05"
    assert "document_number" in out["missing_fields"]  # invented by the model -> dropped
