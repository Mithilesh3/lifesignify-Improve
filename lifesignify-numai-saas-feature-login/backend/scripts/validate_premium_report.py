from __future__ import annotations

import json
import logging
import os
from io import BytesIO
from pathlib import Path
import re
import sys

os.environ.setdefault("DATABASE_URL", "sqlite:///tmp.db")
os.environ.setdefault("JWT_SECRET", "local-test-secret")
os.environ.setdefault("AZURE_OPENAI_API_KEY", "local-test-key")
os.environ.setdefault("AZURE_OPENAI_ENDPOINT", "https://example.com")
os.environ.setdefault("AZURE_OPENAI_DEPLOYMENT", "local-test-deployment")
os.environ.setdefault("AI_REPORT_AZURE_MAX_RETRIES", "0")

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_ROOT = SCRIPT_DIR.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.modules.reports.html_engine.engine import (  # noqa: E402
    _build_context,
    _detect_malformed_premium_tokens,
    _detect_mixed_premium_challenge_text,
    _is_heading_locked_premium_content,
    _premium_render_debug_payload,
    _render_html,
    generate_report_pdf,
)
from app.modules.reports.report_assembler import build_plan_aware_report  # noqa: E402
from app.modules.reports.service import enrich_report_content  # noqa: E402

try:  # noqa: E402
    from pypdf import PdfReader
except Exception:  # pragma: no cover
    PdfReader = None

try:  # noqa: E402
    import fitz
except Exception:  # pragma: no cover
    fitz = None

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


OUTPUT_DIR = BACKEND_ROOT.parent / "smoke_reports"
PDF_OUTPUT_PATH = OUTPUT_DIR / "validated_premium_report.pdf"
HTML_OUTPUT_PATH = OUTPUT_DIR / "validated_premium_report.html"
PREVIEW_DIR = OUTPUT_DIR / "page_previews"
MOJIBAKE_PATTERN = re.compile(r"à¤|à¥|â€¢|Ã")


def _fixture() -> dict:
    return {
        "identity": {
            "full_name": "Test User",
            "date_of_birth": "2001-05-12",
            "gender": "male",
            "country_of_residence": "India",
            "email": "test@example.com",
            "name_variations": ["Test User"],
        },
        "birth_details": {
            "date_of_birth": "2001-05-12",
            "birthplace_city": "Delhi",
            "birthplace_country": "India",
        },
        "focus": {"life_focus": "business_growth"},
        "contact": {"mobile_number": "9876543210"},
        "preferences": {
            "language_preference": "hindi",
            "profession": "Business",
            "relationship_status": "single",
            "career_type": "business",
            "primary_goal": "business Growth",
        },
        "current_problem": "business Growth",
        "career": {
            "industry": "Business",
            "role": "founder",
            "stress_level": 6,
        },
        "financial": {"monthly_income": 100000},
    }


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    if PdfReader is None:
        return ""
    reader = PdfReader(BytesIO(pdf_bytes))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _extract_pdf_pages(pdf_bytes: bytes) -> list[str]:
    if PdfReader is None:
        return []
    reader = PdfReader(BytesIO(pdf_bytes))
    return [(page.extract_text() or "") for page in reader.pages]


def _compact_text(value: str) -> str:
    return re.sub(r"[\s\x00]+", "", value or "")


def _fail(message: str) -> None:
    raise AssertionError(message)


def _has_mojibake(value: str) -> bool:
    return bool(MOJIBAKE_PATTERN.search(value or ""))


def _meaningful_line_count(lines: list[str]) -> int:
    count = 0
    for line in lines:
        cleaned = re.sub(r"[^A-Za-z0-9\u0900-\u097F]+", " ", line or "")
        tokens = [token for token in cleaned.split() if len(token) > 1]
        if len(tokens) >= 4:
            count += 1
    return count


def _has_vertical_text_pattern(page_text: str) -> bool:
    streak = 0
    for raw_line in (page_text or "").splitlines():
        compact = re.sub(r"[^A-Za-z0-9\u0900-\u097F]+", "", raw_line)
        if 0 < len(compact) <= 2:
            streak += 1
            if streak >= 8:
                return True
        else:
            streak = 0
    return False


def _render_previews(pdf_bytes: bytes) -> None:
    if fitz is None:
        return
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        for index in range(min(3, len(doc))):
            pix = doc[index].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
            pix.save(PREVIEW_DIR / f"page_{index + 1}.png")
    finally:
        doc.close()


def main() -> int:
    logging.disable(logging.CRITICAL)

    report = build_plan_aware_report(intake_data=_fixture(), resolved_plan="enterprise")
    report = enrich_report_content(report, "enterprise")

    context = _build_context(report, watermark=False)
    premium_pages = ((context.get("premium_report") or {}).get("section_pages") or [])
    if not premium_pages:
        _fail("No premium pages were generated.")

    for page in premium_pages:
        section = page.get("section") or {}
        debug_payload = _premium_render_debug_payload(section)
        body_blocks = debug_payload["body_blocks"]
        if not 3 <= len(body_blocks) <= 5:
            _fail(
                f"Content thin on {debug_payload['page_key']}: expected 3 to 5 explanation lines, got {len(body_blocks)}"
            )
        normalized_body = [_compact_text(line) for line in body_blocks]
        if len(normalized_body) != len(set(normalized_body)):
            _fail(
                f"A. duplicate body paragraph blocks on {debug_payload['page_key']}: {body_blocks}"
            )
        summary_compact = _compact_text(section.get("summary_line") or "")
        if any(line == summary_compact for line in normalized_body):
            _fail(
                f"A/B. summary repeated inside body blocks on {debug_payload['page_key']}: {body_blocks}"
            )
        if any(":" not in trait for trait in debug_payload["key_traits"]):
            _fail(
                f"Key Traits contains non score text on {debug_payload['page_key']}: {debug_payload['key_traits']}"
            )
        if any(_compact_text(trait) in normalized_body for trait in debug_payload["key_traits"]):
            _fail(
                f"B. Key Traits repeats body content on {debug_payload['page_key']}: {debug_payload}"
            )
        if _meaningful_line_count(body_blocks) < 3:
            _fail(
                f"Content too thin on {debug_payload['page_key']}: {body_blocks}"
            )
        if not _is_heading_locked_premium_content(
            key=debug_payload["page_key"],
            title=section.get("title") or "",
            summary=section.get("summary_line") or "",
            lines=body_blocks,
        ):
            _fail(
                f"Heading lock failed on {debug_payload['page_key']}: {debug_payload}"
            )
        for block in debug_payload["final_text_blocks"]:
            if _has_mojibake(block):
                _fail(f"Encoding failure on {debug_payload['page_key']}: {block}")
            malformed = _detect_malformed_premium_tokens(block)
            if malformed:
                _fail(f"D. malformed Hindi {malformed} on {debug_payload['page_key']}: {block}")
            mixed = _detect_mixed_premium_challenge_text(block)
            if mixed:
                _fail(f"E. mixed challenge text {mixed} on {debug_payload['page_key']}: {block}")

    core_page = next(
        (page.get("section") or {} for page in premium_pages if (page.get("section") or {}).get("key") == "core_numbers"),
        None,
    )
    if not core_page:
        _fail("C. मुख्य अंक page was not generated.")

    if core_page.get("summary_line") != "आपका मूलांक 3 है।":
        _fail(f"C. मुख्य अंक summary mismatch: {core_page.get('summary_line')}")

    profile_fields = {
        str(item.get("label")): str(item.get("value"))
        for item in core_page.get("profile_fields") or []
        if isinstance(item, dict)
    }
    if profile_fields.get("जन्म तिथि") != "12 May 2001":
        _fail(f"C. DOB field mismatch on मुख्य अंक page: {profile_fields}")
    if profile_fields.get("मूलांक गणना") != "दिनांक 12 -> 1 + 2 = 3":
        _fail(f"C. Mulank calculation mismatch on मुख्य अंक page: {profile_fields}")

    html_content = _render_html(context)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    HTML_OUTPUT_PATH.write_text(html_content, encoding="utf-8")

    if _has_mojibake(html_content):
        _fail("Hindi encoding is still broken in final HTML.")

    malformed_html = _detect_malformed_premium_tokens(html_content)
    if malformed_html:
        _fail(f"D. malformed Hindi remained in final HTML: {malformed_html}")

    mixed_html = _detect_mixed_premium_challenge_text(html_content)
    if mixed_html:
        _fail(f"E. mixed challenge text remained in final HTML: {mixed_html}")

    if re.search(r"व्यवसाय(?:[_\s]+)growth", html_content, flags=re.IGNORECASE):
        _fail("E. raw mixed challenge text 'व्यवसाय Growth' remained in final HTML.")

    for marker in ("Life Signify NumAI", "cover-grid", "cover-art", "cover-bottom-art"):
        if marker not in html_content:
            _fail(f"Original design marker missing from premium HTML: {marker}")

    if html_content.find("विस्तृत संकेत") > html_content.find("मुख्य गुण"):
        _fail("B. Body insight block is still placed after Key Traits in final HTML.")

    pdf_buffer = generate_report_pdf(report)
    pdf_bytes = pdf_buffer.getvalue()
    PDF_OUTPUT_PATH.write_bytes(pdf_bytes)
    _render_previews(pdf_bytes)

    extracted_pdf_text = _extract_pdf_text(pdf_bytes)
    if extracted_pdf_text:
        if _has_mojibake(extracted_pdf_text):
            _fail("Hindi encoding is still broken in extracted PDF text.")
        compact_pdf_text = _compact_text(extracted_pdf_text)
        if _compact_text("आपका मूलांक 3 है।") not in compact_pdf_text:
            _fail("C. extracted PDF text does not contain the dynamic Mulank result.")
        if _compact_text("12 -> 1 + 2 = 3") not in compact_pdf_text:
            _fail("C. extracted PDF text does not contain the Mulank calculation line.")
        if _compact_text("LifeSignifyNumAI") not in compact_pdf_text:
            _fail("Original LifeSignify cover branding did not make it into the PDF text.")

    for page_number, page_text in enumerate(_extract_pdf_pages(pdf_bytes), start=1):
        if _has_vertical_text_pattern(page_text):
            _fail(f"Vertical one-character-per-line text detected on PDF page {page_number}.")

    print("PASS")
    print(f"PDF: {PDF_OUTPUT_PATH}")
    print(f"HTML: {HTML_OUTPUT_PATH}")
    if fitz is not None:
        print(f"Previews: {PREVIEW_DIR}")
    print("No duplicate body blocks detected across premium pages.")
    print("Hindi encoding ok.")
    print("No vertical text detected.")
    print("Content richness check passed.")
    print("Original LifeSignify cover markers present.")
    print("मुख्य अंक page summary: आपका मूलांक 3 है।")
    print("मुख्य अंक calculation: दिनांक 12 -> 1 + 2 = 3")
    print("Hindi cleanup passed.")
    print("Challenge normalization passed.")
    print(
        "CORE_PAGE="
        + json.dumps(
            {
                "summary_line": core_page.get("summary_line"),
                "profile_fields": core_page.get("profile_fields"),
                "traits": core_page.get("traits"),
                "explanation_lines": core_page.get("explanation_lines"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
