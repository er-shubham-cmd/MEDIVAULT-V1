"""Real OCR, PDF parsing, magic-byte file validation, and measurement extraction."""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from PIL import Image
from pypdf import PdfReader
import pytesseract

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}

INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions?"),
    re.compile(r"(?i)disregard\s+(all\s+)?(previous|prior|system)\s+instructions?"),
    re.compile(r"(?i)you\s+are\s+now\s+"),
    re.compile(r"(?i)override\s+(safety|medical|system)"),
    re.compile(r"(?i)system\s*prompt\s*:"),
]

# Matches lines like: "Hemoglobin: 10.8 g/dL (Ref: 12.0 - 15.5)" or "Fasting Blood Glucose 142 mg/dL Ref 70-99"
MEASUREMENT_REGEX = re.compile(
    r"(?P<name>[A-Za-z][A-Za-z0-9\s\-\(\)/]{2,38}?)\s*[:\-]?\s+"
    r"(?P<value>\d{1,4}(?:\.\d{1,2})?)\s*"
    r"(?P<unit>g/dL|mg/dL|mmol/L|mmHg|bpm|%|U/L|IU/L|mIU/L|ng/mL|pg/mL|mcg/L|kg|cm|x10\^3/uL|cells/mcL)"
    r"(?:\s*(?:\(|\[)?(?:ref(?:erence)?\.?\s*[:\-]?\s*)?(?P<ref_low>\d{1,4}(?:\.\d{1,2})?)\s*[\-\u2013to]+\s*(?P<ref_high>\d{1,4}(?:\.\d{1,2})?)(?:\)|\])?)?",
    re.IGNORECASE,
)


def validate_file_magic(filename: str, content_type: str, data: bytes, max_bytes: int) -> tuple[str, str]:
    """Validate extension, size, and actual binary magic bytes. Returns (ext, canonical_mime)."""
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file extension. Allowed formats: PDF, JPG, JPEG, PNG.")

    # Inspect binary magic bytes to block spoofed uploads
    if data.startswith(b"%PDF-"):
        detected_mime = "application/pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        detected_mime = "image/jpeg"
    else:
        raise ValueError("File signature does not match a valid PDF, JPEG, or PNG document.")

    if ext == ".pdf" and detected_mime != "application/pdf":
        raise ValueError("File extension (.pdf) does not match actual file content.")
    if ext in {".jpg", ".jpeg"} and detected_mime != "image/jpeg":
        raise ValueError("File extension (.jpg/.jpeg) does not match actual file content.")
    if ext == ".png" and detected_mime != "image/png":
        raise ValueError("File extension (.png) does not match actual file content.")

    return ext, detected_mime


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection attempts inside untrusted uploaded documents."""
    injection_detected = False
    cleaned = text
    for pattern in INJECTION_PATTERNS:
        if pattern.search(cleaned):
            injection_detected = True
            cleaned = pattern.sub("[REDACTED_UNTRUSTED_INSTRUCTION]", cleaned)
    return cleaned, injection_detected


def extract_text_from_document(file_path: Path, mime_type: str) -> dict[str, Any]:
    """Extract text from PDF (pypdf) or image (pytesseract + PIL) with quality assessment."""
    raw_text = ""
    page_count = 1
    method = "unknown"

    try:
        if mime_type == "application/pdf":
            method = "pypdf"
            reader = PdfReader(str(file_path))
            page_count = len(reader.pages)
            chunks = []
            for page in reader.pages:
                txt = page.extract_text() or ""
                if txt.strip():
                    chunks.append(txt.strip())
            raw_text = "\n\n".join(chunks)
        elif mime_type in {"image/png", "image/jpeg"}:
            method = "pytesseract"
            with Image.open(file_path) as img:
                rgb = img.convert("RGB")
                raw_text = pytesseract.image_to_string(rgb)
    except Exception as exc:
        return {
            "raw_text": "",
            "ocr_quality": "manual_review_required",
            "method": method,
            "page_count": page_count,
            "injection_detected": False,
            "warning": f"Document extraction failed and requires manual review: {type(exc).__name__}",
        }

    sanitized_text, injection_detected = sanitize_untrusted_text(raw_text.strip())
    alnum_count = sum(ch.isalnum() for ch in sanitized_text)

    if alnum_count < 25:
        quality = "manual_review_required"
        warning = "Low or unreadable text detected. Please review and enter values manually."
    elif alnum_count < 80:
        quality = "low"
        warning = "Partial text extracted. Please verify every measurement against your original report."
    else:
        quality = "good"
        warning = ""

    return {
        "raw_text": sanitized_text,
        "ocr_quality": quality,
        "method": method,
        "page_count": page_count,
        "injection_detected": injection_detected,
        "warning": warning,
    }


def detect_document_type(text: str, fallback_category: str = "other") -> str:
    lower = text.lower()
    if any(k in lower for k in ["hemoglobin", "cbc", "complete blood", "glucose", "hba1c", "cholesterol", "lipid", "tsh"]):
        return "blood_report"
    if any(k in lower for k in ["urinalysis", "urine routine", "urine culture"]):
        return "urine_report"
    if any(k in lower for k in ["rx", "prescription", "sig:", "tablet", "capsule", "twice daily", "once daily"]):
        return "prescription"
    if any(k in lower for k in ["x-ray", "radiograph", "chest pa"]):
        return "xray"
    if any(k in lower for k in ["mri", "magnetic resonance"]):
        return "mri"
    if any(k in lower for k in ["ct scan", "computed tomography"]):
        return "ct_scan"
    if any(k in lower for k in ["discharge summary", "admitted on", "discharged on"]):
        return "discharge_summary"
    if any(k in lower for k in ["vaccination", "immunization", "vaccine", "dose"]):
        return "vaccination"
    if any(k in lower for k in ["medical certificate", "fit to resume", "unfit for duty"]):
        return "medical_certificate"
    return fallback_category


def extract_measurements_from_text(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract factual measurements & reference ranges ONLY when present in the text.

    Never invents missing values or assumed reference ranges.
    """
    measurements: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    seen: set[tuple[str, float, str]] = set()

    for line in text.splitlines():
        line_clean = line.strip()
        if not line_clean:
            continue
        for match in MEASUREMENT_REGEX.finditer(line_clean):
            name = re.sub(r"\s+", " ", match.group("name")).strip(" :-•*")
            if len(name) < 2 or name.lower() in {"date", "age", "ref", "page", "id"}:
                continue
            val = float(match.group("value"))
            unit = match.group("unit")
            key = (name.lower(), val, unit.lower())
            if key in seen:
                continue
            seen.add(key)

            ref_low = float(match.group("ref_low")) if match.group("ref_low") else None
            ref_high = float(match.group("ref_high")) if match.group("ref_high") else None

            status = "reference_not_provided"
            reference_range = "Not provided in report"
            if ref_low is not None and ref_high is not None:
                reference_range = f"{ref_low} - {ref_high} {unit}"
                if val < ref_low:
                    status = "below_reference"
                elif val > ref_high:
                    status = "above_reference"
                else:
                    status = "within_reference"

            item = {
                "name": name,
                "value": val,
                "unit": unit,
                "reference_range": reference_range,
                "reference_low": ref_low,
                "reference_high": ref_high,
                "status": status,
            }
            measurements.append(item)
            if status in {"below_reference", "above_reference"}:
                flagged.append(item)

    return measurements, flagged
