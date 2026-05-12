from __future__ import annotations

import base64
from datetime import datetime
from app.core.time_utils import UTC
from io import BytesIO
import json
import logging
import mimetypes
from pathlib import Path
import re
import unicodedata
from typing import Any, Dict, List, Sequence

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.modules.reports.fallback_templates import (
    _premium_enterprise_body_blocks,
    _premium_section_summary,
)
from app.modules.reports.blueprint import BASIC_SECTION_KEYS
from app.modules.reports.plan_config import ENTERPRISE_SECTIONS

from .svg_diagrams import (
    build_loshu_grid_svg,
    build_numerology_architecture_svg,
    build_planetary_orbit_svg,
    build_structural_deficit_svg,
)

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - import path depends on runtime env
    PlaywrightError = Exception
    sync_playwright = None

try:
    from pypdf import PdfReader, PdfWriter
except Exception:  # pragma: no cover - optional runtime optimization
    PdfReader = None
    PdfWriter = None


logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
STRATEGIC_TEMPLATE_NAME = "strategic_life_audit.html"
BASIC_TEMPLATE_NAME = "basic_numerology_report.html"
PREMIUM_TEMPLATE_NAME = "premium_hindi_report.html"
ASSETS_ROOT = Path(__file__).resolve().parents[3] / "assets"

PREMIUM_HI_TITLES: Dict[str, str] = {
    "full_identity_profile": "पूर्ण पहचान प्रोफ़ाइल",
    "core_numbers": "मुख्य अंक",
    "advanced_name_numerology": "उन्नत नाम अंक विश्लेषण",
    "karmic_name_analysis": "कर्मिक नाम विश्लेषण",
    "planetary_name_support_mapping": "ग्रह-आधारित नाम समर्थन मैपिंग",
    "multi_name_correction_options": "बहु-नाम सुधार विकल्प",
    "name_optimization_scoring": "नाम अनुकूलन स्कोर",
    "prefix_suffix_advanced_logic": "उन्नत प्रिफिक्स / सुफिक्स तर्क",
    "mobile_numerology_advanced": "उन्नत मोबाइल अंक विश्लेषण",
    "mobile_digit_micro_analysis": "मोबाइल अंकों का सूक्ष्म विश्लेषण",
    "mobile_energy_forecasting": "मोबाइल ऊर्जा पूर्वानुमान",
    "name_mobile_alignment": "नाम और मोबाइल सामंजस्य",
    "dob_name_alignment": "जन्मतिथि और नाम सामंजस्य",
    "dob_mobile_alignment": "जन्मतिथि और मोबाइल सामंजस्य",
    "full_system_alignment_score": "पूर्ण सिस्टम एलाइनमेंट स्कोर",
    "strength_vs_risk_matrix": "ताकत बनाम जोखिम मैट्रिक्स",
    "life_area_scores": "जीवन-क्षेत्र स्कोर",
    "mulank_deep_analysis": "मूलांक गहन विश्लेषण",
    "bhagyank_destiny_roadmap": "भाग्यांक डेस्टिनी रोडमैप",
    "lo_shu_grid_advanced": "उन्नत लो-शू ग्रिड",
    "planetary_influence_mapping": "ग्रह प्रभाव मैपिंग",
    "current_planetary_phase": "वर्तमान ग्रह चरण",
    "upcoming_transit_highlights": "आगामी गोचर संकेत",
    "personal_year_analysis": "व्यक्तिगत वर्ष विश्लेषण",
    "monthly_cycle_analysis": "मासिक चक्र विश्लेषण",
    "critical_decision_windows": "महत्वपूर्ण निर्णय समय-खिड़कियाँ",
    "wealth_cycle_analysis": "धन चक्र विश्लेषण",
    "career_growth_timeline": "करियर विकास टाइमलाइन",
    "relationship_timing_patterns": "संबंध समय-पैटर्न",
    "dynamic_lucky_numbers": "गतिशील शुभ अंक",
    "situational_caution_numbers": "परिस्थितिजन्य सावधानी अंक",
    "neutral_number_strategy_usage": "तटस्थ अंक उपयोग रणनीति",
    "color_strategy": "रंग रणनीति",
    "energy_objects_recommendation": "ऊर्जा वस्तु सुझाव",
    "advanced_remedies_engine": "उन्नत उपाय इंजन",
    "business_brand_naming": "व्यवसाय / ब्रांड नाम सुझाव",
    "signature_energy_analysis": "हस्ताक्षर ऊर्जा विश्लेषण",
    "mobile_optimization_strategy": "मोबाइल अनुकूलन रणनीति",
    "life_strategy_recommendations": "जीवन रणनीति सुझाव",
    "priority_action_plan": "प्राथमिक कार्य योजना",
    "risk_alerts_and_mitigation": "जोखिम चेतावनी और निवारण",
    "premium_summary_narrative": "प्रीमियम समापन सार",
}

METRIC_CONFIG: Sequence[Dict[str, str]] = (
    {
        "key": "life_stability_index",
        "label": "à¤œà¥€à¤µà¤¨ à¤¸à¥à¤¥à¤¿à¤°à¤¤à¤¾ | Life Stability",
        "chart_label": "Life Stability",
    },
    {
        "key": "confidence_score",
        "label": "à¤¨à¤¿à¤°à¥à¤£à¤¯ à¤¸à¥à¤ªà¤·à¥à¤Ÿà¤¤à¤¾ | Decision Clarity",
        "chart_label": "Decision Clarity",
    },
    {
        "key": "dharma_alignment_score",
        "label": "à¤§à¤°à¥à¤® à¤¸à¤‚à¤°à¥‡à¤–à¤£ | Dharma Alignment",
        "chart_label": "Dharma Alignment",
    },
    {
        "key": "emotional_regulation_index",
        "label": "à¤­à¤¾à¤µà¤¨à¤¾à¤¤à¥à¤®à¤• à¤¸à¤‚à¤¤à¥à¤²à¤¨ | Emotional Regulation",
        "chart_label": "Emotional Regulation",
    },
    {
        "key": "financial_discipline_index",
        "label": "à¤µà¤¿à¤¤à¥à¤¤ à¤…à¤¨à¥à¤¶à¤¾à¤¸à¤¨ | Financial Discipline",
        "chart_label": "Financial Discipline",
    },
    {
        "key": "karma_pressure_index",
        "label": "à¤•à¤°à¥à¤® à¤¦à¤¬à¤¾à¤µ | Karma Pressure",
        "chart_label": "Karma Pressure",
    },
)

LEGACY_LABEL_ALIASES = {
    "à¤¸à¤¾à¤°à¤¾à¤‚à¤¶": "summary",
    "summary": "summary",
    "à¤®à¥à¤–à¥à¤¯ à¤¤à¤¾à¤•à¤¤": "key_strength",
    "key strength": "key_strength",
    "à¤¸à¤‚à¤­à¤¾à¤µà¤¿à¤¤ à¤šà¥à¤¨à¥Œà¤¤à¥€": "key_risk",
    "key risk": "key_risk",
    "à¤µà¥à¤¯à¤¾à¤µà¤¹à¤¾à¤°à¤¿à¤• à¤¸à¥à¤à¤¾à¤µ": "practical_guidance",
    "practical guidance": "practical_guidance",
    "à¤Šà¤°à¥à¤œà¤¾ à¤¸à¤‚à¤•à¥‡à¤¤": "energy_indicators",
    "energy indicators": "energy_indicators",
    "à¤ªà¥à¤°à¤®à¥à¤– à¤¸à¤‚à¤•à¥‡à¤¤à¤•": "key_metrics",
    "key metrics": "key_metrics",
}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_text(value: Any, default: str = "") -> str:
    text = " ".join(str(value or "").split())
    text = unicodedata.normalize("NFC", text)
    return text or default


def _safe_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return [item for item in value if item not in (None, "", [], {})]
    if value in (None, "", [], {}):
        return []
    return [value]


def _sanitize_premium_value(value: Any, default: str = "उपलब्ध नहीं") -> str:
    text = _safe_text(value)
    if not text:
        return default
    for token in ("| |", "@.", "?.", "????"):
        text = text.replace(token, " ")
    text = re.sub(r"\s*\|\s*", " | ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;|")
    if not text or re.fullmatch(r"[\s|.@\-]+", text):
        return default
    return text


def _dedupe_phrases(items: List[str]) -> List[str]:
    seen: set[str] = set()
    output: List[str] = []
    for item in items:
        cleaned = _safe_text(item)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        output.append(cleaned)
    return output


def _normalize_focus_text(value: Any) -> str:
    raw = _safe_text(value)
    if not raw:
        return "उपलब्ध नहीं"
    parts = re.split(r"[|,/;]+", raw)
    cleaned = _dedupe_phrases([_normalize_context_phrase(part) for part in parts if _safe_text(part)])
    return " / ".join(cleaned) if cleaned else "उपलब्ध नहीं"


def _format_number(value: int) -> str:
    return str(value) if isinstance(value, int) and value > 0 else "उपलब्ध नहीं"


def _alignment_state(values: List[int]) -> str:
    usable = [value for value in values if isinstance(value, int) and value > 0]
    if not usable:
        return "निर्धारित नहीं"
    unique = set(usable)
    if len(unique) == 1:
        return "सशक्त मेल"
    if len(unique) == 2:
        return "आंशिक मेल"
    return "मिश्रित"


PLANET_MAP = {
    "Sun": "सूर्य",
    "Moon": "चंद्र",
    "Jupiter": "गुरु",
    "Rahu": "राहु",
    "Mercury": "बुध",
    "Venus": "शुक्र",
    "Ketu": "केतु",
    "Saturn": "शनि",
    "Mars": "मंगल",
}

QUALITY_MAP = {
    "leadership": "नेतृत्व",
    "clarity": "स्पष्टता",
    "authority": "अधिकार",
    "sensitivity": "संवेदनशीलता",
    "intuition": "अंतर्ज्ञान",
    "balance": "संतुलन",
    "wisdom": "बुद्धिमत्ता",
    "expansion": "विस्तार",
    "optimism": "आशावाद",
    "structure": "संरचना",
    "discipline": "अनुशासन",
    "material focus": "भौतिक फोकस",
    "communication": "संवाद",
    "intellect": "बुद्धि",
    "adaptability": "अनुकूलन",
    "harmony": "सामंजस्य",
    "beauty": "सौंदर्य",
    "responsibility": "जिम्मेदारी",
    "insight": "अंतर्दृष्टि",
    "spiritual depth": "आध्यात्मिक गहराई",
    "detachment": "वैराग्य",
    "endurance": "सहनशीलता",
    "action": "क्रिया",
    "courage": "साहस",
    "drive": "प्रेरणा",
}

COLOR_MAP = {
    "Gold": "सुनहरा",
    "Orange": "नारंगी",
    "White": "सफेद",
    "Silver": "चांदी",
    "Yellow": "पीला",
    "Smoky Blue": "धूम्र नीला",
    "Grey": "धूसर",
    "Green": "हरा",
    "Pink": "गुलाबी",
    "Cream": "क्रीम",
    "Smoky White": "धूम्र सफेद",
    "Aqua": "एक्वा",
    "Navy": "नेवी",
    "Indigo": "नील",
    "Black": "काला",
    "Red": "लाल",
    "Maroon": "मैरून",
}

GEM_MAP = {
    "Ruby": "माणिक",
    "Pearl": "मोती",
    "Yellow Sapphire": "पुखराज",
    "Hessonite": "गोमेद",
    "Emerald": "पन्ना",
    "Diamond": "हीरा",
    "Cat's Eye": "लहसुनिया",
    "Blue Sapphire": "नीलम",
    "Red Coral": "मूंगा",
}


def _map_value(value: Any, mapping: Dict[str, str]) -> str:
    text = _safe_text(value)
    if not text:
        return "उपलब्ध नहीं"
    return mapping.get(text, text)


def _map_list(values: Any, mapping: Dict[str, str]) -> str:
    items = _safe_list(values)
    cleaned = [_map_value(item, mapping) for item in items if _safe_text(item)]
    cleaned = [item for item in cleaned if item != "उपलब्ध नहीं"]
    return ", ".join(cleaned) if cleaned else "उपलब्ध नहीं"


def _score_value(value: int, *, scale: int | None = None) -> str:
    if not isinstance(value, int) or value <= 0:
        return "उपलब्ध नहीं"
    if scale:
        return f"{value}/{scale}"
    return str(value)


def _dedupe_lines(lines: List[str]) -> List[str]:
    seen: set[str] = set()
    cleaned: List[str] = []
    for line in lines:
        text = _sanitize_premium_value(line, "")
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
    return cleaned


def _build_premium_scores(
    category: str,
    *,
    mulank: int,
    bhagyank: int,
    name_number: int,
    mobile_total: int,
    mobile_vibration: int,
    personal_year: int,
    metrics: Dict[str, Any],
) -> List[Dict[str, str]]:
    if category == "name":
        return [
            {"label": "नाम अंक", "value": _score_value(name_number)},
            {"label": "भाग्यांक", "value": _score_value(bhagyank)},
        ]
    if category == "mobile":
        return [
            {"label": "मोबाइल ऊर्जा", "value": _score_value(mobile_vibration)},
            {"label": "मोबाइल योग", "value": _score_value(mobile_total)},
        ]
    if category == "karmic":
        return [
            {"label": "कर्म दबाव", "value": _score_value(_safe_int(metrics.get("karma_pressure_index"), 0), scale=100)},
            {"label": "व्यक्तिगत वर्ष", "value": _score_value(personal_year)},
        ]
    if category == "career_money":
        return [
            {"label": "वित्त अनुशासन", "value": _score_value(_safe_int(metrics.get("financial_discipline_index"), 0), scale=100)},
            {"label": "जीवन स्थिरता", "value": _score_value(_safe_int(metrics.get("life_stability_index"), 0), scale=100)},
        ]
    if category == "relationship":
        return [
            {"label": "भावनात्मक संतुलन", "value": _score_value(_safe_int(metrics.get("emotional_regulation_index"), 0), scale=100)},
            {"label": "निर्णय स्पष्टता", "value": _score_value(_safe_int(metrics.get("confidence_score"), 0), scale=100)},
        ]
    if category in ("alignment", "strategy", "timing", "planetary", "remedy"):
        return [
            {"label": "निर्णय स्पष्टता", "value": _score_value(_safe_int(metrics.get("confidence_score"), 0), scale=100)},
            {"label": "जीवन स्थिरता", "value": _score_value(_safe_int(metrics.get("life_stability_index"), 0), scale=100)},
        ]
    return [
        {"label": "मूलांक", "value": _score_value(mulank)},
        {"label": "भाग्यांक", "value": _score_value(bhagyank)},
    ]


SECTION_CATEGORY_MAP = {
    "full_identity_profile": "identity",
    "core_numbers": "alignment",
    "advanced_name_numerology": "name",
    "karmic_name_analysis": "karmic",
    "planetary_name_support_mapping": "planetary",
    "multi_name_correction_options": "name",
    "name_optimization_scoring": "alignment",
    "prefix_suffix_advanced_logic": "name",
    "mobile_numerology_advanced": "mobile",
    "mobile_digit_micro_analysis": "mobile",
    "mobile_energy_forecasting": "timing",
    "name_mobile_alignment": "alignment",
    "dob_name_alignment": "alignment",
    "dob_mobile_alignment": "alignment",
    "full_system_alignment_score": "alignment",
    "strength_vs_risk_matrix": "alignment",
    "life_area_scores": "alignment",
    "mulank_deep_analysis": "identity",
    "bhagyank_destiny_roadmap": "identity",
    "lo_shu_grid_advanced": "identity",
    "planetary_influence_mapping": "planetary",
    "current_planetary_phase": "planetary",
    "upcoming_transit_highlights": "timing",
    "personal_year_analysis": "timing",
    "monthly_cycle_analysis": "timing",
    "critical_decision_windows": "timing",
    "wealth_cycle_analysis": "career_money",
    "career_growth_timeline": "career_money",
    "relationship_timing_patterns": "relationship",
    "dynamic_lucky_numbers": "alignment",
    "situational_caution_numbers": "alignment",
    "neutral_number_strategy_usage": "alignment",
    "color_strategy": "remedy",
    "energy_objects_recommendation": "remedy",
    "advanced_remedies_engine": "remedy",
    "business_brand_naming": "career_money",
    "signature_energy_analysis": "identity",
    "mobile_optimization_strategy": "mobile",
    "life_strategy_recommendations": "strategy",
    "priority_action_plan": "strategy",
    "risk_alerts_and_mitigation": "strategy",
    "premium_summary_narrative": "strategy",
}

SECTION_DESCRIPTOR = {
    "full_identity_profile": "व्यक्तिगत प्रोफ़ाइल संदर्भ",
    "core_numbers": "मुख्य अंकों का संयोजन",
    "advanced_name_numerology": "नाम ऊर्जा विश्लेषण",
    "karmic_name_analysis": "कर्मिक नाम पैटर्न",
    "planetary_name_support_mapping": "ग्रह समर्थन संकेत",
    "multi_name_correction_options": "नाम विकल्प तुलना",
    "name_optimization_scoring": "नाम अनुकूलन स्कोर",
    "prefix_suffix_advanced_logic": "प्रिफिक्स/सुफिक्स प्रभाव",
    "mobile_numerology_advanced": "मोबाइल ऊर्जा ढांचा",
    "mobile_digit_micro_analysis": "मोबाइल अंक वितरण",
    "mobile_energy_forecasting": "मोबाइल ऊर्जा प्रवाह",
    "name_mobile_alignment": "नाम-मोबाइल तालमेल",
    "dob_name_alignment": "जन्म-नाम तालमेल",
    "dob_mobile_alignment": "जन्म-मोबाइल तालमेल",
    "full_system_alignment_score": "पूर्ण सिस्टम तालमेल",
    "strength_vs_risk_matrix": "ताकत बनाम जोखिम नक्शा",
    "life_area_scores": "जीवन-क्षेत्र स्कोर",
    "mulank_deep_analysis": "मूलांक गहराई",
    "bhagyank_destiny_roadmap": "भाग्यांक रोडमैप",
    "lo_shu_grid_advanced": "लो-शू ऊर्जा नक्शा",
    "planetary_influence_mapping": "ग्रह प्रभाव मैप",
    "current_planetary_phase": "वर्तमान ग्रह चरण",
    "upcoming_transit_highlights": "आगामी गोचर संकेत",
    "personal_year_analysis": "व्यक्तिगत वर्ष स्वर",
    "monthly_cycle_analysis": "मासिक चक्र स्वर",
    "critical_decision_windows": "निर्णय समय खिड़की",
    "wealth_cycle_analysis": "धन प्रवाह ताल",
    "career_growth_timeline": "करियर वृद्धि टाइमलाइन",
    "relationship_timing_patterns": "संबंध समय पैटर्न",
    "dynamic_lucky_numbers": "गतिशील शुभ संकेत",
    "situational_caution_numbers": "सावधानी संकेत",
    "neutral_number_strategy_usage": "तटस्थ अंक उपयोग",
    "color_strategy": "रंग रणनीति",
    "energy_objects_recommendation": "ऊर्जा वस्तु चयन",
    "advanced_remedies_engine": "उपाय संयोजन",
    "business_brand_naming": "ब्रांड ऊर्जा संकेत",
    "signature_energy_analysis": "हस्ताक्षर ऊर्जा",
    "mobile_optimization_strategy": "मोबाइल अनुकूलन",
    "life_strategy_recommendations": "जीवन रणनीति संकेत",
    "priority_action_plan": "प्राथमिक कार्य रोडमैप",
    "risk_alerts_and_mitigation": "जोखिम नियंत्रण",
    "premium_summary_narrative": "समापन निष्कर्ष",
}

TRAIT_BANK = {
    "name": [
        ("पहचान शक्ति", "प्रभाव"),
        ("नेतृत्व", "पहचान शक्ति"),
        ("प्रभाव", "नेतृत्व"),
    ],
    "mobile": [
        ("निर्णय लय", "मानसिक स्पष्टता"),
        ("व्यवहार संतुलन", "निर्णय लय"),
        ("मानसिक स्पष्टता", "व्यवहार संतुलन"),
    ],
    "alignment": [
        ("संतुलन", "तालमेल"),
        ("प्रतिक्रिया नियंत्रण", "संतुलन"),
        ("तालमेल", "प्रतिक्रिया नियंत्रण"),
    ],
    "karmic": [
        ("कर्म दबाव", "सुधार चक्र"),
        ("आदत पैटर्न", "कर्म दबाव"),
        ("सुधार चक्र", "आदत पैटर्न"),
    ],
    "career_money": [
        ("वित्तीय अनुशासन", "विकास क्षमता"),
        ("लक्ष्य स्पष्टता", "वित्तीय अनुशासन"),
        ("विकास क्षमता", "लक्ष्य स्पष्टता"),
    ],
    "relationship": [
        ("भावनात्मक संतुलन", "प्रतिक्रिया व्यवहार"),
        ("संबंध स्पष्टता", "भावनात्मक संतुलन"),
        ("प्रतिक्रिया व्यवहार", "संबंध स्पष्टता"),
    ],
    "planetary": [
        ("समय संकेत", "ऊर्जा दिशा"),
        ("ग्रह समर्थन", "समय संकेत"),
        ("ऊर्जा दिशा", "ग्रह समर्थन"),
    ],
    "timing": [
        ("समय लय", "निर्णय स्पष्टता"),
        ("निर्णय समय", "समय लय"),
        ("लय नियंत्रण", "निर्णय स्पष्टता"),
    ],
    "remedy": [
        ("उपाय अनुशासन", "ऊर्जा स्थिरता"),
        ("दिशा समर्थन", "उपाय अनुशासन"),
        ("ऊर्जा स्थिरता", "दिशा समर्थन"),
    ],
    "identity": [
        ("आत्मबोध", "व्यक्तित्व स्पष्टता"),
        ("व्यक्तित्व शक्ति", "आत्मबोध"),
        ("स्पष्ट दिशा", "व्यक्तित्व शक्ति"),
    ],
    "strategy": [
        ("रणनीति स्पष्टता", "कार्रवाई अनुशासन"),
        ("प्राथमिकता नियंत्रण", "रणनीति स्पष्टता"),
        ("कार्रवाई अनुशासन", "प्राथमिकता नियंत्रण"),
    ],
    "general": [
        ("स्पष्टता", "अनुशासन"),
        ("फोकस", "स्थिरता"),
        ("तालमेल", "संतुलन"),
    ],
}

def _join_premium_values(values: Any, default: str = "उपलब्ध नहीं") -> str:
    items = _safe_list(values)
    cleaned = [_sanitize_premium_value(item, "") for item in items if _sanitize_premium_value(item, "")]
    return ", ".join(cleaned) if cleaned else default


def _hindi_only_text(value: Any, default: str = "यह भाग उपलब्ध इनपुट के आधार पर तैयार किया गया है।") -> str:
    text = _safe_text(value)
    for token in ("| |", "|", "@.", "?.", "????", "->"):
        text = text.replace(token, " ")
    text = re.sub(r"[A-Za-z]", "", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;|")
    return text or default


def _split_block_line(value: Any) -> tuple[str, str]:
    line = _safe_text(value)
    if not line:
        return "", ""
    if ":" not in line:
        return "", line
    label, body = line.split(":", 1)
    return _safe_text(label), _safe_text(body)


def _normalize_legacy_label(label: str) -> str:
    normalized = _safe_text(label).lower()
    return LEGACY_LABEL_ALIASES.get(normalized, normalized)


def _legacy_sections_to_payloads(report_sections: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(report_sections, list):
        return {}

    payloads: Dict[str, Dict[str, Any]] = {}
    for section in report_sections:
        if not isinstance(section, dict):
            continue

        key = _safe_text(section.get("key"))
        if not key:
            continue
        title = _safe_text(section.get("title"), key.replace("_", " ").title())
        blocks = section.get("blocks")
        blocks = blocks if isinstance(blocks, list) else []

        # BASIC mobile report sections are already deterministic and ordered.
        # Keep them as waterfall bullets instead of forcing card extraction.
        if key.startswith("basic_"):
            bullets: List[str] = []
            for block in blocks:
                label, value = _split_block_line(block)
                line = f"{label}: {value}" if label and value else (value or label)
                if line:
                    bullets.append(line)
            payloads[key] = {
                "title": title,
                "narrative": _safe_text(section.get("subtitle")),
                "cards": [],
                "bullets": bullets[:24],
            }
            continue

        summary = ""
        key_strength = ""
        key_risk = ""
        practical_guidance = ""
        cards: List[Dict[str, str]] = []

        for block in blocks:
            label, value = _split_block_line(block)
            normalized_label = _normalize_legacy_label(label)

            if normalized_label == "summary":
                summary = value
                continue
            if normalized_label == "key_strength":
                key_strength = value
                cards.append({"label": "à¤®à¥à¤–à¥à¤¯ à¤¤à¤¾à¤•à¤¤", "value": value})
                continue
            if normalized_label == "key_risk":
                key_risk = value
                cards.append({"label": "à¤¸à¤‚à¤­à¤¾à¤µà¤¿à¤¤ à¤šà¥à¤¨à¥Œà¤¤à¥€", "value": value})
                continue
            if normalized_label == "practical_guidance":
                practical_guidance = value
                cards.append({"label": "à¤µà¥à¤¯à¤¾à¤µà¤¹à¤¾à¤°à¤¿à¤• à¤¸à¥à¤à¤¾à¤µ", "value": value})
                continue
            if normalized_label == "energy_indicators":
                cards.append({"label": "à¤Šà¤°à¥à¤œà¤¾ à¤¸à¤‚à¤•à¥‡à¤¤", "value": value})
                continue
            if normalized_label == "key_metrics":
                metric_title = "à¤ªà¥à¤°à¤®à¥à¤– à¤¸à¤‚à¤•à¥‡à¤¤à¤•"
                metric_body = value
                if " - " in value:
                    left, right = value.split(" - ", 1)
                    metric_title = _safe_text(left) or metric_title
                    metric_body = _safe_text(right) or metric_body
                else:
                    metric_label, metric_value = _split_block_line(value)
                    metric_title = metric_label or metric_title
                    metric_body = metric_value or metric_body
                cards.append({"label": metric_title, "value": metric_body})
                continue
            if value:
                cards.append({"label": label or "à¤¬à¤¿à¤‚à¤¦à¥", "value": value})

        narrative_parts = [part for part in [summary, key_strength, key_risk] if _safe_text(part)]
        payloads[key] = {
            "title": title,
            "narrative": " ".join(narrative_parts) if narrative_parts else _safe_text(summary, "à¤‡à¤¨à¤ªà¥à¤Ÿ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚"),
            "cards": cards[:6],
            "bullets": [],
        }
    return payloads


def _clip_text(value: Any, max_chars: int = 180, default: str = "") -> str:
    text = _safe_text(value, default)
    if len(text) <= max_chars:
        return text
    return f"{text[: max_chars - 1].rstrip()}â€¦"


def _hindi_major_text(value: Any, default: str = "") -> str:
    text = _safe_text(value, default)
    if not text:
        return default

    text = re.sub(r"\{[^{}]+\}", "", text)
    text = re.sub(r"(,\s*){2,}", ", ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;|")
    if not text:
        return default or "à¤‡à¤¨à¤ªà¥à¤Ÿ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚"

    replacements = (
        ("Deterministic", "à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤"),
        ("deterministic", "à¤¨à¤¿à¤°à¥à¤§à¤¾à¤°à¤¿à¤¤"),
        ("Current ", "à¤µà¤°à¥à¤¤à¤®à¤¾à¤¨ "),
        ("Primary ", "à¤®à¥à¤–à¥à¤¯ "),
        ("Risk band", "à¤°à¤¿à¤¸à¥à¤• à¤¬à¥ˆà¤‚à¤¡"),
        ("Risk Band", "à¤°à¤¿à¤¸à¥à¤• à¤¬à¥ˆà¤‚à¤¡"),
        ("strategic", "à¤°à¤£à¤¨à¥€à¤¤à¤¿à¤•"),
        ("profile", "à¤ªà¥à¤°à¥‹à¤«à¤¾à¤‡à¤²"),
        ("analysis", "à¤µà¤¿à¤¶à¥à¤²à¥‡à¤·à¤£"),
        ("indicates", "à¤¸à¤‚à¤•à¥‡à¤¤ à¤¦à¥‡à¤¤à¤¾ à¤¹à¥ˆ"),
        ("shows", "à¤¦à¤¿à¤–à¤¾à¤¤à¤¾ à¤¹à¥ˆ"),
        ("supports", "à¤¸à¤ªà¥‹à¤°à¥à¤Ÿ à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆ"),
        ("improves", "à¤¬à¥‡à¤¹à¤¤à¤° à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆ"),
        ("stabilize", "à¤¸à¥à¤¥à¤¿à¤° à¤•à¤°à¥‡à¤‚"),
        ("discipline", "à¤¡à¤¿à¤¸à¤¿à¤ªà¥à¤²à¤¿à¤¨"),
    )
    for source, target in replacements:
        text = text.replace(source, target)

    latin_letters = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    latin_ratio = latin_letters / max(len(text), 1)
    if latin_ratio > 0.6 and not re.search(r"[\u0900-\u097F]", text):
        text = f"à¤°à¤£à¤¨à¥€à¤¤à¤¿à¤• à¤¸à¤‚à¤•à¥‡à¤¤: {text}. à¤¸à¥à¤§à¤¾à¤° à¤•à¥‡ à¤²à¤¿à¤ disciplined execution protocol à¤²à¤¾à¤—à¥‚ à¤•à¤°à¥‡à¤‚à¥¤"

    return text


def _status_label(status: str) -> str:
    normalized = _safe_text(status).lower()
    if normalized == "strong":
        return "à¤®à¤œà¤¬à¥‚à¤¤ | Strong"
    if normalized == "moderate":
        return "à¤®à¤§à¥à¤¯à¤® | Moderate"
    if normalized == "sensitive":
        return "à¤¸à¤‚à¤µà¥‡à¤¦à¤¨à¤¶à¥€à¤² | Sensitive"
    return _hindi_major_text(status, "à¤®à¤§à¥à¤¯à¤® | Moderate")


def _format_timestamp(value: Any) -> str:
    text = _safe_text(value)
    if not text:
        return datetime.now(UTC).strftime("%d %b %Y")

    normalized = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
        return dt.strftime("%d %b %Y")
    except ValueError:
        return datetime.now(UTC).strftime("%d %b %Y")


def _format_display_date(value: Any) -> str:
    parsed = _parse_date(value)
    if not parsed:
        return _safe_text(value, "उपलब्ध नहीं")
    return parsed.strftime("%d %b %Y")


def _risk_band(metrics: Dict[str, Any]) -> str:
    explicit = _safe_text(metrics.get("risk_band"))
    if explicit:
        return explicit

    confidence = _safe_int(metrics.get("confidence_score"), 50)
    stability = _safe_int(metrics.get("life_stability_index"), 50)
    emotional = _safe_int(metrics.get("emotional_regulation_index"), 50)
    finance = _safe_int(metrics.get("financial_discipline_index"), 50)
    karma = _safe_int(metrics.get("karma_pressure_index"), 50)
    weakest = min(confidence, stability, emotional, finance)

    if karma >= 75 or weakest <= 34:
        return "à¤‰à¤šà¥à¤š à¤œà¥‹à¤–à¤¿à¤® | High Risk - Structural Intervention Required"
    if karma >= 60 or weakest <= 49:
        return "à¤µà¥‰à¤š à¤œà¤¼à¥‹à¤¨ | Watch Zone - Guided Stabilization Needed"
    if weakest >= 70 and karma <= 45:
        return "à¤¸à¥à¤¥à¤¿à¤° à¤—à¥à¤°à¥‹à¤¥ | Stable Growth - Strategic Scaling Window"
    return "à¤¸à¥à¤§à¤¾à¤° à¤¯à¥‹à¤—à¥à¤¯ | Correctable - Disciplined Execution Needed"


def _status_from_score(score: int) -> str:
    if score >= 75:
        return "Strong"
    if score >= 55:
        return "Moderate"
    return "Sensitive"


def _join_numbers(values: Sequence[Any], default: str = "-") -> str:
    cleaned = [str(_safe_int(item)) for item in values if _safe_int(item, 0) > 0]
    return ", ".join(cleaned) if cleaned else default


def _parse_date(value: Any) -> datetime | None:
    text = _safe_text(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _reduce_number(value: int) -> int:
    number = abs(int(value))
    while number > 9 and number not in (11, 22):
        number = sum(int(digit) for digit in str(number))
    return number


def _derive_mulank(date_of_birth: Any) -> int:
    parsed = _parse_date(date_of_birth)
    if not parsed:
        return 0
    return _reduce_number(parsed.day)


def _derive_personal_year(date_of_birth: Any, target_year: int | None = None) -> int:
    parsed = _parse_date(date_of_birth)
    if not parsed:
        return 0
    current_year = target_year or datetime.now(UTC).year
    total = sum(int(ch) for ch in f"{parsed.day:02d}{parsed.month:02d}{current_year}")
    return _reduce_number(total)


def _personalize_with_aap(text: Any, full_name: str, *, lead: str = "") -> str:
    cleaned = _hindi_major_text(_safe_text(text), "")
    if not cleaned:
        return ""
    if "à¤†à¤ª" in cleaned:
        return cleaned
    first_name = _safe_text(full_name).split(" ")[0]
    if lead:
        return f"{lead}{cleaned}"
    if first_name:
        return f"{first_name} à¤œà¥€, {cleaned}"
    return f"à¤†à¤ªà¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤‚à¤•à¥‡à¤¤: {cleaned}"


def _extract_focus_text(payload: Dict[str, Any]) -> str:
    normalized_input = payload.get("normalizedInput") if isinstance(payload.get("normalizedInput"), dict) else {}
    legacy_input = payload.get("input_normalized") if isinstance(payload.get("input_normalized"), dict) else {}
    focus = (
        normalized_input.get("currentProblem")
        or normalized_input.get("focusArea")
        or payload.get("current_problem")
        or legacy_input.get("current_problem")
    )
    return _normalize_context_phrase(focus, "जीवन दिशा")


def _build_profile_snapshot_ui(
    *,
    section: Dict[str, Any],
    full_name: str,
    payload: Dict[str, Any],
    identity: Dict[str, Any],
    birth_details: Dict[str, Any],
    pythagorean: Dict[str, Any],
    chaldean: Dict[str, Any],
) -> Dict[str, Any]:
    cards = [item for item in _safe_list(section.get("cards")) if isinstance(item, dict)]

    summary_text = _safe_text(section.get("narrative"))
    key_traits: List[str] = []
    practical_suggestions: List[str] = []

    for card in cards:
        label = _safe_text(card.get("label")).lower()
        value = _safe_text(card.get("value"))
        if not value:
            continue
        if any(token in label for token in ("summary", "à¤¸à¤¾à¤°à¤¾à¤‚à¤¶")) and not summary_text:
            summary_text = value
            continue
        if any(token in label for token in ("strength", "trait", "risk", "challenge", "à¤¤à¤¾à¤•à¤¤", "à¤šà¥à¤¨à¥Œà¤¤à¥€")):
            key_traits.append(value)
            continue
        if any(token in label for token in ("suggest", "guidance", "action", "advice", "à¤¸à¥à¤à¤¾à¤µ", "à¤®à¤¾à¤°à¥à¤—")):
            practical_suggestions.append(value)
            continue

    if not key_traits:
        key_traits = [_safe_text(card.get("value")) for card in cards[:2] if _safe_text(card.get("value"))]
    if not practical_suggestions:
        practical_suggestions = [_safe_text(card.get("value")) for card in cards[2:4] if _safe_text(card.get("value"))]

    key_traits = [
        _personalize_with_aap(_clip_text(item, max_chars=108), full_name, lead="à¤†à¤ªà¤•à¥€ à¤ªà¥à¤°à¥‹à¤«à¤¾à¤‡à¤² à¤®à¥‡à¤‚ ")
        for item in key_traits[:3]
    ]
    practical_suggestions = [
        _personalize_with_aap(_clip_text(item, max_chars=108), full_name, lead="à¤†à¤ªà¤•à¥‡ à¤²à¤¿à¤ à¤¸à¥à¤à¤¾à¤µ: ")
        for item in practical_suggestions[:3]
    ]

    date_of_birth = birth_details.get("date_of_birth") or identity.get("date_of_birth")
    birthplace_city = _safe_text(birth_details.get("birthplace_city"))
    birthplace_country = _safe_text(
        birth_details.get("birthplace_country") or identity.get("country_of_residence")
    )
    birth_place = ", ".join([part for part in [birthplace_city, birthplace_country] if part])
    focus_text = _extract_focus_text(payload)

    mulank = _derive_mulank(date_of_birth)
    bhagyank = _safe_int(pythagorean.get("life_path_number"), 0)
    destiny = _safe_int(pythagorean.get("destiny_number"), 0)
    name_energy = _safe_int(chaldean.get("name_number"), 0)
    personal_year = _derive_personal_year(date_of_birth)

    summary = _personalize_with_aap(
        _clip_text(summary_text, max_chars=210, default="à¤†à¤ªà¤•à¥€ à¤ªà¥à¤°à¥‹à¤«à¤¾à¤‡à¤² à¤®à¥‡à¤‚ à¤¸à¥à¤¥à¤¿à¤°à¤¤à¤¾ à¤”à¤° à¤ªà¥à¤°à¤—à¤¤à¤¿ à¤¦à¥‹à¤¨à¥‹à¤‚ à¤•à¤¾ à¤¸à¥à¤ªà¤·à¥à¤Ÿ à¤¸à¤‚à¤•à¥‡à¤¤ à¤¦à¤¿à¤– à¤°à¤¹à¤¾ à¤¹à¥ˆà¥¤"),
        full_name,
    )

    return {
        "title": "Profile Snapshot (à¤ªà¥à¤°à¥‹à¤«à¤¾à¤‡à¤² à¤¸à¥à¤¨à¥ˆà¤ªà¤¶à¥‰à¤Ÿ)",
        "summary_title": "Summary (à¤¸à¤¾à¤°à¤¾à¤‚à¤¶)",
        "traits_title": "Key Traits (à¤®à¥à¤–à¥à¤¯ à¤µà¤¿à¤¶à¥‡à¤·à¤¤à¤¾à¤à¤)",
        "suggestions_title": "Practical Suggestions (à¤µà¥à¤¯à¤¾à¤µà¤¹à¤¾à¤°à¤¿à¤• à¤¸à¥à¤à¤¾à¤µ)",
        "numbers_title": "Key Numbers (à¤ªà¥à¤°à¤®à¥à¤– à¤¸à¤‚à¤–à¥à¤¯à¤¾à¤à¤)",
        "intro_line": f"{_safe_text(full_name, 'à¤†à¤ª')} à¤œà¥€, à¤¯à¤¹ à¤¸à¥‡à¤•à¥à¤¶à¤¨ à¤¸à¤¿à¤°à¥à¤« à¤†à¤ªà¤•à¥€ à¤ªà¥à¤°à¥‹à¤«à¤¾à¤‡à¤² à¤•à¥‡ à¤²à¤¿à¤ à¤¤à¥ˆà¤¯à¤¾à¤° à¤•à¤¿à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆà¥¤",
        "summary": summary,
        "profile_facts": [
            {"label": "Name (à¤¨à¤¾à¤®)", "value": _safe_text(full_name, "--")},
            {"label": "Date of Birth (à¤œà¤¨à¥à¤® à¤¤à¤¿à¤¥à¤¿)", "value": _safe_text(date_of_birth, "--")},
            {"label": "Birth Place (à¤œà¤¨à¥à¤® à¤¸à¥à¤¥à¤¾à¤¨)", "value": _safe_text(birth_place, "--")},
            {"label": "Current Focus (à¤µà¤°à¥à¤¤à¤®à¤¾à¤¨ à¤«à¥‹à¤•à¤¸)", "value": _safe_text(focus_text, "--")},
        ],
        "key_traits": [item for item in key_traits if item],
        "practical_suggestions": [item for item in practical_suggestions if item],
        "key_numbers": [
            {"label": "Mulank (à¤®à¥‚à¤²à¤¾à¤‚à¤•)", "value": str(mulank) if mulank > 0 else "--"},
            {"label": "Bhagyank (à¤­à¤¾à¤—à¥à¤¯à¤¾à¤‚à¤•)", "value": str(bhagyank) if bhagyank > 0 else "--"},
            {"label": "Destiny (à¤¡à¥‡à¤¸à¥à¤Ÿà¤¿à¤¨à¥€)", "value": str(destiny) if destiny > 0 else "--"},
            {"label": "Name Energy (à¤¨à¤¾à¤® à¤Šà¤°à¥à¤œà¤¾)", "value": str(name_energy) if name_energy > 0 else "--"},
            {"label": "Personal Year (à¤µà¥à¤¯à¤•à¥à¤¤à¤¿à¤—à¤¤ à¤µà¤°à¥à¤·)", "value": str(personal_year) if personal_year > 0 else "--"},
        ],
    }


NUMBER_TRAITS_HI = {
    1: {"strength": "नेतृत्व और स्पष्ट दिशा", "risk": "अति-नियंत्रण या जिद"},
    2: {"strength": "सहयोग और संतुलन", "risk": "अनिर्णय या अति-संवेदनशीलता"},
    3: {"strength": "संचार और रचनात्मकता", "risk": "बिखराव या अधूरापन"},
    4: {"strength": "अनुशासन और संरचना", "risk": "कठोरता या धीमापन"},
    5: {"strength": "अनुकूलन और गति", "risk": "अस्थिरता या जल्दी निर्णय"},
    6: {"strength": "ज़िम्मेदारी और देखभाल", "risk": "अति-त्याग या बोझ"},
    7: {"strength": "अंतर्दृष्टि और गहराई", "risk": "अलगाव या शंका"},
    8: {"strength": "धैर्य और अधिकार", "risk": "दबाव या कठोरता"},
    9: {"strength": "साहस और ऊर्जा", "risk": "आक्रामकता या जल्दबाजी"},
    11: {"strength": "उच्च अंतर्ज्ञान", "risk": "अति-उत्साह या भ्रम"},
    22: {"strength": "व्यावहारिक महारत", "risk": "अत्यधिक जिम्मेदारी"},
}


def _metric_extremes(metrics: Dict[str, Any]) -> tuple[str, str]:
    metric_map = {
        "जीवन स्थिरता": _safe_int(metrics.get("life_stability_index"), 0),
        "निर्णय स्पष्टता": _safe_int(metrics.get("confidence_score"), 0),
        "धर्म संरेखण": _safe_int(metrics.get("dharma_alignment_score"), 0),
        "भावनात्मक संतुलन": _safe_int(metrics.get("emotional_regulation_index"), 0),
        "वित्त अनुशासन": _safe_int(metrics.get("financial_discipline_index"), 0),
        "कर्म दबाव": _safe_int(metrics.get("karma_pressure_index"), 0),
    }
    filtered = {k: v for k, v in metric_map.items() if v > 0}
    if not filtered:
        return "जीवन स्थिरता", "कर्म दबाव"
    strongest = max(filtered, key=filtered.get)
    weakest = min(filtered, key=filtered.get)
    return strongest, weakest


def _format_metric_bullets(metrics: Dict[str, Any]) -> List[str]:
    labels = [
        ("जीवन स्थिरता", "life_stability_index"),
        ("निर्णय स्पष्टता", "confidence_score"),
        ("धर्म संरेखण", "dharma_alignment_score"),
        ("भावनात्मक संतुलन", "emotional_regulation_index"),
        ("वित्त अनुशासन", "financial_discipline_index"),
        ("कर्म दबाव", "karma_pressure_index"),
    ]
    bullets = []
    for label, key in labels:
        value = _safe_int(metrics.get(key), 0)
        if value > 0:
            bullets.append(f"{label}: {value}/100")
    return bullets


PREMIUM_NAME_KEYS = {
    "advanced_name_numerology",
    "karmic_name_analysis",
    "planetary_name_support_mapping",
    "multi_name_correction_options",
    "name_optimization_scoring",
    "prefix_suffix_advanced_logic",
}
PREMIUM_MOBILE_KEYS = {
    "mobile_numerology_advanced",
    "mobile_digit_micro_analysis",
    "mobile_energy_forecasting",
}
PREMIUM_ALIGNMENT_KEYS = {
    "name_mobile_alignment",
    "dob_name_alignment",
    "dob_mobile_alignment",
    "full_system_alignment_score",
    "strength_vs_risk_matrix",
    "life_area_scores",
}
PREMIUM_CORE_KEYS = {
    "mulank_deep_analysis",
    "bhagyank_destiny_roadmap",
    "lo_shu_grid_advanced",
    "planetary_influence_mapping",
    "current_planetary_phase",
    "upcoming_transit_highlights",
}
PREMIUM_TIMING_KEYS = {
    "personal_year_analysis",
    "monthly_cycle_analysis",
    "critical_decision_windows",
    "wealth_cycle_analysis",
    "career_growth_timeline",
    "relationship_timing_patterns",
    "dynamic_lucky_numbers",
}
PREMIUM_REMEDY_KEYS = {
    "situational_caution_numbers",
    "neutral_number_strategy_usage",
    "color_strategy",
    "energy_objects_recommendation",
    "advanced_remedies_engine",
}
PREMIUM_CLOSING_KEYS = {
    "business_brand_naming",
    "signature_energy_analysis",
    "mobile_optimization_strategy",
    "life_strategy_recommendations",
    "priority_action_plan",
    "risk_alerts_and_mitigation",
    "premium_summary_narrative",
}
PREMIUM_BODY_BANNED_PHRASES: tuple[str, ...] = ()
PREMIUM_INPUT_REPLACEMENTS = {
    "unable to focous": "एकाग्रता में कठिनाई",
    "unable to focus": "एकाग्रता में कठिनाई",
    "unconsistent": "अनियमितता",
    "inconsistency in work": "काम में अस्थिरता",
    "work inconsistency": "काम में अस्थिरता",
    "lack of consistency in work": "काम में निरंतरता की कमी",
    "focous": "फोकस",
    "confindence": "आत्म-विश्वास",
    "confidance": "आत्म-विश्वास",
    "decesion": "निर्णय",
    "क्योंकिक्यों": "क्योंकि",
    "ननहीं": "नहीं",
    "वनहीं": "वहीं",
    "ड्रा फ्ट": "प्रारूप",
    "ड्राफ्ट": "प्रारूप",
    "ड्राफ्टिंग": "मसौदा-तैयारी",
    "कंट्रो लर": "नियंत्रक",
    "कंट्रोलर": "नियंत्रक",
    "ईंधनईं": "सहारा",
    "खींचखीं": "खींच सकता",
    "सामान्य जीवन-संतुलन": "जीवन संतुलन",
    "पढ़ाई और एकाग्रता": "अध्ययन प्रगति",
}

PREMIUM_OUTPUT_REPLACEMENTS = {
    "नहीं।हीं": "नहीं",
    "क्योंकिक्यों": "क्योंकि",
    "हों।हों": "हों",
    "खींचखीं": "खींच सकता है",
    "मूलांका": "मूलांक का",
    "इस अंका": "इस अंक का",
    "अंका मजबूत": "अंक का मजबूत",
    "अंकी गुणवत्ता": "अंक की गुणवत्ता",
    "व्यवहारिक्ति": "व्यवहारिकता",
    "ट्रैकिया": "ट्रैक किया",
    "रोडमैप": "दिशा-नक्शा",
    "roadmap": "दिशा-नक्शा",
    "perceived credibility": "दिखने वाली विश्वसनीयता",
    "ननहीं": "नहीं",
    "cricket": "खेल-प्रदर्शन",
    "travalling": "यात्रा-संबंधी अस्थिरता",
    "travelling": "यात्रा-संबंधी अस्थिरता",
    "traveling": "यात्रा-संबंधी अस्थिरता",
    "travel": "यात्रा",
    "सामान्य जीवन-संतुलन": "जीवन संतुलन",
    "समग्र जीवन संतुलन": "जीवन संतुलन",
    "पढ़ाई और एकाग्रता": "अध्ययन प्रगति",
    "अध्ययन में स्थिरता": "अध्ययन प्रगति",
}

PREMIUM_REPORT_PHRASE_VARIANTS: Dict[str, Dict[str, tuple[str, ...]]] = {
    "life_direction": {
        "sources": ("जीवन की राह",),
        "variants": ("जीवन का मार्ग", "आगे बढ़ने का पथ", "जीवन-दिशा"),
    },
    "study_progress": {
        "sources": ("अध्ययन प्रगति",),
        "variants": ("शैक्षिक प्रगति", "पढ़ाई में निरंतरता", "अध्ययन उन्नति"),
    },
    "work_rhythm": {
        "sources": ("बनी रहने वाली लय in work", "बनी रहने वाली लय"),
        "variants": ("कामकाज की स्थिर गति", "सतत कार्य-प्रवाह", "लगातार पेशेवर क्रम"),
    },
}

PREMIUM_TOPIC_HINTS: Dict[str, tuple[str, ...]] = {
    "full_identity_profile": ("पहचान", "प्रोफ़ाइल", "छवि"),
    "core_numbers": ("अंक", "प्रवृत्ति", "निर्णय"),
    "advanced_name_numerology": ("नाम", "पहचान", "भाषा", "प्रभाव"),
    "karmic_name_analysis": ("नाम", "पैटर्न", "अवरोध", "आदत"),
    "planetary_name_support_mapping": ("नाम", "ग्रह", "समर्थन", "प्रभाव"),
    "multi_name_correction_options": ("नाम", "रूप", "प्रस्तुति", "विकल्प"),
    "name_optimization_scoring": ("नाम", "स्कोर", "प्रस्तुति", "छवि"),
    "prefix_suffix_advanced_logic": ("नाम", "प्रिफिक्स", "सुफिक्स", "रूप"),
    "mobile_numerology_advanced": ("मोबाइल", "प्रतिक्रिया", "व्यवहार", "डिवाइस"),
    "mobile_digit_micro_analysis": ("मोबाइल", "आदत", "ट्रिगर", "ध्यान"),
    "mobile_energy_forecasting": ("मोबाइल", "संदेश", "डिजिटल", "पूर्वानुमान"),
    "name_mobile_alignment": ("नाम", "मोबाइल", "विश्वसनीयता", "प्रतिक्रिया"),
    "dob_name_alignment": ("जन्म", "नाम", "प्रकृति", "छवि"),
    "dob_mobile_alignment": ("जन्म", "मोबाइल", "लय", "प्रतिक्रिया"),
    "full_system_alignment_score": ("सिस्टम", "संरेखण", "घर्षण", "दिशा"),
    "strength_vs_risk_matrix": ("ताकत", "जोखिम", "गुण", "घाटा"),
    "life_area_scores": ("जीवन", "क्षेत्र", "ऊर्जा", "प्राथमिकता"),
    "mulank_deep_analysis": ("मूलांक", "स्वभाव", "आधार", "ढंग"),
    "bhagyank_destiny_roadmap": ("भाग्यांक", "दिशा", "दीर्घकाल", "प्रगति"),
    "lo_shu_grid_advanced": ("लो-शू", "ग्रिड", "रेखा", "रुकावट"),
    "planetary_influence_mapping": ("ग्रह", "प्रभाव", "निर्णय", "शैली"),
    "current_planetary_phase": ("ग्रह", "चरण", "वर्तमान", "गति"),
    "upcoming_transit_highlights": ("गोचर", "परिवर्तन", "आगामी", "संकेत"),
    "personal_year_analysis": ("वर्ष", "वार्षिक", "थीम", "दिशा"),
    "monthly_cycle_analysis": ("मासिक", "चक्र", "30", "लय"),
    "critical_decision_windows": ("निर्णय", "समय", "विंडो", "टाइमिंग"),
    "wealth_cycle_analysis": ("धन", "आय", "खर्च", "नकदी"),
    "career_growth_timeline": ("करियर", "टाइमलाइन", "चरण", "प्रगति"),
    "relationship_timing_patterns": ("संबंध", "समय", "तालमेल", "प्रतिक्रिया"),
    "dynamic_lucky_numbers": ("शुभ", "अंक", "समय", "चक्र"),
    "situational_caution_numbers": ("सावधानी", "अंक", "जोखिम", "गलती"),
    "neutral_number_strategy_usage": ("तटस्थ", "अंक", "रणनीति", "स्थिरता"),
    "color_strategy": ("रंग", "दृश्य", "पर्यावरण", "फोकस"),
    "energy_objects_recommendation": ("ऊर्जा", "वस्तु", "स्थान", "प्रतीक"),
    "advanced_remedies_engine": ("उपाय", "अनुशासन", "सुधार", "नियम"),
    "business_brand_naming": ("ब्रांड", "नाम", "बाजार", "पहचान"),
    "signature_energy_analysis": ("हस्ताक्षर", "रेखा", "छाप", "पहचान"),
    "mobile_optimization_strategy": ("मोबाइल", "उपयोग", "समय", "रणनीति"),
    "life_strategy_recommendations": ("रणनीति", "जीवन", "प्राथमिकता", "दिशा"),
    "priority_action_plan": ("कार्य", "योजना", "कदम", "क्रम"),
    "risk_alerts_and_mitigation": ("जोखिम", "गलती", "निवारण", "सावधानी"),
    "premium_summary_narrative": ("समापन", "सार", "निष्कर्ष", "अगला"),
}


def _normalize_context_phrase(value: Any, default: str = "उपलब्ध नहीं") -> str:
    text = _safe_text(value)
    if not text:
        return default
    compact = " ".join(text.strip().lower().replace("_", " ").split())
    if not compact:
        return default
    if compact in {"general alignment", "general_alignment"}:
        return "जीवन दिशा"
    if ("व्यवसाय" in compact or "business" in compact) and "growth" in compact:
        return "व्यवसाय प्रगति"
    if ("व्यवसाय" in compact or "business" in compact) and ("expansion" in compact or "विस्तार" in compact):
        return "व्यवसाय विस्तार"
    if ("sport" in compact or "sports" in compact or "cricket" in compact) and (
        "discipline" in compact or "performance" in compact or "match" in compact
    ):
        return "खेल अनुशासन और प्रदर्शन"
    if "sport" in compact or "sports" in compact or "cricket" in compact:
        return "खेल-प्रदर्शन"
    if "travalling" in compact or "travelling" in compact or "traveling" in compact:
        return "यात्रा-संबंधी अस्थिरता"
    if compact == "travel":
        return "यात्रा"
    if "cricket" in compact:
        return "खेल-प्रदर्शन"
    if "scale business" in compact and "cashflow" in compact:
        return "बिना नकदी दबाव के व्यवसाय विस्तार"
    if "business expansion" in compact and "cashflow" in compact:
        return "स्थिर नकदी प्रवाह के साथ व्यवसाय विस्तार"
    if "career growth" in compact:
        return "करियर प्रगति"
    if compact in {"money", "wealth"} or "cashflow" in compact:
        return "वित्तीय स्थिरता"
    if "relationship" in compact:
        return "संबंध संतुलन"
    if "health" in compact:
        return "स्वास्थ्य सुधार"
    if any(token in compact for token in ("study", "education", "exam", "focus")):
        return "अध्ययन प्रगति"
    return text


def _apply_premium_phrase_variants(
    value: Any,
    *,
    phrase_counts: Dict[str, int],
    max_occurrences: int = 2,
) -> Any:
    if isinstance(value, str):
        text = value
        for phrase_key, config in PREMIUM_REPORT_PHRASE_VARIANTS.items():
            sources = config.get("sources", ())
            variants = config.get("variants", ())
            if not sources or not variants:
                continue
            for source in sources:
                parts = text.split(source)
                if len(parts) == 1:
                    continue
                rebuilt = parts[0]
                for suffix in parts[1:]:
                    occurrence_index = phrase_counts.get(phrase_key, 0)
                    if occurrence_index >= max_occurrences:
                        replacement = variants[(occurrence_index - max_occurrences) % len(variants)]
                    else:
                        replacement = source
                    rebuilt += replacement + suffix
                    phrase_counts[phrase_key] = occurrence_index + 1
                text = rebuilt
        return text
    if isinstance(value, list):
        return [
            _apply_premium_phrase_variants(item, phrase_counts=phrase_counts, max_occurrences=max_occurrences)
            for item in value
        ]
    if isinstance(value, dict):
        return {
            key: _apply_premium_phrase_variants(item, phrase_counts=phrase_counts, max_occurrences=max_occurrences)
            for key, item in value.items()
        }
    return value


def _reduce_premium_report_phrase_repetition(sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    phrase_counts: Dict[str, int] = {}
    return [
        _apply_premium_phrase_variants(section, phrase_counts=phrase_counts)
        for section in sections
    ]


def _finalize_premium_section_cleanup(section: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = dict(section)
    for key in ("title", "subtitle", "summary_line", "trait_label"):
        if key in cleaned:
            cleaned[key] = _finalize_premium_output_text(cleaned.get(key), default="")
    for key in ("traits", "body_lines", "explanation_lines", "bullets"):
        cleaned[key] = [
            text
            for item in cleaned.get(key, [])
            for text in [_finalize_premium_output_text(item, default="")]
            if text
        ]
    cleaned["profile_fields"] = [
        {"label": label, "value": value}
        for field in cleaned.get("profile_fields", [])
        for label in [_finalize_premium_output_text(field.get("label"), default="")]
        for value in [_finalize_premium_output_text(field.get("value"), default="")]
        if label and value
    ]
    cleaned["scores"] = [
        {"label": label, "value": value}
        for field in cleaned.get("scores", [])
        for label in [_finalize_premium_output_text(field.get("label"), default="")]
        for value in [_finalize_premium_output_text(field.get("value"), default="")]
        if label and value
    ]
    return _repair_premium_surface_section(cleaned)


def _repair_premium_surface_text(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = unicodedata.normalize("NFC", value)
    text = re.sub(r"मूलांका", "मूलांक का", text)
    text = re.sub(r"मूलांकी", "मूलांक की", text)
    text = re.sub(r"इस अंका", "इस अंक का", text)
    text = re.sub(r"अंकी तरह", "अंक की तरह", text)
    text = re.sub(r"ट्रैकिए", "ट्रैक किए", text)
    text = re.sub(r"ट्रैकिया", "ट्रैक किया", text)
    text = re.sub(r"यादिलाना", "याद दिलाना", text)
    return text


def _repair_premium_surface_section(section: Dict[str, Any]) -> Dict[str, Any]:
    repaired = dict(section)
    for key in ("title", "subtitle", "summary_line", "trait_label"):
        if key in repaired:
            repaired[key] = _repair_premium_surface_text(repaired.get(key))
    for key in ("traits", "body_lines", "explanation_lines", "bullets"):
        repaired[key] = [_repair_premium_surface_text(item) for item in repaired.get(key, [])]
    repaired["profile_fields"] = [
        {
            "label": _repair_premium_surface_text(field.get("label")),
            "value": _repair_premium_surface_text(field.get("value")),
        }
        for field in repaired.get("profile_fields", [])
    ]
    repaired["scores"] = [
        {
            "label": _repair_premium_surface_text(field.get("label")),
            "value": _repair_premium_surface_text(field.get("value")),
        }
        for field in repaired.get("scores", [])
    ]
    return repaired


PREMIUM_RENDER_MALFORMED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("हीं", re.compile(r"(^|[\s(])हीं(?=$|[\s),।;:!?])")),
    ("क्योंकिक्यों", re.compile(r"क्योंकिक्यों")),
    ("हों।हों", re.compile(r"हों।हों")),
    ("खींचखीं", re.compile(r"खींचखीं")),
    ("मूलांका", re.compile(r"मूलांका")),
    ("इस अंका", re.compile(r"इस अंका")),
    ("अंकी तरह", re.compile(r"अंकी तरह")),
    ("मूलांकी", re.compile(r"मूलांकी")),
    ("ट्रैकिए", re.compile(r"ट्रैकिए")),
    ("ट्रैकिया", re.compile(r"ट्रैकिया")),
    ("यादिलाना", re.compile(r"यादिलाना")),
)


def _detect_malformed_premium_tokens(text: str) -> List[str]:
    return [
        label
        for label, pattern in PREMIUM_RENDER_MALFORMED_PATTERNS
        if pattern.search(text)
    ]


PREMIUM_MIXED_CHALLENGE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("व्यवसाय Growth", re.compile(r"व्यवसाय\s+growth", re.IGNORECASE)),
    ("Growth व्यवसाय", re.compile(r"growth\s+व्यवसाय", re.IGNORECASE)),
)


def _detect_mixed_premium_challenge_text(text: str) -> List[str]:
    return [
        label
        for label, pattern in PREMIUM_MIXED_CHALLENGE_PATTERNS
        if pattern.search(text)
    ]


def _premium_render_debug_payload(section: Dict[str, Any]) -> Dict[str, Any]:
    summary_line = _repair_premium_surface_text(_safe_text(section.get("summary_line")))
    body_source = section.get("body_lines")
    if not isinstance(body_source, list):
        body_source = section.get("explanation_lines", [])
    body_blocks = [
        _repair_premium_surface_text(_safe_text(item))
        for item in body_source
        if _safe_text(item)
    ]
    score_traits = [
        f"{_repair_premium_surface_text(_safe_text(item.get('label')))}: {_repair_premium_surface_text(_safe_text(item.get('value')))}"
        for item in section.get("scores", [])
        if _safe_text(item.get("label")) and _safe_text(item.get("value"))
    ]
    key_traits = score_traits or [
        _repair_premium_surface_text(_safe_text(item))
        for item in section.get("traits", [])
        if _safe_text(item)
    ]
    profile_blocks = [
        f"{_repair_premium_surface_text(_safe_text(item.get('label')))}: {_repair_premium_surface_text(_safe_text(item.get('value')))}"
        for item in section.get("profile_fields", [])
        if _safe_text(item.get("label")) and _safe_text(item.get("value"))
    ]
    final_text_blocks = [summary_line] + profile_blocks + body_blocks + key_traits
    return {
        "page_key": _safe_text(section.get("key")),
        "heading": _repair_premium_surface_text(_safe_text(section.get("title"))),
        "body_blocks": body_blocks,
        "key_traits": key_traits,
        "final_text_blocks": [item for item in final_text_blocks if item],
    }


def _assert_valid_premium_render_context(context: Dict[str, Any]) -> None:
    premium_pages = ((context.get("premium_report") or {}).get("section_pages") or [])
    for page in premium_pages:
        section = page.get("section") or {}
        debug_payload = _premium_render_debug_payload(section)
        logger.warning("premium_render_debug %s", json.dumps(debug_payload, ensure_ascii=False))

        body_blocks = debug_payload["body_blocks"]
        if not body_blocks:
            raise AssertionError(
                f"Premium page {debug_payload['page_key']} must render body/explanation content before Key Traits."
            )

        summary_line = _repair_premium_surface_text(_safe_text(section.get("summary_line")))
        normalized_summary = _normalize_premium_body_text(summary_line)
        normalized_seen: set[str] = set()
        for block in body_blocks:
            if _normalize_premium_body_text(block) == normalized_summary:
                raise AssertionError(
                    f"Premium page {debug_payload['page_key']} repeats its summary in explanation lines: {block}"
                )
            normalized_block = _normalize_premium_body_text(block)
            if normalized_block in normalized_seen:
                raise AssertionError(
                    f"Premium page {debug_payload['page_key']} duplicates explanation lines: {block}"
                )
            normalized_seen.add(normalized_block)

        for block in body_blocks:
            for trait in debug_payload["key_traits"]:
                if re.sub(r"[\s\x00]+", "", block or "") == re.sub(r"[\s\x00]+", "", trait or ""):
                    raise AssertionError(
                        f"Premium page {debug_payload['page_key']} repeats body content inside Key Traits: {block}"
                    )

        for trait in debug_payload["key_traits"]:
            if ":" not in trait:
                raise AssertionError(
                    f"Premium page {debug_payload['page_key']} has a non-score trait entry: {trait}"
                )

        for block in debug_payload["final_text_blocks"]:
            malformed = _detect_malformed_premium_tokens(block)
            if malformed:
                raise AssertionError(
                    f"Premium page {debug_payload['page_key']} contains malformed Hindi tokens {malformed}: {block}"
                )
            mixed = _detect_mixed_premium_challenge_text(block)
            if mixed:
                raise AssertionError(
                    f"Premium page {debug_payload['page_key']} contains unnormalized mixed challenge text {mixed}: {block}"
                )


def _normalize_premium_challenge_for_key(key: str, value: Any, default: str = "उपलब्ध नहीं") -> str:
    text = _safe_text(value)
    if not text:
        return default
    compact = " ".join(text.strip().lower().replace("_", " ").split())
    if not compact:
        return default

    if any(
        phrase in compact
        for phrase in (
            "unable to speak",
            "cannot speak",
            "can't speak",
            "public speaking",
            "communication issue",
            "communication problem",
        )
    ):
        if key in PREMIUM_NAME_KEYS:
            return "अभिव्यक्ति में कठिनाई"
        if key in PREMIUM_MOBILE_KEYS:
            return "जवाब देने में झिझक"
        if key in PREMIUM_ALIGNMENT_KEYS:
            return "संवाद अवरोध"
        if key in PREMIUM_TIMING_KEYS:
            return "ज़रूरी समय पर बात न रख पाना"
        if key in PREMIUM_REMEDY_KEYS:
            return "बोलने में झिझक"
        return "संवाद में झिझक"

    return _normalize_context_phrase(text, default)


def _normalize_premium_body_text(value: Any) -> str:
    text = _safe_text(value)
    if not text:
        return ""
    lowered = text.lower()
    for source, target in PREMIUM_INPUT_REPLACEMENTS.items():
        lowered = lowered.replace(source, target)
    text = lowered
    for phrase in PREMIUM_BODY_BANNED_PHRASES:
        text = text.replace(phrase.lower(), "")
    text = text.replace("क्योंकिक्यों", "क्योंकि")
    text = text.replace("खींचखीं", "खींच सकता है")
    text = text.replace("हीं", "नहीं")
    text = re.sub(r"नहीं[।\s]*नहीं", "नहीं", text)
    text = re.sub(r"\s+", " ", text).strip(" ,|/-")
    return text


def _strip_trait_inline(value: Any) -> str:
    text = _safe_text(value)
    if "| संकेत:" in text:
        return text.split("| संकेत:", 1)[0].strip()
    return text


def _cleanup_premium_hindi_artifacts(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("क्योंकिक्यों", "क्योंकि")
    text = text.replace("खींचखीं", "खींच सकता है")
    text = text.replace("ननहीं", "नहीं")
    text = text.replace("वनहीं", "वहीं")
    text = text.replace("मूलांका", "मूलांक का")
    text = text.replace("इस अंका", "इस अंक का")
    text = text.replace("अंका मजबूत", "अंक का मजबूत")
    text = text.replace("अंकी तरह", "अंक की तरह")
    text = text.replace("मूलांका असर", "मूलांक का असर")
    text = text.replace("मूलांकी", "मूलांक की")
    text = text.replace("व्यवहारिक्ति", "व्यवहारिकता")
    text = text.replace("ट्रैकिया", "ट्रैक किया")
    text = text.replace("ट्रैकिए", "ट्रैक किए")
    text = text.replace("यादिलाना", "याद दिलाना")
    text = re.sub(r"(^|[\s(])हीं(?=$|[\s),।;:!?])", r"\1नहीं", text)
    text = re.sub(r"नहीं[।\s]*हीं", "नहीं", text)
    text = re.sub(r"नहीं[।\s]*नहीं", "नहीं", text)
    text = re.sub(r"हों[।\s]*हों", "हों", text)
    text = re.sub(r"क्योंकि\s*क्यों", "क्योंकि", text)
    text = re.sub(r"खींच\s*खीं", "खींच सकता है", text)
    text = re.sub(r"मूलांका", "मूलांक का", text)
    text = re.sub(r"इस अंका", "इस अंक का", text)
    text = re.sub(r"अंकी तरह", "अंक की तरह", text)
    text = re.sub(r"मूलांकी", "मूलांक की", text)
    text = re.sub(r"ट्रैकिए", "ट्रैक किए", text)
    text = re.sub(r"यादिलाना", "याद दिलाना", text)
    text = re.sub(r"\bwork\b", "काम", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbusiness\b", "व्यवसाय", text, flags=re.IGNORECASE)
    text = re.sub(r"\bgrowth\b", "प्रगति", text, flags=re.IGNORECASE)
    text = re.sub(r"\bexpansion\b", "विस्तार", text, flags=re.IGNORECASE)
    text = re.sub(r"अ\s+ध्ययन", "अध्ययन", text)
    text = re.sub(r"प्र\s+गति", "प्रगति", text)
    text = re.sub(r"भा\s+ग्यांक", "भाग्यांक", text)
    text = re.sub(r"ना\s+म अंक", "नाम अंक", text)
    text = re.sub(
        r"(?<![\u0900-\u097Fa-zA-Z])([\u0900-\u097Fa-zA-Z]+)(?:\s+\1)+(?![\u0900-\u097Fa-zA-Z])",
        r"\1",
        text,
    )
    return text


def _mojibake_score(text: str) -> int:
    return sum(text.count(marker) for marker in ("à¤", "à¥", "Ã", "Â"))


def _devanagari_score(text: str) -> int:
    return len(re.findall(r"[\u0900-\u097F]", text))


def _repair_mojibake_text(text: str) -> str:
    if not text or not any(marker in text for marker in ("à¤", "à¥", "Ã", "Â")):
        return text
    repaired = text
    try:
        candidate = text.encode("latin1", errors="ignore").decode("utf-8", errors="ignore")
    except Exception:
        candidate = text
    if candidate and (
        _mojibake_score(candidate) < _mojibake_score(repaired)
        or _devanagari_score(candidate) > _devanagari_score(repaired)
    ):
        repaired = candidate
    if _mojibake_score(repaired) and not _devanagari_score(repaired):
        repaired = re.sub(r"(?:à[¤¥][^<\s]*)+", "", repaired)
        repaired = re.sub(r"(?:[ÃÂ][^<\s]*)+", "", repaired)
    return repaired


def _cleanup_render_text_node(text: str) -> str:
    if not text or not text.strip():
        return text
    cleaned = _repair_mojibake_text(text)
    cleaned = _cleanup_premium_hindi_artifacts(cleaned)
    cleaned = cleaned.replace("क्योंकिक्यों", "क्योंकि")
    cleaned = re.sub(r"(^|[\s(])हीं(?=$|[\s),।;:!?])", r"\1नहीं", cleaned)
    cleaned = re.sub(
        r"(?<![\u0900-\u097Fa-zA-Z])([\u0900-\u097Fa-zA-Z]+)(?:\s+\1)+(?![\u0900-\u097Fa-zA-Z])",
        r"\1",
        cleaned,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned


def _sanitize_rendered_html(html_content: str) -> str:
    parts = re.split(r"(<[^>]+>)", html_content)
    sanitized: List[str] = []
    in_style = False
    in_script = False
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            lower = part.lower()
            if lower.startswith("<style"):
                in_style = True
            elif lower.startswith("</style"):
                in_style = False
            elif lower.startswith("<script"):
                in_script = True
            elif lower.startswith("</script"):
                in_script = False
            sanitized.append(part)
            continue
        if in_style or in_script:
            sanitized.append(part)
            continue
        sanitized.append(_cleanup_render_text_node(part))
    return "".join(sanitized)


def _assert_core_numbers_page_contract(context: Dict[str, Any], html_content: str) -> None:
    report = context.get("report") or {}
    identity = report.get("identity") or {}
    birth_details = report.get("birth_details") or {}
    canonical_input = report.get("normalizedInput") if isinstance(report.get("normalizedInput"), dict) else {}
    date_of_birth = (
        canonical_input.get("dateOfBirth")
        or birth_details.get("date_of_birth")
        or identity.get("date_of_birth")
    )
    parsed = _parse_date(date_of_birth)
    if not parsed:
        raise AssertionError("मुख्य अंक page contract requires a valid date of birth.")
    mulank = _derive_mulank(date_of_birth)
    day_value = parsed.day
    expected_summary = f"आपका मूलांक {mulank} है"
    expected_calc = f"गणना: {day_value} → {_sum_digits_text(day_value)} = {mulank}"
    missing: List[str] = []
    if expected_summary not in html_content:
        missing.append(expected_summary)
    if expected_calc not in html_content:
        missing.append(expected_calc)
    if missing:
        raise AssertionError(f"मुख्य अंक page is missing required content: {missing}")


def _assert_no_post_traits_body_blocks(html_content: str) -> None:
    section_shells = re.findall(
        r"<article class=\"section-shell\">(.*?)</article>",
        html_content,
        flags=re.DOTALL | re.IGNORECASE,
    )
    for index, shell in enumerate(section_shells, start=1):
        if '<div class="traits-grid">' not in shell:
            continue
        pre_traits, trailing = shell.split('<div class="traits-grid">', 1)
        body_texts = [
            re.sub(r"[\s\x00]+", "", re.sub(r"<[^>]+>", "", fragment or ""))
            for fragment in re.findall(r"<p class=\"narrative\">(.*?)</p>|<li>(.*?)</li>", pre_traits, flags=re.DOTALL | re.IGNORECASE)
            for fragment in fragment
            if fragment
        ]
        trailing_compact = re.sub(r"[\s\x00]+", "", re.sub(r"<[^>]+>", "", trailing or ""))
        if any(text and text in trailing_compact for text in body_texts):
            raise AssertionError(f"Premium page {index} repeats the same paragraph before and after Key Traits.")
        if re.search(r"<div class=\"insight-card\">|<p class=\"narrative\">|<ul class=\"insight-list\">", trailing, flags=re.IGNORECASE):
            raise AssertionError(f"Premium page {index} renders body content after Key Traits.")


def _assert_no_broken_hindi_html(html_content: str) -> None:
    broken_tokens = ("नहीं, हीं", "क्योंकिक्यों", "खींचखीं", "हों।हों")
    found = [token for token in broken_tokens if token in html_content]
    if found:
        raise AssertionError(f"Final HTML still contains broken Hindi tokens: {found}")


def _finalize_premium_output_text(value: Any, *, default: str = "") -> str:
    text = _sanitize_premium_value(value, default).strip()
    text = unicodedata.normalize("NFC", text)
    if not text or text == default:
        return text
    for source, target in PREMIUM_OUTPUT_REPLACEMENTS.items():
        text = text.replace(source, target)
    text = re.sub(r"व्यवसाय(?:[_\s]+)growth", "व्यवसाय प्रगति", text, flags=re.IGNORECASE)
    text = re.sub(r"growth(?:[_\s]+)व्यवसाय", "व्यवसाय प्रगति", text, flags=re.IGNORECASE)
    text = re.sub(r"business(?:[_\s]+)growth", "व्यवसाय प्रगति", text, flags=re.IGNORECASE)
    text = re.sub(r"business(?:[_\s]+)expansion", "व्यवसाय विस्तार", text, flags=re.IGNORECASE)
    text = re.sub(r"\bin\s+work\b", "काम में", text, flags=re.IGNORECASE)
    text = re.sub(r"\bwork\b", "काम", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbusiness\b", "व्यवसाय", text, flags=re.IGNORECASE)
    text = re.sub(r"\bgrowth\b", "प्रगति", text, flags=re.IGNORECASE)
    text = re.sub(r"\bexpansion\b", "विस्तार", text, flags=re.IGNORECASE)
    text = re.sub(r"^आपका ([^=]+?) = (.+?) है[।.]?$", r"आपका \1 \2 है।", text)
    text = re.sub(r"^आपकी ([^=]+?) = (.+?) है[।.]?$", r"आपकी \1 \2 है।", text)
    text = re.sub(r"^आपके ([^=]+?) = (.+?) हैं[।.]?$", r"आपके \1 \2 हैं।", text)
    text = _cleanup_premium_hindi_artifacts(text)
    text = re.sub(r"\s*([।,;:!?|])\s*", r"\1 ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;|")
    return text


def _premium_tokens(value: str) -> List[str]:
    return [
        token
        for token in re.findall(r"[\u0900-\u097F]+|[a-z0-9]+", _normalize_premium_body_text(value))
        if len(token) > 2
    ]


def _is_near_duplicate_premium_line(summary: str, line: str) -> bool:
    summary_tokens = set(_premium_tokens(summary))
    line_tokens = set(_premium_tokens(line))
    if not summary_tokens or not line_tokens:
        return False
    if summary_tokens.issubset(line_tokens) or line_tokens.issubset(summary_tokens):
        return True
    overlap = len(summary_tokens & line_tokens)
    shortest = min(len(summary_tokens), len(line_tokens))
    return shortest >= 3 and overlap / shortest >= 0.5


def _is_rich_premium_content(summary: str, lines: List[str]) -> bool:
    usable = [_safe_text(line) for line in lines if _safe_text(line)]
    if len(usable) < 4:
        return False
    total_tokens = len(_premium_tokens(summary)) + sum(len(_premium_tokens(line)) for line in usable)
    return total_tokens >= 34


def _has_raw_ai_premium_content(
    summary: str,
    strength: str,
    risk: str,
    action: str,
    lines: List[str],
) -> bool:
    if any(_safe_text(value) for value in (summary, strength, risk, action)):
        return True
    return any(_safe_text(line) for line in lines)


def _distinct_explanation_lines(summary: str, lines: List[str]) -> List[str]:
    summary_key = _normalize_premium_body_text(summary)
    output: List[str] = []
    seen: set[str] = set()
    for line in lines:
        cleaned = _sanitize_premium_value(line, "")
        if not cleaned:
            continue
        key = _normalize_premium_body_text(cleaned)
        if not key or key == summary_key or key in seen or _is_near_duplicate_premium_line(summary, cleaned):
            continue
        seen.add(key)
        output.append(cleaned)
    return output


def _finalize_premium_explanation_lines(
    *,
    title: str,
    summary: str,
    lines: List[str],
) -> List[str]:
    base_summary = _finalize_premium_output_text(_strip_trait_inline(summary), default="")
    title_key = _normalize_premium_body_text(title)
    summary_key = _normalize_premium_body_text(base_summary)
    output: List[str] = []
    seen: set[str] = set()
    for line in lines:
        cleaned = _finalize_premium_output_text(line, default="")
        if not cleaned:
            continue
        key = _normalize_premium_body_text(cleaned)
        if not key or key in seen:
            continue
        if key == summary_key or key == title_key:
            continue
        if base_summary and (
            _is_near_duplicate_premium_line(base_summary, cleaned)
            or _normalize_premium_body_text(cleaned).startswith(summary_key[: max(12, len(summary_key) // 2)])
        ):
            continue
        if any(_is_near_duplicate_premium_line(existing, cleaned) for existing in output):
            continue
        seen.add(key)
        output.append(cleaned)
    return output


def _is_heading_locked_premium_content(
    *,
    key: str,
    title: str,
    summary: str,
    lines: List[str],
) -> bool:
    body = " ".join([summary] + [line for line in lines if _safe_text(line)])
    normalized_body = _normalize_premium_body_text(body)
    if not normalized_body:
        return False
    hints = PREMIUM_TOPIC_HINTS.get(key, ())
    if hints:
        return any(_normalize_premium_body_text(hint) in normalized_body for hint in hints)
    title_tokens = [
        token
        for token in re.findall(r"[\u0900-\u097F]+", _safe_text(title))
        if token not in {"उन्नत", "विश्लेषण", "रणनीति", "स्कोर", "सार", "वर्तमान", "महत्वपूर्ण", "पूर्ण", "मुख्य"}
    ]
    return any(_normalize_premium_body_text(token) in normalized_body for token in title_tokens)


def _premium_structured_content(
    *,
    verdict: str,
    reason: str,
    impact: str,
    example: str,
    recommendation: str,
    bullets: List[str] | None = None,
) -> Dict[str, Any]:
    return {
        "summary_line": _sanitize_premium_value(_normalize_premium_body_text(verdict)),
        "explanation_lines": [
            _sanitize_premium_value(_normalize_premium_body_text(reason)),
            _sanitize_premium_value(_normalize_premium_body_text(impact)),
            _sanitize_premium_value(_normalize_premium_body_text(example)),
            _sanitize_premium_value(_normalize_premium_body_text(recommendation)),
        ],
        "bullets": [
            _sanitize_premium_value(_normalize_premium_body_text(item))
            for item in (bullets or [])
            if _safe_text(item)
        ][:6],
    }


def _premium_topic_example_line(*, key: str, ctx: Dict[str, Any]) -> str:
    challenge_text = _safe_text(ctx.get("challenge_text")) or "वर्तमान प्राथमिकता"
    goals = _safe_text(ctx.get("goals")) or "मुख्य लक्ष्य"
    occupation = _safe_text(ctx.get("occupation")) or "कार्य-क्षेत्र"
    relationship_status = _safe_text(ctx.get("relationship_status")) or "वर्तमान संबंध स्थिति"
    business_name = _safe_text(ctx.get("business_name")) or "ब्रांड नाम"
    direction = _safe_text(ctx.get("direction")) or "उचित दिशा"
    day = _safe_text(ctx.get("day")) or "उचित दिन"

    explicit = {
        "full_identity_profile": "उदाहरण के लिए इंटरव्यू, प्रोफ़ाइल परिचय या पहली क्लाइंट-बातचीत में वही पहचान पहले पढ़ी जाती है जिसे आप लगातार दोहराते हैं।",
        "core_numbers": "जैसे पैसा बचाने, भूमिका बदलने या रिश्ता स्पष्ट करने के फैसलों में आपका स्वाभाविक निर्णय-लय सबसे पहले सामने आता है।",
        "advanced_name_numerology": "उदाहरण के लिए रिज़्यूमे, प्रस्ताव-पत्र या इंटरव्यू की पहली पंक्ति में नाम की ध्वनि ही भरोसे का प्रारंभिक संकेत बनती है।",
        "karmic_name_analysis": "उदाहरण के लिए मौका मिलने पर खुद को छोटा करके पेश करना या बात को अनावश्यक सफाई में बदल देना यही पैटर्न दिखाता है।",
        "planetary_name_support_mapping": "उदाहरण के लिए सार्वजनिक बोलने, लिखित प्रस्तुति या नेतृत्व-संवाद में यही नाम-समर्थन सबसे जल्दी दिखाई देता है।",
        "multi_name_correction_options": "उदाहरण के लिए बैंक, अनुबंध, सोशल प्रोफ़ाइल और विज़िटिंग कार्ड पर अलग-अलग नाम-रूप भरोसा कम कर सकते हैं।",
        "name_optimization_scoring": "उदाहरण के लिए वही व्यक्ति मेहनती दिख सकता है, लेकिन नाम-प्रस्तुति अस्पष्ट हो तो अवसर की कीमत नीचे चली जाती है।",
        "prefix_suffix_advanced_logic": "उदाहरण के लिए ईमेल हस्ताक्षर, प्रोफ़ाइल नाम या ब्रांड डिस्प्ले में छोटे बदलाव औपचारिकता का स्तर बदल देते हैं।",
        "mobile_numerology_advanced": "उदाहरण के लिए हर नोटिफिकेशन पर प्रतिक्रिया देने से काम, पैसा और संवाद तीनों दूसरों की तात्कालिकता पर चलने लगते हैं।",
        "mobile_digit_micro_analysis": "उदाहरण के लिए छोटे-छोटे काम शुरू होकर छूटते रहना अक्सर मोबाइल-ट्रिगर और ध्यान-विच्छेद के सूक्ष्म पैटर्न से जुड़ता है।",
        "mobile_energy_forecasting": "उदाहरण के लिए अगले कुछ हफ्तों में देर रात भेजे गए संदेश, जल्दबाज़ी वाले उत्तर या बिना सोचे की गई सहमति असर दिखा सकती है।",
        "name_mobile_alignment": "उदाहरण के लिए ऑनलाइन छवि पेशेवर हो लेकिन जवाब देने का ढंग बिखरा हो, तो बाहरी विश्वसनीयता टूटने लगती है।",
        "dob_name_alignment": "उदाहरण के लिए भीतर से शांत स्वभाव होने पर भी नाम-प्रस्तुति बहुत आक्रामक दिखे तो गलत अपेक्षाएँ बन सकती हैं।",
        "dob_mobile_alignment": "उदाहरण के लिए स्वभाव सोच-समझकर चलने का हो, लेकिन फोन आपको तुरंत निर्णय की आदत में धकेले, तो घर्षण बढ़ता है।",
        "full_system_alignment_score": "उदाहरण के लिए मेहनत के बाद भी पैसा न टिके, इंटरव्यू के बाद ऑफर न आए, या संबंध शुरू होकर स्थिर न हों, तो सिस्टम-घर्षण दिखता है।",
        "strength_vs_risk_matrix": "उदाहरण के लिए तेज़ निर्णय अवसर दिला सकते हैं, लेकिन वही प्रवृत्ति निवेश या उधार में नुकसान भी कर सकती है।",
        "life_area_scores": "उदाहरण के लिए कमाई ठीक होने पर भी खर्च बिखरे हों, या कौशल अच्छा होने पर भी दिशा अस्पष्ट हो, तो स्कोर-संतुलन टूटता है।",
        "mulank_deep_analysis": "उदाहरण के लिए आप शुरुआत तेज़ करते हैं या समापन में मजबूत हैं, यह रोज़मर्रा के काम और जिम्मेदारी उठाने के ढंग में दिखता है।",
        "bhagyank_destiny_roadmap": "उदाहरण के लिए कोई रास्ता तत्काल लाभ दे सकता है, लेकिन अगले 12 महीनों की दिशा बदल दे, तो भाग्यांक की कसौटी वहीं लगती है।",
        "lo_shu_grid_advanced": "उदाहरण के लिए निर्णय, अनुशासन या संवाद की कमी एक ही तरह की रुकावट को कई जगह दोहराती है।",
        "planetary_influence_mapping": "उदाहरण के लिए वही साहस जो अवसर पकड़ता है, गलत समय पर जल्दबाज़ी भी बन सकता है।",
        "current_planetary_phase": "उदाहरण के लिए यह समय नई शुरुआत का हो सकता है, लेकिन बिना समीक्षा की गई गति उल्टा दबाव बढ़ा सकती है।",
        "upcoming_transit_highlights": "उदाहरण के लिए भुगतान, यात्रा, दस्तावेज़ या फॉलो-अप जैसे छोटे मोड़ मिलकर अगले परिणाम बदल सकते हैं।",
        "personal_year_analysis": "उदाहरण के लिए यह वर्ष विस्तार का नहीं बल्कि मरम्मत का हो, तो बिखरी महत्वाकांक्षा महँगी पड़ सकती है।",
        "monthly_cycle_analysis": "उदाहरण के लिए पहले सप्ताह में योजना, दूसरे में क्रिया, तीसरे में समीक्षा और चौथे में समापन रखने से महीना हल्का चलता है।",
        "critical_decision_windows": "उदाहरण के लिए नौकरी बदलना, बड़ा खर्च, साझेदारी या रिश्ता तय करना सही समय पर ही सही निर्णय बनता है।",
        "wealth_cycle_analysis": "उदाहरण के लिए छोटी खरीद, देर से भुगतान, बिना तुलना के खर्च या भावनात्मक लेन-देन नकदी को सबसे ज्यादा कमजोर कर सकते हैं।",
        "career_growth_timeline": f"उदाहरण के लिए {occupation} में मेहनत के बाद भी परिणाम न बढ़ें तो समस्या कौशल नहीं, बल्कि गलत चरण में गलत अपेक्षा हो सकती है।",
        "relationship_timing_patterns": f"उदाहरण के लिए {relationship_status} में सही बात भी गलत समय पर कही जाए तो दूरी बढ़ सकती है।",
        "dynamic_lucky_numbers": "उदाहरण के लिए तारीख, मीटिंग स्लॉट या भुगतान-दिन के कुछ संयोजन काम को सहज बनाते हैं, कुछ उसे बोझिल।",
        "situational_caution_numbers": f"उदाहरण के लिए {challenge_text} के समय कुछ दिन या संख्या-संयोजन जल्दबाज़ी, गलती या पछतावे को बढ़ा सकते हैं।",
        "neutral_number_strategy_usage": "उदाहरण के लिए तटस्थ अंक छोटे, नियमित और कम-जोखिम कामों में स्थिर बैकअप की तरह उपयोगी रहते हैं।",
        "color_strategy": "उदाहरण के लिए कार्य-टेबल, कपड़े, मोबाइल वॉलपेपर या प्रस्तुति स्लाइड का रंग मानसिक तापमान बदल सकता है।",
        "energy_objects_recommendation": "उदाहरण के लिए कार्य-डेस्क, बैग या निजी कार्यस्थान में चुनी गई ऊर्जा-वस्तु आपको तय आदत की याद दिला सकती है।",
        "advanced_remedies_engine": "उदाहरण के लिए अनुशासन की समस्या हो तो समय-ब्लॉक मदद करता है, जबकि ध्यान-समस्या हो तो डिजिटल विघ्न कम करना अधिक उपयोगी होता है।",
        "business_brand_naming": f"उदाहरण के लिए {business_name} जैसा नाम याद रह सकता है, पर बाजार में भरोसे, स्पष्टता और श्रेणी-संकेत की कसौटी अलग होती है।",
        "signature_energy_analysis": "उदाहरण के लिए अनुबंध, आवेदन या औपचारिक स्वीकृति के समय हस्ताक्षर आपकी मौन निर्णय-टोन को सामने लाते हैं।",
        "mobile_optimization_strategy": "उदाहरण के लिए खरीद, उत्तर, कॉल-बैक और डीप-वर्क के लिए अलग मोबाइल-विंडो रखने से प्रतिक्रिया-थकान घटती है।",
        "life_strategy_recommendations": f"उदाहरण के लिए {goals} पाने की कोशिश में सब कुछ एक साथ सुधारना अक्सर योजना को बोझ बना देता है।",
        "priority_action_plan": "उदाहरण के लिए 7 दिन, 30 दिन और 90 दिन के तीन अलग कदम रखने से प्रगति दिखाई भी देती है और टिकती भी है।",
        "risk_alerts_and_mitigation": "उदाहरण के लिए बिना हिसाब खर्च, बिना तैयारी हाँ, या गलत समय की बातचीत छोटी गलती से नियम बन सकती है।",
        "premium_summary_narrative": "उदाहरण के लिए एक गलत आदत रोकना और एक सही दिनचर्या जोड़ना कई बार पूरे सिस्टम को मोड़ देता है।",
    }
    return explicit.get(
        key,
        f"उदाहरण के लिए {goals} और {challenge_text} से जुड़ी छोटी रोज़मर्रा की स्थितियाँ ही बड़े पैटर्न को सबसे पहले सामने लाती हैं।",
    )


def _premium_topic_implication_line(*, key: str, ctx: Dict[str, Any]) -> str:
    explicit = {
        "advanced_name_numerology": "नाम की ध्वनि का असर सबसे पहले परिचय, भरोसे और औपचारिक संवाद की शुरुआत पर पड़ता है।",
        "karmic_name_analysis": "यह पैटर्न बार-बार उसी जगह नुकसान करता है जहाँ व्यक्ति खुद को कम करके पेश करता है या बात को लंबी सफाई में बदल देता है।",
        "planetary_name_support_mapping": "नाम-सहयोग वहाँ सबसे उपयोगी होता है जहाँ बोलना, लिखना या नेतृत्व की उपस्थिति साथ में चाहिए।",
        "multi_name_correction_options": "अलग-अलग मंचों पर अलग नाम-रूप भरोसे की निरंतरता तोड़ देते हैं और पहचान को धुंधला करते हैं।",
        "name_optimization_scoring": "स्कोर का अर्थ केवल अंक नहीं, बल्कि यह है कि अवसर के समय आपका नाम कितना स्पष्ट और यादगार लगता है।",
        "prefix_suffix_advanced_logic": "छोटे नाम-रूप बदलाव औपचारिकता, दूरी और अधिकार की ध्वनि को तुरंत बदल सकते हैं।",
        "mobile_numerology_advanced": "मोबाइल-आधारित आदतें तब महंगी पड़ती हैं जब वे दिन की प्राथमिकता को दूसरों की तात्कालिकता में बदल दें।",
        "mobile_digit_micro_analysis": "सूक्ष्म ट्रिगर वही जगह है जहाँ ध्यान टूटता है और अधूरे काम रोज़ की आदत बन जाते हैं।",
        "mobile_energy_forecasting": "डिजिटल समय-चूक का असर सबसे पहले संदेश, भुगतान, जवाब और सहमति जैसे छोटे निर्णयों में दिखाई देता है।",
        "name_mobile_alignment": "यह मेल बताता है कि घोषित पहचान और वास्तविक प्रतिक्रिया-शैली एक-दूसरे को मजबूत कर रही हैं या कमजोर।",
        "dob_name_alignment": "भीतर की प्रकृति और बाहर की प्रस्तुति में अंतर बढ़े तो गलत भूमिका और गलत अपेक्षा पैदा होती है।",
        "dob_mobile_alignment": "स्वभाव की प्राकृतिक लय अगर फोन की त्वरित आदतों से टकराए तो निर्णय की गुणवत्ता गिरती है।",
        "full_system_alignment_score": "कमजोरी हमेशा क्षमता की कमी नहीं होती; कई बार असली समस्या अलग-अलग प्रणालियों का आपसी घर्षण होती है।",
        "strength_vs_risk_matrix": "यही पेज दिखाता है कि कौन-सा गुण सही परिस्थिति में लाभ देता है और गलत परिस्थिति में घाटा बन जाता है।",
        "life_area_scores": "जहाँ स्कोर नीचे जाता है, वहाँ या तो ऊर्जा रिस रही है या प्राथमिकता गलत जगह अटकी हुई है।",
        "current_planetary_phase": "वर्तमान चरण का असर गति, दबाव और निर्णय-स्वर पर पड़ता है; इसलिए प्रतिक्रिया से अधिक लय को पढ़ना ज़रूरी है।",
        "upcoming_transit_highlights": "आगामी बदलाव अक्सर बड़ी घटना से पहले छोटे संकेत, देरी और अवसर-खिड़कियों के रूप में दिखाई देते हैं।",
        "personal_year_analysis": "वार्षिक थीम बताती है कि इस साल कौन-सी दिशा प्रतिफल देगी और कौन-सी जल्दबाज़ी महंगी भूल बन सकती है।",
        "monthly_cycle_analysis": "महीने की लय समझने से साफ़ होता है कि कब धक्का देना है, कब संभालना है और कब समीक्षा करनी है।",
        "critical_decision_windows": "सही निर्णय भी गलत समय पर लिया जाए तो उसका असर कमजोर पड़ सकता है; इस पेज का केंद्र यही समय-गुणवत्ता है।",
        "wealth_cycle_analysis": "धन की स्थिति सिर्फ कमाई से नहीं, बल्कि खर्च की दिशा, जवाबदेही और निर्णय-समय से भी बनती है।",
        "career_growth_timeline": "करियर की प्रगति अक्सर चरणों में खुलती है; जल्दीबाज़ी से क्रम टूटता है और अवसर बिखरते हैं।",
        "relationship_timing_patterns": "संबंधों में समस्या केवल भावना की नहीं, अक्सर गलत समय पर बातचीत या गलत गति की होती है।",
        "dynamic_lucky_numbers": "शुभ अंक तभी उपयोगी हैं जब वे समय, शुरुआत और दोहराए जाने वाले निर्णयों में सहज समर्थन दें।",
        "situational_caution_numbers": "सावधानी अंक वहीं पहचाने जाते हैं जहाँ एक ही तरह की गलती बार-बार दोहराई जाने लगती है।",
        "neutral_number_strategy_usage": "तटस्थ अंक शोर घटाने और बिना अतिरिक्त दबाव के स्थिर दिनचर्या बनाने में अधिक उपयोगी होते हैं।",
        "color_strategy": "दृश्य वातावरण सीधे ध्यान, मनोदशा और कार्य-तत्परता को प्रभावित करता है; रंग यहाँ व्यवहारिक उपकरण हैं।",
        "energy_objects_recommendation": "वस्तुएँ तभी सहायक होती हैं जब वे स्थान, आदत और उद्देश्य के साथ मेल खाएँ; केवल प्रतीक पर्याप्त नहीं होता।",
        "advanced_remedies_engine": "उपाय का मूल्य तभी है जब वह समस्या के प्रकार, समय और अनुशासन से जुड़कर व्यवहार बदल सके।",
        "business_brand_naming": "ब्रांड-नाम का असर बाजार में पहचान, स्मरण और पहली विश्वसनीयता पर पड़ता है।",
        "signature_energy_analysis": "हस्ताक्षर की रेखा व्यक्ति की उपस्थिति, समाप्ति-शैली और औपचारिक आत्मविश्वास का दृश्य संकेत बनती है।",
        "mobile_optimization_strategy": "मोबाइल रणनीति का अर्थ डिवाइस बदलना नहीं, बल्कि उपयोग-नियम बदलकर ध्यान और प्रतिक्रिया की लागत घटाना है।",
        "life_strategy_recommendations": "रणनीति तभी काम करती है जब प्राथमिकताएँ एक-दूसरे से टकराने के बजाय क्रम में चलें।",
        "priority_action_plan": "यहाँ असली मूल्य उसी क्रम में है जिसमें छोटे कदम अगले सात दिनों की दिशा तय करते हैं।",
        "risk_alerts_and_mitigation": "जोखिम वही है जो आदत बनकर नुकसान दे; निवारण का काम उसे नियम बनने से पहले रोकना है।",
        "premium_summary_narrative": "समापन का मूल्य तब बनता है जब पूरी रिपोर्ट एक स्पष्ट दिशा, एक गलती-निरोध और एक अगले कदम में बदल जाए।",
    }
    if explicit.get(key):
        return explicit[key]
    title = _safe_text(ctx.get("title")) or "यह विषय"
    return f"{title} का व्यावहारिक असर सबसे पहले रोज़मर्रा की आदत, संवाद और निर्णय-गति में दिखाई देता है।"


def _sum_digits_text(value: int) -> str:
    digits = [digit for digit in str(abs(int(value))) if digit.isdigit()]
    return " + ".join(digits) if digits else str(value)


def _reduction_text(value: int) -> str:
    reduced = _reduce_number(value)
    if value == reduced:
        return str(reduced)
    return f"{value} → {_sum_digits_text(value)} = {reduced}"


def _date_digit_total(parsed: datetime) -> int:
    return sum(int(ch) for ch in parsed.strftime("%d%m%Y"))


def _mobile_digits_expression(number: str) -> str:
    digits = [digit for digit in re.findall(r"\d", number)]
    return " + ".join(digits) if digits else "उपलब्ध नहीं"


def _premium_heading_label(key: str, title: str) -> str:
    explicit = {
        "full_identity_profile": "मुख्य पहचान संरचना",
        "core_numbers": "मुख्य अंक",
        "advanced_name_numerology": "नाम अंक",
        "karmic_name_analysis": "कर्मिक नाम पैटर्न",
        "planetary_name_support_mapping": "नाम-समर्थन ग्रह",
        "multi_name_correction_options": "नाम-सुधार आधार",
        "name_optimization_scoring": "नाम अनुकूलन परिणाम",
        "prefix_suffix_advanced_logic": "नाम-रूप प्रभाव",
        "mobile_numerology_advanced": "मोबाइल कंपन",
        "mobile_digit_micro_analysis": "मोबाइल सूक्ष्म पैटर्न",
        "mobile_energy_forecasting": "मोबाइल ऊर्जा परिणाम",
        "name_mobile_alignment": "नाम-मोबाइल सामंजस्य",
        "dob_name_alignment": "जन्म-नाम सामंजस्य",
        "dob_mobile_alignment": "जन्म-मोबाइल सामंजस्य",
        "full_system_alignment_score": "पूर्ण सिस्टम एलाइनमेंट",
        "strength_vs_risk_matrix": "बल-जोखिम परिणाम",
        "life_area_scores": "जीवन-क्षेत्र केंद्र",
        "mulank_deep_analysis": "मूलांक",
        "bhagyank_destiny_roadmap": "भाग्यांक",
        "lo_shu_grid_advanced": "लो-शू ग्रिड परिणाम",
        "planetary_influence_mapping": "प्रमुख ग्रह प्रभाव",
        "current_planetary_phase": "वर्तमान चरण अंक",
        "upcoming_transit_highlights": "आगामी गोचर अंक",
        "personal_year_analysis": "व्यक्तिगत वर्ष",
        "monthly_cycle_analysis": "मासिक चक्र",
        "critical_decision_windows": "निर्णय विंडो संख्या",
        "wealth_cycle_analysis": "धन चक्र अंक",
        "career_growth_timeline": "करियर प्रगति संख्या",
        "relationship_timing_patterns": "संबंध समय अंक",
        "dynamic_lucky_numbers": "शुभ अंक समूह",
        "situational_caution_numbers": "सावधानी अंक समूह",
        "neutral_number_strategy_usage": "तटस्थ अंक समूह",
        "color_strategy": "प्राथमिक रंग परिणाम",
        "energy_objects_recommendation": "प्राथमिक ऊर्जा-वस्तु",
        "advanced_remedies_engine": "प्राथमिक उपाय-कोड",
        "business_brand_naming": "ब्रांड आधार अंक",
        "signature_energy_analysis": "हस्ताक्षर प्रभाव अंक",
        "mobile_optimization_strategy": "मोबाइल रणनीति संख्या",
        "life_strategy_recommendations": "जीवन रणनीति कोड",
        "priority_action_plan": "प्राथमिक कार्य संख्या",
        "risk_alerts_and_mitigation": "जोखिम नियंत्रण अंक",
        "premium_summary_narrative": "समापन सूत्र",
    }
    return explicit.get(key, title)


def _premium_page_formula(
    *,
    key: str,
    title: str,
    full_name: str,
    date_of_birth: Any,
    mobile_number: str,
    mulank: int,
    bhagyank: int,
    destiny: int,
    expression: int,
    name_number: int,
    name_compound: int,
    mobile_total: int,
    mobile_vibration: int,
    personal_year: int,
    strongest_metric: str,
    weakest_metric: str,
    alignment_state: str,
    supportive_numbers: List[Any],
    caution_numbers: List[Any],
    colors: str,
    gemstone: str,
    direction: str,
    day: str,
    planet_hi: str,
) -> tuple[str, List[str]]:
    parsed = _parse_date(date_of_birth)
    day_value = parsed.day if parsed else 0
    month_value = parsed.month if parsed else 0
    current_year = datetime.now(UTC).year
    current_month = datetime.now(UTC).month
    full_name_clean = _safe_text(full_name, "उपलब्ध नहीं")
    label = _premium_heading_label(key, title)
    neutral_numbers = [
        str(num)
        for num in range(1, 10)
        if str(num) not in {str(item) for item in supportive_numbers}
        and str(num) not in {str(item) for item in caution_numbers}
    ]

    if key == "full_identity_profile":
        result = f"मूलांक {mulank}, भाग्यांक {bhagyank}, नाम अंक {name_number} और मोबाइल कंपन {mobile_vibration}"
        calc = [
            f"गणना: जन्म दिन {day_value or 'उपलब्ध नहीं'} → {_sum_digits_text(day_value)} = {mulank or 'उपलब्ध नहीं'}",
            f"पूरी जन्मतिथि { _safe_text(date_of_birth) or 'उपलब्ध नहीं' } → {_reduction_text(_date_digit_total(parsed)) if parsed else 'उपलब्ध नहीं'}",
        ]
        return f"आपकी {label} का मुख्य सूत्र {result} है।", calc
    if key == "core_numbers":
        calc = [
            _format_display_date(date_of_birth),
            f"गणना: {day_value or 'उपलब्ध नहीं'} → {_sum_digits_text(day_value)} = {mulank or 'उपलब्ध नहीं'}",
        ]
        return f"आपका {label} = {mulank} है।", calc
    if key in PREMIUM_NAME_KEYS:
        calc = [
            f"गणना: नाम {full_name_clean} → नाम योग {name_compound or name_number or 'उपलब्ध नहीं'}",
            f"{_reduction_text(name_compound or name_number) if (name_compound or name_number) else 'नाम अंक उपलब्ध नहीं'}",
        ]
        result_map = {
            "karmic_name_analysis": f"नाम अंक {name_number}",
            "planetary_name_support_mapping": planet_hi or f"नाम अंक {name_number}",
            "multi_name_correction_options": f"नाम अंक {name_number}",
            "name_optimization_scoring": f"नाम अंक {name_number}",
            "prefix_suffix_advanced_logic": f"नाम अंक {name_number}",
        }
        return f"आपका {label} = {result_map.get(key, f'नाम अंक {name_number}')} है।", calc
    if key in PREMIUM_ALIGNMENT_KEYS:
        if key == "life_area_scores":
            calc = [
                f"गणना: सर्वाधिक स्कोर = {strongest_metric}",
                f"कमज़ोर स्कोर = {weakest_metric}",
            ]
            return f"आपका {label} = {strongest_metric} है।", calc
        if key == "strength_vs_risk_matrix":
            calc = [
                f"गणना: सर्वोच्च बल = {strongest_metric}",
                f"जोखिम बिंदु = {weakest_metric}",
            ]
            return f"आपका {label} = {strongest_metric} बनाम {weakest_metric} है।", calc
        if key == "dob_name_alignment":
            calc = [
                f"गणना: मूलांक {mulank} + नाम अंक {name_number}",
                f"मेल परिणाम = {alignment_state}",
            ]
        elif key == "dob_mobile_alignment":
            calc = [
                f"गणना: मूलांक {mulank} + मोबाइल कंपन {mobile_vibration}",
                f"मेल परिणाम = {alignment_state}",
            ]
        else:
            calc = [
                f"गणना: मूलांक {mulank} + भाग्यांक {bhagyank} + नाम अंक {name_number} + मोबाइल कंपन {mobile_vibration}",
                f"मेल परिणाम = {alignment_state}",
            ]
        return f"आपका {label} = {alignment_state} है।", calc
    if key in PREMIUM_MOBILE_KEYS:
        mobile_reduction = _reduction_text(mobile_total) if mobile_total else f"मोबाइल कंपन {mobile_vibration or 'उपलब्ध नहीं'}"
        calc = [
            f"गणना: मोबाइल {mobile_number or 'उपलब्ध नहीं'} → {_mobile_digits_expression(mobile_number)} = {mobile_total or 'उपलब्ध नहीं'}",
            mobile_reduction,
        ]
        result_map = {
            "mobile_digit_micro_analysis": f"प्रमुख कंपन {mobile_vibration}",
        }
        return f"आपका {label} = {result_map.get(key, f'मोबाइल कंपन {mobile_vibration}')} है।", calc
    if key == "mulank_deep_analysis":
        return (
            f"आपका {label} = {mulank} है।",
            [
                f"गणना: जन्म तिथि {day_value or 'उपलब्ध नहीं'} → {_sum_digits_text(day_value)} = {mulank or 'उपलब्ध नहीं'}",
                f"मूलांक {mulank} आपकी स्वाभाविक प्रतिक्रिया और दैनिक निर्णय-लय का अंक है।",
            ],
        )
    if key == "bhagyank_destiny_roadmap":
        return (
            f"आपका {label} = {bhagyank} है।",
            [
                f"गणना: पूरी जन्मतिथि { _safe_text(date_of_birth) or 'उपलब्ध नहीं' } → {_reduction_text(_date_digit_total(parsed)) if parsed else 'उपलब्ध नहीं'}",
                f"भाग्यांक {bhagyank} दीर्घकालीन दिशा और जीवन-दिशा का अंक है।",
            ],
        )
    if key == "lo_shu_grid_advanced":
        missing_text = ", ".join(str(item) for item in []) or "रिक्त स्थान"
        calc = [
            f"गणना: जन्मतिथि { _safe_text(date_of_birth) or 'उपलब्ध नहीं' } के अंक लो-शू ग्रिड में रखे जाते हैं।",
            f"मुख्य आधार: मूलांक {mulank}, भाग्यांक {bhagyank}, नाम अंक {name_number}",
        ]
        return f"आपका {label} = ग्रिड-आधारित संरचना विश्लेषण है।", calc
    if key == "planetary_influence_mapping":
        calc = [
            f"गणना: भाग्यांक {bhagyank} + नाम अंक {name_number}",
            f"प्रमुख ग्रह प्रभाव = {planet_hi or 'उपलब्ध नहीं'}",
        ]
        return f"आपका {label} = {planet_hi or 'उपलब्ध नहीं'} है।", calc
    if key == "current_planetary_phase":
        phase_number = _reduce_number((personal_year or 0) + (bhagyank or 0))
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + भाग्यांक {bhagyank} = {(personal_year or 0) + (bhagyank or 0)}",
            f"{(personal_year or 0) + (bhagyank or 0)} → {_sum_digits_text((personal_year or 0) + (bhagyank or 0))} = {phase_number}",
        ]
        return f"आपका {label} = {phase_number} है।", calc
    if key == "upcoming_transit_highlights":
        transit_number = _reduce_number((personal_year or 0) + current_month)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + वर्तमान महीना {current_month} = {(personal_year or 0) + current_month}",
            f"{(personal_year or 0) + current_month} → {_sum_digits_text((personal_year or 0) + current_month)} = {transit_number}",
        ]
        return f"आपका {label} = {transit_number} है।", calc
    if key == "personal_year_analysis":
        total = (day_value or 0) + (month_value or 0) + current_year
        calc = [
            f"गणना: जन्म दिन {day_value or 0} + जन्म महीना {month_value or 0} + वर्ष {current_year} = {total} → {_sum_digits_text(total)} = {personal_year}",
            f"व्यक्तिगत वर्ष {personal_year} इस वर्ष की केंद्रीय थीम और दिशा को सक्रिय करता है।",
        ]
        return f"आपका {label} = {personal_year} है।", calc
    if key == "monthly_cycle_analysis":
        monthly_cycle = _reduce_number((personal_year or 0) + current_month)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + महीना {current_month} = {(personal_year or 0) + current_month} → {_sum_digits_text((personal_year or 0) + current_month)} = {monthly_cycle}",
            f"मासिक चक्र {monthly_cycle} इस महीने की गति, थकान और समीक्षा-बिंदु को तय करता है।",
        ]
        return f"आपका {label} = {monthly_cycle} है।", calc
    if key == "critical_decision_windows":
        decision_code = _reduce_number((personal_year or 0) + current_month + (mulank or 0))
        total = (personal_year or 0) + current_month + (mulank or 0)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + महीना {current_month} + मूलांक {mulank} = {total} → {_sum_digits_text(total)} = {decision_code}",
            f"निर्णय विंडो संख्या {decision_code} बताती है कि अभी दबाव में फैसला लेना है या ठहरकर।",
        ]
        return f"आपका {label} = {decision_code} है।", calc
    if key == "wealth_cycle_analysis":
        wealth_code = _reduce_number((personal_year or 0) + (bhagyank or 0))
        total = (personal_year or 0) + (bhagyank or 0)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + भाग्यांक {bhagyank} = {total} → {_sum_digits_text(total)} = {wealth_code}",
            f"धन चक्र अंक {wealth_code} आय, रोकड़ और खर्च की दिशा को पढ़ने का आधार है।",
        ]
        return f"आपका {label} = {wealth_code} है।", calc
    if key == "career_growth_timeline":
        career_code = _reduce_number((destiny or 0) + (personal_year or 0))
        total = (destiny or 0) + (personal_year or 0)
        calc = [
            f"गणना: डेस्टिनी अंक {destiny} + व्यक्तिगत वर्ष {personal_year} = {total} → {_sum_digits_text(total)} = {career_code}",
            f"करियर प्रगति संख्या {career_code} बताती है कि अभी निर्माण, दृश्यता या विस्तार में कौन-सा चरण चल रहा है।",
        ]
        return f"आपका {label} = {career_code} है।", calc
    if key == "relationship_timing_patterns":
        relation_code = _reduce_number((mulank or 0) + (personal_year or 0))
        total = (mulank or 0) + (personal_year or 0)
        calc = [
            f"गणना: मूलांक {mulank} + व्यक्तिगत वर्ष {personal_year} = {total} → {_sum_digits_text(total)} = {relation_code}",
            f"संबंध समय अंक {relation_code} बताता है कि अभी संवाद, दूरी या स्पष्टता में कौन-सी लय सक्रिय है।",
        ]
        return f"आपका {label} = {relation_code} है।", calc
    if key == "dynamic_lucky_numbers":
        calc = [
            f"गणना: मूलांक {mulank}, भाग्यांक {bhagyank}, मोबाइल कंपन {mobile_vibration}",
            f"सहायक समूह = {_join_numbers(supportive_numbers, default='उपलब्ध नहीं')}",
        ]
        return f"आपका {label} = {_join_numbers(supportive_numbers, default='उपलब्ध नहीं')} है।", calc
    if key == "situational_caution_numbers":
        calc = [
            f"गणना: चुनौती-टकराव अंक = {_join_numbers(caution_numbers, default='उपलब्ध नहीं')}",
            f"आधार: मूलांक {mulank}, भाग्यांक {bhagyank}, मोबाइल कंपन {mobile_vibration}",
        ]
        return f"आपका {label} = {_join_numbers(caution_numbers, default='उपलब्ध नहीं')} है।", calc
    if key == "neutral_number_strategy_usage":
        calc = [
            f"गणना: 1-9 में से सहायक और सावधानी अंक हटाने पर तटस्थ समूह बचता है।",
            f"तटस्थ समूह = {', '.join(neutral_numbers) if neutral_numbers else 'उपलब्ध नहीं'}",
        ]
        return f"आपका {label} = {', '.join(neutral_numbers) if neutral_numbers else 'उपलब्ध नहीं'} है।", calc
    if key == "color_strategy":
        primary_color = colors.split(",")[0].strip() if colors else "उपलब्ध नहीं"
        calc = [
            f"गणना: प्रमुख ग्रह {planet_hi or 'उपलब्ध नहीं'} + मोबाइल कंपन {mobile_vibration}",
            f"प्राथमिक रंग = {primary_color}",
        ]
        return f"आपका {label} = {primary_color} है।", calc
    if key == "energy_objects_recommendation":
        result = gemstone if gemstone and gemstone != "उपलब्ध नहीं" else day
        calc = [
            f"गणना: दिशा {direction or 'उपलब्ध नहीं'} + दिन {day or 'उपलब्ध नहीं'}",
            f"ऊर्जा-वस्तु आधार = {result or 'उपलब्ध नहीं'}",
        ]
        return f"आपकी {label} = {result or 'उपलब्ध नहीं'} है।", calc
    if key == "advanced_remedies_engine":
        remedy_code = _reduce_number((personal_year or 0) + (mobile_vibration or 0) + (mulank or 0))
        total = (personal_year or 0) + (mobile_vibration or 0) + (mulank or 0)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + मोबाइल कंपन {mobile_vibration} + मूलांक {mulank} = {total}",
            f"{total} → {_sum_digits_text(total)} = {remedy_code}",
        ]
        return f"आपका {label} = {remedy_code} है।", calc
    if key == "business_brand_naming":
        calc = [
            f"गणना: नाम योग {name_compound or name_number or 'उपलब्ध नहीं'}",
            f"{_reduction_text(name_compound or name_number) if (name_compound or name_number) else 'ब्रांड अंक उपलब्ध नहीं'}",
        ]
        return f"आपका {label} = {name_number or 'उपलब्ध नहीं'} है।", calc
    if key == "signature_energy_analysis":
        calc = [
            f"गणना: नाम अंक {name_number} + एक्सप्रेशन अंक {expression} = {(name_number or 0) + (expression or 0)}",
            f"{(name_number or 0) + (expression or 0)} → {_sum_digits_text((name_number or 0) + (expression or 0))} = {_reduce_number((name_number or 0) + (expression or 0))}",
        ]
        return f"आपका {label} = {_reduce_number((name_number or 0) + (expression or 0))} है।", calc
    if key == "mobile_optimization_strategy":
        mobile_reduction = _reduction_text(mobile_total) if mobile_total else f"मोबाइल कंपन {mobile_vibration or 'उपलब्ध नहीं'}"
        calc = [
            f"गणना: मोबाइल {mobile_number or 'उपलब्ध नहीं'} → {_mobile_digits_expression(mobile_number)} = {mobile_total or 'उपलब्ध नहीं'}",
            mobile_reduction,
        ]
        return f"आपकी {label} = {mobile_vibration or 'उपलब्ध नहीं'} है।", calc
    if key == "life_strategy_recommendations":
        strategy_code = _reduce_number((mulank or 0) + (bhagyank or 0) + (personal_year or 0))
        total = (mulank or 0) + (bhagyank or 0) + (personal_year or 0)
        calc = [
            f"गणना: मूलांक {mulank} + भाग्यांक {bhagyank} + व्यक्तिगत वर्ष {personal_year} = {total}",
            f"{total} → {_sum_digits_text(total)} = {strategy_code}",
        ]
        return f"आपका {label} = {strategy_code} है।", calc
    if key == "priority_action_plan":
        action_code = _reduce_number((personal_year or 0) + (mobile_vibration or 0))
        total = (personal_year or 0) + (mobile_vibration or 0)
        calc = [
            f"गणना: व्यक्तिगत वर्ष {personal_year} + मोबाइल कंपन {mobile_vibration} = {total}",
            f"{total} → {_sum_digits_text(total)} = {action_code}",
        ]
        return f"आपकी {label} = {action_code} है।", calc
    if key == "risk_alerts_and_mitigation":
        risk_code = _reduce_number((mulank or 0) + (mobile_vibration or 0) + (personal_year or 0))
        total = (mulank or 0) + (mobile_vibration or 0) + (personal_year or 0)
        calc = [
            f"गणना: मूलांक {mulank} + मोबाइल कंपन {mobile_vibration} + व्यक्तिगत वर्ष {personal_year} = {total}",
            f"{total} → {_sum_digits_text(total)} = {risk_code}",
        ]
        return f"आपका {label} = {risk_code} है।", calc
    if key == "premium_summary_narrative":
        summary_code = _reduce_number((mulank or 0) + (bhagyank or 0) + (name_number or 0) + (mobile_vibration or 0))
        total = (mulank or 0) + (bhagyank or 0) + (name_number or 0) + (mobile_vibration or 0)
        calc = [
            f"गणना: मूलांक {mulank} + भाग्यांक {bhagyank} + नाम अंक {name_number} + मोबाइल कंपन {mobile_vibration} = {total}",
            f"{total} → {_sum_digits_text(total)} = {summary_code}",
        ]
        return f"आपका {label} = {summary_code} है।", calc
    return f"आपका {label} = {mulank or bhagyank or name_number or mobile_vibration or 'उपलब्ध नहीं'} है।", [
        f"गणना: मूलांक {mulank}, भाग्यांक {bhagyank}, नाम अंक {name_number}, मोबाइल कंपन {mobile_vibration}",
        "यह परिणाम आपकी सक्रिय अंक-संरचना से लिया गया है।",
    ]


def _heading_specific_premium_lines(
    *,
    key: str,
    mulank: int,
    bhagyank: int,
    name_number: int,
    name_compound: int,
    mobile_total: int,
    mobile_vibration: int,
    alignment_state: str,
    strongest_metric: str,
    weakest_metric: str,
    supportive_numbers: List[Any],
    caution_numbers: List[Any],
    colors: str,
    gemstone: str,
    direction: str,
    day: str,
    planet_hi: str,
    personal_year: int,
    loshu_grid: Dict[str, Any],
) -> List[str] | None:
    mulank_trait = NUMBER_TRAITS_HI.get(mulank, {"strength": "स्वाभाविक दिशा", "risk": "बिखराव"})
    bhagyank_trait = NUMBER_TRAITS_HI.get(bhagyank, {"strength": "दिशा", "risk": "भटकाव"})
    name_trait = NUMBER_TRAITS_HI.get(name_number, {"strength": "प्रभाव", "risk": "अस्पष्टता"})
    mobile_trait = NUMBER_TRAITS_HI.get(mobile_vibration, {"strength": "संचार लय", "risk": "अव्यवस्थित प्रतिक्रिया"})
    support_text = _join_numbers(supportive_numbers, default="उपलब्ध नहीं")
    caution_text = _join_numbers(caution_numbers, default="उपलब्ध नहीं")
    present_text = _join_numbers(_safe_list(loshu_grid.get("present_numbers")), default="उपलब्ध नहीं")
    missing_text = _join_numbers(_safe_list(loshu_grid.get("missing_numbers")), default="उपलब्ध नहीं")
    repeating_text = _join_numbers(_safe_list(loshu_grid.get("repeating_numbers")), default="कोई दोहराव नहीं")

    if key == "full_identity_profile":
        return [
            f"यह प्रोफ़ाइल मूलांक {mulank}, भाग्यांक {bhagyank}, नाम अंक {name_number} और मोबाइल कंपन {mobile_vibration} को एक ही पहचान-सूत्र में पढ़ती है।",
            f"मूलांक {mulank} आपकी त्वरित प्रतिक्रिया बताता है, जबकि भाग्यांक {bhagyank} वही ऊर्जा किस दीर्घकालिक दिशा में टिकेगी, यह स्पष्ट करता है।",
            "व्यावहारिक कदम: परिचय, प्रोफ़ाइल-भाषा और रोज़मर्रा की प्रतिक्रिया को एक ही स्थिर पहचान के अनुरूप रखें।",
            f"नाम अंक {name_number} सार्वजनिक छवि बनाता है और मोबाइल कंपन {mobile_vibration} आपकी प्रतिक्रिया-गति को प्रभावित करता है; इसलिए बाहरी छवि और व्यवहार दोनों साथ पढ़ने पड़ते हैं।",
            f"आपकी सबसे मजबूत दिशा {strongest_metric} है, जबकि {weakest_metric} वह क्षेत्र है जहाँ प्रोफ़ाइल की असमानता तुरंत दिखाई दे सकती है।",
        ]
    if key == "core_numbers":
        return [
            f"मूलांक {mulank} आपकी पहली प्रतिक्रिया, काम शुरू करने की शैली और व्यक्तिगत स्वभाव का मुख्य अंक है।",
            f"इस मूलांक का सकारात्मक पक्ष {mulank_trait['strength']} है; इसलिए विचार, भाषा और पहल की शुरुआती शैली में यही अंक सबसे पहले दिखता है।",
            f"असंतुलन में {mulank_trait['risk']} बढ़ सकती है, जबकि भाग्यांक {bhagyank} इसी ऊर्जा को दीर्घकालिक दिशा और जिम्मेदारी देता है।",
            f"करियर, धन और संबंधों में त्वरित फैसला मूलांक {mulank} से आता है; इसलिए जल्दबाज़ी या रचनात्मकता, दोनों का पहला संकेत यहीं से पढ़ा जाता है।",
            "व्यावहारिक कदम: बड़ा उत्तर देने से पहले 3 गहरी साँस लें और फिर वही निर्णय चुनें जो अगले 24 घंटे तक भी स्थिर लगे।",
        ]
    if key == "advanced_name_numerology":
        return [
            f"नाम अंक {name_number} आपके परिचय, सार्वजनिक छवि और लोगों पर पड़ने वाले पहले प्रभाव का मुख्य संकेतक है।",
            f"नाम योग {name_compound or name_number} से निकला यह अंक भाषा की टोन, भरोसे की गुणवत्ता और पहचान की स्पष्टता तय करता है।",
            f"इस अंक का मजबूत पक्ष {name_trait['strength']} है; असंतुलन में {name_trait['risk']} आ सकती है, इसलिए नाम की प्रस्तुति बहुत मायने रखती है।",
            f"सार्वजनिक छवि, संचार और करियर अवसर तीनों पर नाम अंक {name_number} असर डालता है; बदलती वर्तनी या बदलती प्रस्तुति उसका लाभ कम कर देती है।",
            "व्यावहारिक कदम: रिज़्यूमे, प्रोफ़ाइल नाम, ईमेल हस्ताक्षर और विज़िटिंग कार्ड में एक ही स्थिर नाम-रूप रखें।",
        ]
    if key == "mobile_numerology_advanced":
        return [
            f"मोबाइल अंक {mobile_vibration} आपके जवाब देने के ढंग, नोटिफिकेशन आदतों और व्यवहारिक प्रतिक्रिया-लय को प्रभावित करता है।",
            f"मोबाइल योग {mobile_total} से निकला यह कंपन बताता है कि डिजिटल संपर्क आपके निर्णय, ध्यान और संचार पर कैसा असर डालता है।",
            f"इस अंक का मजबूत पक्ष {mobile_trait['strength']} है, लेकिन दबाव में {mobile_trait['risk']} बढ़ सकती है और आप हर संकेत पर तुरंत प्रतिक्रिया देने लगते हैं।",
            f"मोबाइल कंपन {mobile_vibration} का असर फोकस, जवाब देने की गति और डिजिटल थकान पर साफ़ दिखाई देता है; इसलिए इसे व्यवहारिक अंक की तरह पढ़ना उपयोगी है।",
            "व्यावहारिक कदम: नोटिफिकेशन जाँचने के लिए 3 तय स्लॉट रखें और बाकी समय मोबाइल को निर्णय-चालक नहीं, केवल साधन बनाएँ।",
        ]
    if key == "life_area_scores":
        return [
            "जीवन-क्षेत्र स्कोर बताते हैं कि आपकी ऊर्जा इस समय कहाँ सबसे अच्छी तरह काम कर रही है और कहाँ सबसे ज्यादा रिसाव हो रहा है।",
            f"इस रिपोर्ट में {strongest_metric} आपका सबसे समर्थ क्षेत्र है, जबकि {weakest_metric} वह हिस्सा है जहाँ अभी अतिरिक्त ध्यान चाहिए।",
            "स्कोर को भाग्य का अंतिम फैसला नहीं, बल्कि व्यवहार-आधारित संकेत मानें; कम स्कोर वाले क्षेत्र में अक्सर रूटीन, समय या प्रतिक्रिया की समस्या छिपी रहती है।",
            f"जब कमजोर क्षेत्र सुधरता है, तो बाकी मजबूत क्षेत्र भी बेहतर परिणाम देने लगते हैं; इसलिए {weakest_metric} पर छोटा सुधार भी बड़ा प्रभाव बना सकता है।",
            "व्यावहारिक कदम: अगले 14 दिनों तक सिर्फ सबसे कमजोर क्षेत्र के लिए एक मापनीय आदत तय करें और रोज़ उसे टिक-मार्क करें।",
        ]
    if key == "mulank_deep_analysis":
        return [
            f"मूलांक {mulank} बताता है कि आप रोज़मर्रा के निर्णय, प्रतिक्रिया और शुरुआत किस लय में करते हैं।",
            f"इस अंक की मुख्य शक्ति {mulank_trait['strength']} है, इसलिए सामान्य परिस्थितियों में आपका स्वाभाविक प्रभाव खुला, तेज़ और पहचानने योग्य रहता है।",
            f"दबाव की स्थिति में {mulank_trait['risk']} बढ़ सकती है; यही कारण है कि अधूरे काम, टलते फैसले या असमान रफ्तार मूलांक असंतुलन का संकेत बनते हैं।",
            f"करियर में मूलांक {mulank} पहल और प्रस्तुति तय करता है, धन में खर्च-निर्णय की तात्कालिकता दिखाता है, और संबंधों में जवाब देने की गुणवत्ता बताता है।",
            "व्यावहारिक कदम: दिन का पहला महत्वपूर्ण काम 25 मिनट के अविचल समय-ब्लॉक में शुरू करें, ताकि मूलांक की बिखरी ऊर्जा दिशा में बदले।",
        ]
    if key == "bhagyank_destiny_roadmap":
        return [
            f"भाग्यांक {bhagyank} आपके जीवन की दीर्घकालिक दिशा, बड़े चयन और विकास-पथ का केंद्रीय अंक है।",
            f"इस अंक का सकारात्मक पक्ष {bhagyank_trait['strength']} है, इसलिए करियर, संबंध और दीर्घकालिक लक्ष्य इसी दिशा में बेहतर खुलते हैं।",
            f"गलत समय पर निर्णय लेने से {bhagyank_trait['risk']} बढ़ सकता है; इसी वजह से अल्पकालिक लाभ देने वाला रास्ता भी टिकाऊ न लगे।",
            f"भाग्यांक {bhagyank} अवसर चुनने की कसौटी है: कौन-सा काम केवल व्यस्त रखेगा और कौन-सा काम अगले 3 से 5 वर्ष की दिशा बनाएगा।",
            "व्यावहारिक कदम: बड़े निर्णय से पहले लिखें कि यह चुनाव 12 महीनों बाद आपकी भूमिका, आय या जिम्मेदारी को किस दिशा में ले जाएगा।",
        ]
    if key == "lo_shu_grid_advanced":
        return [
            f"लो-शू ग्रिड में उपलब्ध अंक {present_text}, अनुपस्थित अंक {missing_text} और दोहराए गए अंक {repeating_text} आपकी संख्या-संरचना का व्यावहारिक नक्शा बनाते हैं।",
            "उपस्थित अंक स्वाभाविक ताकत दिखाते हैं, अनुपस्थित अंक वे क्षेत्र बताते हैं जहाँ अनुशासन, निर्णय या अभिव्यक्ति को जानबूझकर विकसित करना पड़ता है।",
            "व्यावहारिक कदम: अनुपस्थित अंकों से जुड़े एक व्यवहार को चुनें, जैसे निर्णय-लॉग, समय-ब्लॉक या संवाद-रूटीन, और उसे 21 दिन तक लगातार निभाएँ।",
            f"दोहराए गए अंक जहाँ ऊर्जा को अधिक सक्रिय बनाते हैं, वहीं अनुपस्थित समूह यह दिखाता है कि कौन-सी रुकावट बार-बार उसी पैटर्न में लौट सकती है।",
            f"लो-शू विश्लेषण को मूलांक {mulank} और भाग्यांक {bhagyank} के साथ पढ़ने पर साफ़ होता है कि कौन-सी कमी व्यवहार में, और कौन-सी दिशा-चयन में असर कर रही है।",
        ]
    if key == "planetary_influence_mapping":
        return [
            f"प्रमुख ग्रह प्रभाव {alignment_state} नहीं, बल्कि ग्रह-आधारित ऊर्जा-स्वर से पढ़ा जाता है; यहाँ भाग्यांक {bhagyank} और नाम अंक {name_number} मुख्य आधार हैं।",
            f"ग्रह प्रभाव मैपिंग बताती है कि निर्णय लेते समय आप आदेशात्मक, सहयोगी, विश्लेषणात्मक या सहज शैली में अधिक काम करते हैं।",
            f"यदि भाग्यांक {bhagyank} दीर्घकालिक दिशा देता है, तो नाम अंक {name_number} उसी दिशा को व्यक्त करने का सार्वजनिक तरीका तय करता है।",
            "इसीलिए यह पेज केवल ग्रह-नाम नहीं बताता, बल्कि यह स्पष्ट करता है कि कौन-सी ग्रह-गुणवत्ता आपके चयन, संचार और उपस्थिति में सबसे जल्दी दिखाई देती है।",
        ]
    if key == "wealth_cycle_analysis":
        return [
            "धन चक्र केवल आय नहीं बताता; यह स्पष्ट करता है कि पैसा किस रास्ते आता है, कहाँ रुकता है, और किस पैटर्न से रिसाव बढ़ता है।",
            f"आपके लिए कमजोर क्षेत्र {weakest_metric} का असर वित्तीय निर्णयों पर पड़ सकता है, इसलिए खर्च और देरी दोनों को साथ पढ़ना ज़रूरी है।",
            f"धन-चक्र का सकारात्मक पक्ष यह है कि मजबूत क्षेत्र {strongest_metric} सही अनुशासन मिलने पर कमाई की दिशा को स्थिर कर सकता है।",
            "कमाई, बचत और भुगतान को एक ही तालिका में रखने से साफ़ दिखता है कि वास्तविक समस्या आय की कमी है, समय की ढिलाई है या भावनात्मक खर्च है।",
            "व्यावहारिक कदम: हर सप्ताह तीन कॉलम लिखें - आवश्यक खर्च, टाले गए निर्णय और आवेगपूर्ण खर्च - ताकि नकदी-पैटर्न तुरंत दिखे।",
        ]
    if key == "career_growth_timeline":
        return [
            "करियर विकास टाइमलाइन यह बताती है कि आपकी प्रगति अभी तैयारी, दृश्यता, निर्णायक बातचीत या विस्तार में किस चरण पर खड़ी है।",
            f"करियर को भाग्यांक {bhagyank}, डेस्टिनी अंक और वर्तमान व्यक्तिगत वर्ष {personal_year} के साथ पढ़ने पर सही विकास-क्रम समझ आता है।",
            f"यदि {strongest_metric} मजबूत है लेकिन परिणाम धीमे हैं, तो समस्या क्षमता की नहीं बल्कि गलत चरण में गलत अपेक्षा की हो सकती है।",
            "अच्छी टाइमलाइन वही है जिसमें कौशल, नेटवर्क, प्रस्ताव और परिणाम-रिव्यू अलग-अलग चरणों की तरह ट्रैक किए जाएँ।",
            "व्यावहारिक कदम: अगले 90 दिनों को 30-30 दिन के तीन चरणों में बाँटें - कौशल सुधार, दृश्यता बढ़ाना और निर्णायक बातचीत।",
        ]
    if key == "color_strategy":
        return [
            f"रंग रणनीति में {colors or 'सुझाए गए रंग'} केवल सौंदर्य नहीं, बल्कि मानसिक तापमान, ध्यान और निर्णय की स्थिरता को प्रभावित करते हैं।",
            f"प्रमुख ग्रह {planet_hi or 'उपयुक्त ग्रह'} और मोबाइल कंपन {mobile_vibration} मिलकर बताते हैं कि कौन-से रंग आपको सक्रिय, संतुलित या भारी महसूस करा सकते हैं।",
            "रंगों का असर सबसे ज्यादा कार्य-टेबल, कपड़ों, मोबाइल वॉलपेपर और प्रस्तुति-सामग्री में दिखाई देता है, क्योंकि यही स्थान बार-बार दृष्टि में आते हैं।",
            "अगर ध्यान जल्दी टूटता हो, तो शांत पृष्ठभूमि और सीमित उच्च-ऊर्जा रंग मानसिक स्पष्टता को बेहतर बनाए रखते हैं।",
            "व्यावहारिक कदम: एक प्राथमिक रंग को काम-क्षेत्र में और एक सहायक रंग को कपड़ों या निजी वस्तुओं में नियमित रूप से उपयोग करें।",
        ]
    if key == "energy_objects_recommendation":
        return [
            f"ऊर्जा वस्तु सुझाव में {gemstone or 'सुझाया गया संकेत'} को भाग्य-वस्तु की तरह नहीं, बल्कि व्यवहार को स्थिर करने वाले याद-संकेत की तरह पढ़ना चाहिए।",
            f"दिशा {direction or 'उपयुक्त दिशा'} और दिन {day or 'उपयुक्त दिन'} के साथ जुड़ी वस्तु तब अधिक उपयोगी होती है जब उसका उपयोग किसी तय आदत से जोड़ा जाए।",
            "ऊर्जा-वस्तु का अर्थ यह नहीं कि वह अपने-आप परिणाम देगी; उसका काम है आपको तय अनुशासन, प्रार्थना, समीक्षा या फोकस-रीसेट की याद दिलाना।",
            "एक ही वस्तु को बार-बार अलग-अलग उद्देश्यों में न बाँटें, वरना उसका मनोवैज्ञानिक संकेत कमजोर हो जाता है।",
            "व्यावहारिक कदम: चुनी हुई वस्तु को उसी स्थान पर रखें जहाँ आप दिन की शुरुआत, योजना या महत्वपूर्ण निर्णय करते हैं।",
        ]
    if key == "advanced_remedies_engine":
        return [
            "उन्नत उपाय इंजन का उद्देश्य एक ही उपाय सब पर लगाना नहीं, बल्कि समस्या की श्रेणी के अनुसार सही सुधार-नियम चुनना है।",
            f"मूलांक {mulank}, मोबाइल कंपन {mobile_vibration}, सहायक अंक {support_text} और सावधानी अंक {caution_text} मिलकर बताते हैं कि सुधार कहाँ से शुरू करना चाहिए।",
            "व्यावहारिक कदम: 21 दिन के लिए केवल तीन नियम चुनें - एक समय-नियम, एक संवाद-नियम और एक खर्च या फोकस-नियम - और उन्हें बिना टूटे निभाएँ।",
            "यदि समस्या निर्णय की है तो समय-नियम, यदि संवाद की है तो प्रतिक्रिया-विंडो, यदि धन की है तो खर्च-निगरानी, और यदि दिशा की है तो प्राथमिकता-सूची सबसे प्रभावी उपाय बनते हैं।",
            f"रंग {colors or 'उपयुक्त रंग'}, दिशा {direction or 'उपयुक्त दिशा'} और दिन {day or 'उपयुक्त दिन'} उपाय को बाहरी सहारा देते हैं, लेकिन वास्तविक परिवर्तन व्यवहार-नियम से आता है।",
        ]
    if key == "premium_summary_narrative":
        return [
            f"यह समापन सार मूलांक {mulank}, भाग्यांक {bhagyank}, नाम अंक {name_number} और मोबाइल कंपन {mobile_vibration} को एक ही लागू करने योग्य सूत्र में जोड़ता है।",
            f"आपकी सबसे बड़ी सहायता {strongest_metric} से मिलती है, जबकि {weakest_metric} वह जगह है जहाँ छोटी ढिलाई भी बड़े परिणाम को रोक सकती है।",
            "व्यावहारिक कदम: अगले 21 दिनों के लिए एक स्पष्ट आदत, एक सावधानी नियम और एक समीक्षा-विंडो तय करें, ताकि पूरी रिपोर्ट क्रिया में बदले।",
            "यदि मूल पहचान, सार्वजनिक छवि और रोज़मर्रा की प्रतिक्रिया एक ही दिशा में आ जाएँ, तो पूरी रिपोर्ट का लाभ कई गुना बढ़ जाता है।",
            "सबसे अच्छा सुधार वह है जो ज्ञान बढ़ाने से नहीं, व्यवहार बदलने से दिखे; इसलिए एक समय में एक ही संरचनात्मक बदलाव चुनें।",
        ]
    return None


def _premium_lo_shu_plane_insight(loshu_grid: Dict[str, Any]) -> str:
    grid_rows = loshu_grid.get("grid_rows") if isinstance(loshu_grid, dict) else []
    if not isinstance(grid_rows, list) or len(grid_rows) < 3:
        return "संतुलन की जाँच आवश्यक"
    plane_totals = [
        ("मानसिक तल", sum(_safe_int(value) for value in _safe_list(grid_rows[0]))),
        ("भावनात्मक तल", sum(_safe_int(value) for value in _safe_list(grid_rows[1]))),
        ("व्यावहारिक तल", sum(_safe_int(value) for value in _safe_list(grid_rows[2]))),
    ]
    dominant_plane, dominant_total = max(plane_totals, key=lambda item: item[1])
    if dominant_total <= 0:
        return "संतुलन की जाँच आवश्यक"
    return dominant_plane


def _premium_detail_fields_for_key(
    *,
    key: str,
    numerology_core: Dict[str, Any],
    mulank: int,
    bhagyank: int,
    destiny: int,
    expression: int,
    name_number: int,
    name_compound: int,
    mobile_total: int,
    mobile_vibration: int,
    personal_year: int,
    strongest_metric: str,
    weakest_metric: str,
    alignment_state: str,
    supportive_numbers: List[Any],
    caution_numbers: List[Any],
    colors: str,
    gemstone: str,
    direction: str,
    day: str,
    planet_hi: str,
) -> List[Dict[str, str]]:
    loshu_grid = numerology_core.get("loshu_grid") or {}
    present_text = _join_numbers(_safe_list(loshu_grid.get("present_numbers")), default="उपलब्ध नहीं")
    missing_text = _join_numbers(_safe_list(loshu_grid.get("missing_numbers")), default="उपलब्ध नहीं")
    repeating_text = _join_numbers(_safe_list(loshu_grid.get("repeating_numbers")), default="कोई दोहराव नहीं")
    support_text = _join_numbers(supportive_numbers, default="उपलब्ध नहीं")
    caution_text = _join_numbers(caution_numbers, default="उपलब्ध नहीं")

    explicit = {
        "full_identity_profile": [
            {"label": "पहचान सूत्र", "value": f"मूलांक {mulank} | भाग्यांक {bhagyank}"},
            {"label": "छवि प्रभाव", "value": f"नाम अंक {name_number} | मोबाइल कंपन {mobile_vibration}"},
            {"label": "मुख्य ताकत", "value": strongest_metric},
            {"label": "ध्यान क्षेत्र", "value": weakest_metric},
        ],
        "life_area_scores": [
            {"label": "सर्वाधिक स्कोर", "value": strongest_metric},
            {"label": "सबसे ध्यानयोग्य", "value": weakest_metric},
            {"label": "सिस्टम स्थिति", "value": alignment_state},
            {"label": "सुधार दिशा", "value": f"अगले 14 दिन {weakest_metric}"},
        ],
        "mulank_deep_analysis": [
            {"label": "सकारात्मक पक्ष", "value": NUMBER_TRAITS_HI.get(mulank, {}).get("strength", "उपलब्ध नहीं")},
            {"label": "सावधानी पक्ष", "value": NUMBER_TRAITS_HI.get(mulank, {}).get("risk", "उपलब्ध नहीं")},
            {"label": "करियर असर", "value": "पहल और प्रस्तुति की गुणवत्ता"},
            {"label": "कार्य संकेत", "value": "दिन की पहली प्राथमिकता स्पष्ट रखें"},
        ],
        "bhagyank_destiny_roadmap": [
            {"label": "दीर्घ दिशा", "value": NUMBER_TRAITS_HI.get(bhagyank, {}).get("strength", "उपलब्ध नहीं")},
            {"label": "मुख्य चुनौती", "value": NUMBER_TRAITS_HI.get(bhagyank, {}).get("risk", "उपलब्ध नहीं")},
            {"label": "अवसर पैटर्न", "value": f"व्यक्तिगत वर्ष {personal_year} के साथ दिशा मिलान"},
            {"label": "सफलता नियम", "value": "अल्पकालिक लाभ से अधिक टिकाऊ रास्ता चुनें"},
        ],
        "lo_shu_grid_advanced": [
            {"label": "उपलब्ध अंक", "value": present_text},
            {"label": "अनुपस्थित अंक", "value": missing_text},
            {"label": "दोहराए गए अंक", "value": repeating_text},
            {"label": "प्रधान तल", "value": _premium_lo_shu_plane_insight(loshu_grid)},
        ],
        "wealth_cycle_analysis": [
            {"label": "धन चक्र कोड", "value": _format_number(_reduce_number((personal_year or 0) + (bhagyank or 0)))},
            {"label": "कमाई सहारा", "value": strongest_metric},
            {"label": "रिसाव जोखिम", "value": weakest_metric},
            {"label": "सावधानी अंक", "value": caution_text},
        ],
        "career_growth_timeline": [
            {"label": "प्रगति कोड", "value": _format_number(_reduce_number((destiny or 0) + (personal_year or 0)))},
            {"label": "वर्तमान चरण", "value": "कौशल, दृश्यता और बातचीत का संतुलन"},
            {"label": "मुख्य सहारा", "value": strongest_metric},
            {"label": "90-दिवसीय फोकस", "value": "कौशल सुधार | दृश्यता | निर्णायक बातचीत"},
        ],
        "color_strategy": [
            {"label": "प्राथमिक रंग", "value": (colors.split(",")[0].strip() if colors else "उपलब्ध नहीं")},
            {"label": "सहायक रंग", "value": (", ".join([item.strip() for item in colors.split(",")[1:] if item.strip()]) if colors and "," in colors else "स्थिर तटस्थ रंग")},
            {"label": "उपयोग क्षेत्र", "value": "कार्य-टेबल, कपड़े, वॉलपेपर"},
            {"label": "ग्रह आधार", "value": planet_hi or "उपलब्ध नहीं"},
        ],
        "energy_objects_recommendation": [
            {"label": "मुख्य ऊर्जा वस्तु", "value": gemstone or "उपयुक्त संकेत"},
            {"label": "सक्रिय दिशा", "value": direction or "उपलब्ध नहीं"},
            {"label": "उपयुक्त दिन", "value": day or "उपलब्ध नहीं"},
            {"label": "उपयोग नियम", "value": "उसी स्थान पर रखें जहाँ निर्णय या योजना होती है"},
        ],
        "advanced_remedies_engine": [
            {"label": "उपाय कोड", "value": _format_number(_reduce_number((personal_year or 0) + (mobile_vibration or 0) + (mulank or 0)))},
            {"label": "सहायक अंक", "value": support_text},
            {"label": "सावधानी अंक", "value": caution_text},
            {"label": "21-दिवसीय नियम", "value": "समय, संवाद और खर्च के 3 स्पष्ट नियम"},
        ],
        "premium_summary_narrative": [
            {"label": "मुख्य सूत्र", "value": f"मूलांक {mulank} | भाग्यांक {bhagyank} | नाम अंक {name_number} | मोबाइल {mobile_vibration}"},
            {"label": "सबसे मजबूत ऊर्जा", "value": strongest_metric},
            {"label": "मुख्य सुधार क्षेत्र", "value": weakest_metric},
            {"label": "अगला कदम", "value": "21 दिन एक बदलाव पर निरंतर रहें"},
        ],
    }
    return explicit.get(key, [])


def _premium_density_lines(
    *,
    key: str,
    full_name: str,
    mulank: int,
    bhagyank: int,
    destiny: int,
    name_number: int,
    name_compound: int,
    mobile_total: int,
    mobile_vibration: int,
    personal_year: int,
    strongest_metric: str,
    weakest_metric: str,
    alignment_state: str,
    supportive_numbers: List[Any],
    caution_numbers: List[Any],
    colors: str,
    gemstone: str,
    direction: str,
    day: str,
    planet_hi: str,
) -> List[str]:
    support_text = _join_numbers(supportive_numbers, default="उपलब्ध नहीं")
    caution_text = _join_numbers(caution_numbers, default="उपलब्ध नहीं")
    color_text = colors or "उपलब्ध नहीं"
    gem_text = gemstone or "उपलब्ध नहीं"
    direction_text = direction or "उपलब्ध नहीं"
    day_text = day or "उपलब्ध नहीं"
    planet_text = planet_hi or "उपलब्ध नहीं"
    name_text = _safe_text(full_name, "नाम")

    explicit = {
        "full_identity_profile": [
            f"जब {name_text} का परिचय, जन्म-आधार और मोबाइल उपयोग एक ही स्वर में दिखाई देते हैं, तब प्रोफ़ाइल अधिक विश्वसनीय लगती है।",
            "यदि अलग-अलग मंचों पर आपका परिचय बदलता रहे, तो व्यक्ति की क्षमता से पहले उसकी स्पष्टता पर प्रश्न खड़े होते हैं।",
        ],
        "core_numbers": [
            f"मूलांक {mulank} रोज़मर्रा के चुनाव को चलाता है, जबकि भाग्यांक {bhagyank} तय करता है कि वही चुनाव आपको किस बड़ी दिशा में ले जाएँगे।",
            f"इन दोनों अंकों का मेल {alignment_state} है, इसलिए व्यवहार और दीर्घकालीन लक्ष्य को अलग-अलग नहीं बल्कि एक ही प्रणाली की तरह पढ़ना चाहिए।",
        ],
        "advanced_name_numerology": [
            f"नाम योग {name_compound or name_number} के कारण आपकी आवाज़ और लिखित प्रस्तुति का पहला प्रभाव अपेक्षा से अधिक निर्णायक हो जाता है।",
            "औपचारिक बातचीत में छोटा, स्पष्ट और स्थिर नाम-रूप भरोसा तेज़ बनाता है, जबकि बदलता हुआ नाम असर कमजोर करता है।",
        ],
        "karmic_name_analysis": [
            "कर्मिक नाम-पैटर्न अक्सर वहीं पकड़ में आता है जहाँ व्यक्ति अपनी योग्यता को आधे स्वर में पेश करता है।",
            "यदि अवसर के समय पहला वाक्य सफाई से शुरू हो, तो नाम-ऊर्जा को अधिक स्पष्ट लेकिन संयमित भाषा में दुबारा सेट करना पड़ता है।",
        ],
        "planetary_name_support_mapping": [
            f"नाम पर {planet_text} का असर बताता है कि आपका प्रभाव बोलने, समझाने, नेतृत्व करने या भरोसा जगाने में कहाँ सबसे अधिक खुलता है।",
            f"महत्वपूर्ण प्रस्तुति या बातचीत को {day_text} और {direction_text} से जोड़ना नाम-समर्थन को अधिक व्यावहारिक बना सकता है।",
        ],
        "multi_name_correction_options": [
            "नाम के अलग रूप तभी उपयोगी हैं जब हर रूप की भूमिका साफ़ हो; अन्यथा सार्वजनिक पहचान बिखरी हुई लगती है।",
            "निजी, पेशेवर और डिजिटल नाम-रूपों का तय उपयोग भ्रम कम करता है और पहचान की पकड़ बढ़ाता है।",
        ],
        "name_optimization_scoring": [
            f"नाम अनुकूलन स्कोर को केवल {weakest_metric} से नहीं, बल्कि पहचान की स्पष्टता और याद रह जाने की क्षमता से भी पढ़ना चाहिए।",
            "यदि नाम याद रह जाए लेकिन गंभीर न लगे, तो स्कोर का सुधार केवल अंक नहीं बल्कि प्रस्तुति के अनुशासन से भी आता है।",
        ],
        "prefix_suffix_advanced_logic": [
            "प्रिफिक्स और सुफिक्स सामाजिक दूरी का स्तर तय करते हैं; यही तय करता है कि आप सहज लगते हैं या अधिकारपूर्ण।",
            "जहाँ पैसे, अनुबंध या भूमिका-निर्णय जुड़ा हो, वहाँ नाम का छोटा लेकिन औपचारिक रूप अधिक असरदार रहता है।",
        ],
        "mobile_numerology_advanced": [
            f"मोबाइल योग {mobile_total} दिखाता है कि आपका डिजिटल व्यवहार केवल सुविधा नहीं, बल्कि मानसिक लय को भी लगातार आकार दे रहा है।",
            "यदि हर संकेत पर उत्तर देना आदत बन जाए, तो निर्णय की गुणवत्ता घटती है और दिन की प्राथमिकता बाहर से तय होने लगती है।",
        ],
        "mobile_digit_micro_analysis": [
            "अंकों का दोहराव केवल पैटर्न नहीं, बल्कि उसी प्रकार के व्यवहारिक ट्रिगर का संकेत है जो रोज़ छोटे व्यवधान बनाते हैं।",
            "अनुपस्थित अंकों की भरपाई आदत-डिज़ाइन से होती है; इसलिए कमी वाले पैटर्न को देखकर दिनचर्या-सुधार तय करना अधिक उपयोगी है।",
        ],
        "mobile_energy_forecasting": [
            f"अगले चरण में मोबाइल कंपन {mobile_vibration} का असर सबसे पहले संदेशों की टाइमिंग, कॉल-बैक की देरी और आवेगपूर्ण उत्तरों में दिखेगा।",
            "डिजिटल थकान बढ़े तो छोटा प्रारूप बनाकर बाद में भेजना निकट भविष्य की घर्षण-स्थिति कम करता है।",
        ],
        "name_mobile_alignment": [
            "जब नाम अधिकार दिखाए लेकिन मोबाइल व्यवहार बिखरा हो, तो बाहरी छवि और वास्तविक क्रियान्वयन एक-दूसरे को कमजोर करते हैं।",
            f"इस सामंजस्य को ठीक करने का पहला कदम है कि प्रोफ़ाइल की टोन और रोज़ के जवाब देने की शैली एक ही स्तर की पेशेवर स्पष्टता रखें।",
        ],
        "dob_name_alignment": [
            f"जन्म-आधार और नाम-ऊर्जा का फर्क अक्सर तब दिखता है जब व्यक्ति भीतर से अलग हो लेकिन बाहर खुद को अलग रूप में पेश कर रहा हो।",
            "यदि नाम आपकी जन्म-लय से बहुत तेज़ या बहुत नरम लगे, तो अपेक्षाएँ और वास्तविक व्यक्तित्व टकरा सकते हैं।",
        ],
        "dob_mobile_alignment": [
            "जन्म की स्वाभाविक लय और मोबाइल की दैनिक लय में असमानता हो तो छोटी चूकें लगातार निर्णय-थकान पैदा करती हैं।",
            "फोन से बने व्यवहारिक शॉर्टकट कई बार स्वभाव से मेल नहीं खाते, इसलिए यही पेज क्रियान्वयन-घर्षण को स्पष्ट करता है।",
        ],
        "full_system_alignment_score": [
            f"यह स्कोर strongest metric {strongest_metric} और weakest metric {weakest_metric} के बीच चल रही वास्तविक प्रणालीगत खींचतान को सामने लाता है।",
            "उच्च प्रयास के बाद भी परिणाम टूटें, तो कारण अक्सर मेहनत की कमी नहीं बल्कि तंत्र का असंतुलित मेल होता है।",
        ],
        "strength_vs_risk_matrix": [
            "हर ताकत का एक छाया-पक्ष भी होता है; वही गुण सही संदर्भ में लाभ देता है और गलत संदर्भ में नुकसान में बदलता है।",
            f"इस मैट्रिक्स को पढ़ते समय देखें कि आपकी प्राकृतिक बढ़त {strongest_metric} कहाँ अत्यधिक उपयोग होकर जोखिम-पैटर्न बना रही है।",
        ],
        "life_area_scores": [
            "जीवन-क्षेत्र स्कोर बताते हैं कि ऊर्जा कहाँ निवेश हो रही है और कहाँ लगातार रिसाव हो रहा है।",
            f"यदि {weakest_metric} नीचे है, तो उसी क्षेत्र में छोटी अनदेखियाँ लंबी अवधि का असर बना सकती हैं।",
        ],
        "mulank_deep_analysis": [
            "मूलांक का असर सबसे जल्दी इस बात में दिखता है कि आप शुरुआत करते समय तेज़ होते हैं, सोचते हैं या टालते हैं।",
            "दैनिक आदतों की जाँच मूलांक की समझ को तुरंत व्यवहारिक बनाती है, इसलिए यही अंक आत्म-प्रबंधन का पहला आधार है।",
        ],
        "bhagyank_destiny_roadmap": [
            "भाग्यांक केवल भाग्य की अवधारणा नहीं, बल्कि बार-बार लौटने वाली जीवन-दिशा का व्यावहारिक संकेत है।",
            f"यदि बड़े फैसले भाग्यांक {bhagyank} की दिशा से बाहर लिए जाएँ, तो सफलता मिलकर भी टिकाऊ नहीं लगती।",
        ],
        "lo_shu_grid_advanced": [
            "लो-शू ग्रिड का काम personality label देना नहीं, बल्कि संख्या-संरचना की खाली और भरी रेखाओं को पढ़ना है।",
            "जिन खानों में दबाव या कमी है, वहीं व्यवहारिक रुकावट भी बार-बार पुनरावृत्त होती है।",
        ],
        "planetary_influence_mapping": [
            f"प्रमुख ग्रह {planet_text} आपकी ऊर्जा की अभिव्यक्ति को रंग देता है, इसलिए निर्णय-शैली में उसी का स्वर जल्दी दिखाई देता है।",
            "ग्रह-प्रभाव को स्थायी भाग्य न मानकर वर्तमान निर्णय-प्रवृत्ति की तरह पढ़ें; तभी यह उपयोगी बनता है।",
        ],
        "current_planetary_phase": [
            "वर्तमान चरण गति और मनोभाव दोनों पर असर डालता है; इसलिए इस दौर में समय-पढ़ाई अधिक महत्त्वपूर्ण हो जाती है।",
            "जो काम सामान्य समय में सरल लगते हैं, वे चरण-परिवर्तन के दौरान अतिरिक्त समीक्षा माँग सकते हैं।",
        ],
        "upcoming_transit_highlights": [
            "गोचर संकेत बड़ी घटना से पहले छोटे मोड़ों में दिखते हैं, जैसे देरी, बार-बार संपर्क, या अचानक खुलती अवसर-खिड़की।",
            "आने वाले हफ्तों में समय-सारणी का अनुशासन और फॉलो-अप की गुणवत्ता सीधे परिणाम को बदल सकते हैं।",
        ],
        "personal_year_analysis": [
            f"व्यक्तिगत वर्ष {personal_year} इस पूरे साल की केंद्रीय थीम तय करता है, इसलिए सभी बड़े फैसले उसी स्वर में बेहतर काम करते हैं।",
            "यदि वर्ष समेटने का हो, तो अंधाधुंध विस्तार दबाव बढ़ाता है; यदि विस्तार का हो, तो देर करना नुकसान देता है।",
        ],
        "monthly_cycle_analysis": [
            "मासिक चक्र इस बात का संकेत देता है कि महीने का कौन-सा भाग शुरुआत, कौन-सा प्रगति और कौन-सा समापन के लिए बेहतर है।",
            "महीने को एक ही गति में चलाने के बजाय चरणों में बाँटना थकान और काम के फैलाव दोनों घटाता है।",
        ],
        "critical_decision_windows": [
            "निर्णय-विंडो का असली उपयोग यही है कि सही बात भी गलत समय पर न की जाए।",
            "बड़ा वचन लेने से पहले भावनात्मक स्थिति, नकदी की स्पष्टता और वैकल्पिक रास्ते तीनों की जाँच इस पेज का व्यावहारिक उपयोग है।",
        ],
        "wealth_cycle_analysis": [
            "धन-चक्र तब स्पष्ट दिखता है जब आय, देर से की गई वित्तीय बातचीत और आवेगपूर्ण खर्च को साथ में पढ़ा जाए।",
            f"यदि सावधानी अंक {caution_text} के दौरान बड़े खर्च हों, तो नकदी-प्रवाह पर दबाव तेजी से बढ़ सकता है।",
        ],
        "career_growth_timeline": [
            "करियर वृद्धि तभी साफ़ दिखती है जब तैयारी, दृश्यता और बातचीत को अलग-अलग चरणों की तरह ट्रैक किया जाए।",
            f"यदि strongest metric {strongest_metric} अच्छा है लेकिन परिणाम धीमे हैं, तो रुकावट गलत चरण में गलत अपेक्षा से बन सकती है।",
        ],
        "relationship_timing_patterns": [
            "संबंधों में timing का मतलब केवल सही दिन नहीं, बल्कि सही भावनात्मक स्थिति और सही उत्तर-विंडो भी है।",
            "कठिन बातचीत को शांत समय में लेना अक्सर भाषा बदलने से अधिक असरदार सुधार देता है।",
        ],
        "dynamic_lucky_numbers": [
            f"सहायक अंक {support_text} का उपयोग तभी मूल्यवान है जब इन्हें बड़े निर्णय, महत्वपूर्ण स्लॉट या क्रम-चयन तक सीमित रखा जाए।",
            "इन अंकों का उद्देश्य रोज़मर्रा का अंधविश्वास नहीं, बल्कि अनुकूल पैटर्न की पुनरावृत्ति बनाना है।",
        ],
        "situational_caution_numbers": [
            f"सावधानी अंक {caution_text} उन दिनों या संयोजनों की याद दिलाते हैं जहाँ जल्दबाज़ी या भावनात्मक गलती की संभावना बढ़ सकती है।",
            "इन्हें निषेध-सूची की तरह नहीं, बल्कि उच्च-जोखिम चेतावनी की तरह उपयोग करना ज्यादा व्यावहारिक है।",
        ],
        "neutral_number_strategy_usage": [
            "तटस्थ अंक उत्साह नहीं बढ़ाते, लेकिन कम-जोखिम काम के लिए शांत कार्य-भूमि देते हैं।",
            "रूटीन आवेदन, दस्तावेज़ी काम और रखरखाव जैसे कार्य तटस्थ समूह पर रखना स्थिरता बढ़ाता है।",
        ],
        "color_strategy": [
            f"रंग रणनीति में {color_text} का अर्थ केवल पसंद नहीं, बल्कि काम के माहौल में दृश्य दबाव को कम या अधिक करना भी है।",
            "जहाँ गहरा काम, समीक्षा या बातचीत हो, वहाँ नियंत्रित रंग-संयोजन मानसिक स्पष्टता को बेहतर बनाए रखता है।",
        ],
        "energy_objects_recommendation": [
            f"ऊर्जा-वस्तु के रूप में {gem_text} या उससे जुड़ा संकेत तभी उपयोगी है जब वह किसी तय आदत-संकेत से जोड़ा जाए।",
            "सिर्फ वस्तु रखना पर्याप्त नहीं; उसका उपयोग किस व्यवहार को शुरू या रोकना है, यह पहले तय होना चाहिए।",
        ],
        "advanced_remedies_engine": [
            "उपाय तब प्रभावी होते हैं जब वे समस्या की श्रेणी के अनुसार चुने जाएँ, न कि हर स्थिति में एक जैसा लागू हों।",
            f"दिशा {direction_text}, दिन {day_text} और सहायक अंक {support_text} को एक तय दिनचर्या में बदलना उपाय को मापनीय बनाता है।",
        ],
        "business_brand_naming": [
            "ब्रांड नाम की पहली परीक्षा यह है कि वह सुनते ही श्रेणी, भरोसा और स्तर तीनों का संकेत दे या नहीं।",
            "यदि नाम बोलने में साफ़ न हो या भुगतान-संदर्भ में कमजोर लगे, तो ब्रांड ऊर्जा तुरंत गिर जाती है।",
        ],
        "signature_energy_analysis": [
            "हस्ताक्षर का अर्थ हस्तलिपि की सुंदरता नहीं, बल्कि निर्णय और स्वीकृति की स्थिर आदत भी है।",
            "यदि हस्ताक्षर हर संदर्भ में बदलता रहे, तो पहचान का संकेत भी बदलता हुआ महसूस हो सकता है।",
        ],
        "mobile_optimization_strategy": [
            f"मोबाइल अनुकूलन का मतलब नंबर बदलना नहीं, बल्कि मोबाइल कंपन {mobile_vibration} के अनुसार उपयोग-संरचना बनाना है।",
            "नोटिफिकेशन की समय-सीमा, कॉल-बैक विंडो और बिना-स्क्रीन स्लॉट तय करना इस पेज का सबसे व्यावहारिक उपयोग है।",
        ],
        "life_strategy_recommendations": [
            "जीवन रणनीति सुझावों का मूल्य तभी है जब वे एक साथ सब कुछ नहीं, बल्कि क्रमबद्ध परिवर्तन बताएं।",
            f"रणनीति को strongest metric {strongest_metric} की बढ़त और weakest metric {weakest_metric} की मरम्मत दोनों को साथ रखकर पढ़ें।",
        ],
        "priority_action_plan": [
            "प्राथमिक कार्य-योजना का काम प्रेरणा देना नहीं, बल्कि अगले कदमों का क्रियान्वयन क्रम साफ़ करना है।",
            "यदि पहला कदम मापनीय न हो, तो पूरी योजना विचार में रह जाती है और व्यवहार में नहीं उतरती।",
        ],
        "risk_alerts_and_mitigation": [
            "जोखिम चेतावनी का वास्तविक उपयोग तभी है जब गलती बनने से पहले रोकथाम नियम पहले से लिखे जाएँ।",
            "हर जोखिम के साथ एक पहले से तय रोक-नियम रखें, ताकि दबाव के समय निर्णय आदत से नहीं बल्कि स्पष्ट नियम से हो।",
        ],
        "premium_summary_narrative": [
            "समापन-सार पूरी रिपोर्ट को एक साथ पढ़ने का ढंग देता है, ताकि अलग-अलग पेज केवल संकेत नहीं बल्कि एक जुड़ी हुई व्यवस्था बनें।",
            "यही पेज बताता है कि कौन-सी आदत रोकनी है, कौन-सी बनाए रखनी है, और किस बदलाव से सबसे तेज़ समग्र मोड़ आएगा।",
        ],
    }
    return explicit.get(key, [])


def _enforce_premium_numerology_structure(
    *,
    key: str,
    title: str,
    payload: Dict[str, Any],
    identity: Dict[str, Any],
    birth_details: Dict[str, Any],
    canonical_input: Dict[str, Any],
    numerology_core: Dict[str, Any],
    metrics: Dict[str, Any],
    pythagorean: Dict[str, Any],
    chaldean: Dict[str, Any],
) -> Dict[str, Any]:
    calculation_field_labels = {
        "core_numbers": ("जन्म दिन", "जन्मतिथि योग", "अंतिम परिणाम"),
        "bhagyank_destiny_roadmap": ("जन्मतिथि", "भाग्यांक गणना", "अंतिम परिणाम"),
        "advanced_name_numerology": ("नाम आधार", "नाम गणना", "अंतिम परिणाम"),
        "mobile_numerology_advanced": ("मोबाइल नंबर", "मोबाइल गणना", "अंतिम परिणाम"),
    }
    date_of_birth = canonical_input.get("dateOfBirth") or birth_details.get("date_of_birth") or identity.get("date_of_birth")
    full_name = canonical_input.get("fullName") or identity.get("full_name")
    mobile_number = canonical_input.get("mobileNumber") or identity.get("mobile_number")
    mobile_analysis = numerology_core.get("mobile_analysis") or {}
    guidance = numerology_core.get("guidance_profile") or {}
    dominant_planet = numerology_core.get("dominant_planet") or {}
    mulank = _derive_mulank(date_of_birth)
    bhagyank = _safe_int(pythagorean.get("life_path_number"), 0)
    destiny = _safe_int(pythagorean.get("destiny_number"), 0)
    expression = _safe_int(pythagorean.get("expression_number"), 0)
    name_number = _safe_int(chaldean.get("name_number"), 0)
    name_compound = _safe_int(chaldean.get("compound_number"), 0)
    mobile_total = _safe_int(mobile_analysis.get("mobile_total"), 0)
    mobile_vibration = _safe_int(mobile_analysis.get("mobile_vibration"), 0)
    personal_year = _derive_personal_year(date_of_birth)
    strongest_metric, weakest_metric = _metric_extremes(metrics)
    alignment_state = _alignment_state([mulank, bhagyank, name_number, mobile_vibration])
    supportive_numbers = _safe_list(guidance.get("supportiveNumbers"))
    caution_numbers = _safe_list(guidance.get("cautionNumbers"))
    colors = _map_list(guidance.get("colors"), COLOR_MAP)
    gemstone = _map_value(guidance.get("gemstone"), GEM_MAP)
    direction = _map_value(guidance.get("direction"), {
        "East": "पूर्व", "West": "पश्चिम", "North": "उत्तर", "South": "दक्षिण",
        "North-East": "उत्तर-पूर्व", "North-West": "उत्तर-पश्चिम", "South-East": "दक्षिण-पूर्व", "South-West": "दक्षिण-पश्चिम",
    })
    day = _map_value(guidance.get("day"), {
        "Sunday": "रविवार", "Monday": "सोमवार", "Tuesday": "मंगलवार", "Wednesday": "बुधवार",
        "Thursday": "गुरुवार", "Friday": "शुक्रवार", "Saturday": "शनिवार",
    })
    planet_hi = _map_value(dominant_planet.get("planet"), PLANET_MAP)

    result_statement, calc_lines = _premium_page_formula(
        key=key,
        title=title,
        full_name=_safe_text(full_name),
        date_of_birth=date_of_birth,
        mobile_number=_safe_text(mobile_number),
        mulank=mulank,
        bhagyank=bhagyank,
        destiny=destiny,
        expression=expression,
        name_number=name_number,
        name_compound=name_compound,
        mobile_total=mobile_total,
        mobile_vibration=mobile_vibration,
        personal_year=personal_year,
        strongest_metric=strongest_metric,
        weakest_metric=weakest_metric,
        alignment_state=alignment_state,
        supportive_numbers=supportive_numbers,
        caution_numbers=caution_numbers,
        colors=colors,
        gemstone=gemstone,
        direction=direction,
        day=day,
        planet_hi=planet_hi,
    )
    heading_value_summary = {
        "core_numbers": f"आपका मूलांक {_format_number(mulank)} है।",
        "advanced_name_numerology": f"आपका नाम अंक {_format_number(name_number)} है।",
        "bhagyank_destiny_roadmap": f"आपका भाग्यांक {_format_number(bhagyank)} है।",
        "mobile_numerology_advanced": f"आपका मोबाइल कंपन {_format_number(mobile_vibration)} है।",
    }.get(key, "")
    content_source = _safe_text(payload.get("content_source")).lower()
    if content_source == "ai":
        preserved_summary = _finalize_premium_output_text(payload.get("summary_line"), default="")
        preserved_lines = _finalize_premium_explanation_lines(
            title=title,
            summary=preserved_summary,
            lines=list(payload.get("explanation_lines") or []),
        )[:6]
        enriched = dict(payload)
        enriched["summary_line"] = preserved_summary
        enriched["explanation_lines"] = preserved_lines
        return enriched

    source_lines: List[str] = []
    source_summary = _finalize_premium_output_text(_strip_trait_inline(payload.get("summary_line")), default="")
    if source_summary and not _is_near_duplicate_premium_line(result_statement, source_summary):
        source_lines.append(source_summary)
    source_lines.extend(payload.get("explanation_lines", []))
    heading_specific_lines = _heading_specific_premium_lines(
        key=key,
        mulank=mulank,
        bhagyank=bhagyank,
        name_number=name_number,
        name_compound=name_compound,
        mobile_total=mobile_total,
        mobile_vibration=mobile_vibration,
        alignment_state=alignment_state,
        strongest_metric=strongest_metric,
        weakest_metric=weakest_metric,
        supportive_numbers=supportive_numbers,
        caution_numbers=caution_numbers,
        colors=colors,
        gemstone=gemstone,
        direction=direction,
        day=day,
        planet_hi=planet_hi,
        personal_year=personal_year,
        loshu_grid=numerology_core.get("loshu_grid") or {},
    )
    if heading_specific_lines:
        source_lines = heading_specific_lines
    source_lines.extend(
        _premium_density_lines(
            key=key,
            full_name=_safe_text(full_name),
            mulank=mulank,
            bhagyank=bhagyank,
            destiny=destiny,
            name_number=name_number,
            name_compound=name_compound,
            mobile_total=mobile_total,
            mobile_vibration=mobile_vibration,
            personal_year=personal_year,
            strongest_metric=strongest_metric,
            weakest_metric=weakest_metric,
            alignment_state=alignment_state,
            supportive_numbers=supportive_numbers,
            caution_numbers=caution_numbers,
            colors=colors,
            gemstone=gemstone,
            direction=direction,
            day=day,
            planet_hi=planet_hi,
        )
    )

    use_top_calculation_block = key in calculation_field_labels

    final_lines = _finalize_premium_explanation_lines(
        title=title,
        summary="" if use_top_calculation_block else result_statement,
        lines=source_lines if use_top_calculation_block else calc_lines + source_lines,
    )[:6]
    if len(final_lines) < 4:
        supplemental_candidates = (
            list(calc_lines) + list(source_lines)
            if use_top_calculation_block
            else [result_statement] + list(calc_lines) + list(source_lines)
        )
        for candidate in supplemental_candidates:
            cleaned = _finalize_premium_output_text(candidate, default="")
            if not cleaned or cleaned in final_lines:
                continue
            final_lines.append(cleaned)
            if len(final_lines) >= 4:
                break
    if key == "core_numbers" and len(final_lines) < 4:
        core_supplements = [
            f"मूलांक {mulank} आपके रोज़मर्रा के निर्णय, प्रतिक्रिया और काम शुरू करने की लय को सबसे पहले प्रभावित करता है।",
            f"भाग्यांक {bhagyank} यही बताता है कि वही स्वभाव लंबे समय में किस दिशा, भूमिका और जिम्मेदारी में टिकेगा।",
            f"इसलिए मूलांक {mulank} को दैनिक व्यवहार और भाग्यांक {bhagyank} को जीवन-दिशा के रूप में साथ पढ़ना सबसे सटीक रहता है।",
        ]
        for candidate in core_supplements:
            cleaned = _finalize_premium_output_text(candidate, default="")
            if not cleaned or cleaned in final_lines:
                continue
            final_lines.append(cleaned)
            if len(final_lines) >= 4:
                break

    enriched = dict(payload)
    enriched["summary_line"] = _finalize_premium_output_text(
        heading_value_summary or ("" if use_top_calculation_block else result_statement),
        default="",
    )
    extra_profile_fields = _premium_detail_fields_for_key(
        key=key,
        numerology_core=numerology_core,
        mulank=mulank,
        bhagyank=bhagyank,
        destiny=destiny,
        expression=expression,
        name_number=name_number,
        name_compound=name_compound,
        mobile_total=mobile_total,
        mobile_vibration=mobile_vibration,
        personal_year=personal_year,
        strongest_metric=strongest_metric,
        weakest_metric=weakest_metric,
        alignment_state=alignment_state,
        supportive_numbers=supportive_numbers,
        caution_numbers=caution_numbers,
        colors=colors,
        gemstone=gemstone,
        direction=direction,
        day=day,
        planet_hi=planet_hi,
    )
    if use_top_calculation_block:
        if key == "core_numbers":
            calculation_fields = [
                {"label": "जन्म तिथि", "value": _finalize_premium_output_text(calc_lines[0], default="")},
                {"label": "मूलांक गणना", "value": _finalize_premium_output_text(calc_lines[1], default="")},
            ]
        else:
            step_1_label, step_2_label, result_label = calculation_field_labels[key]
            calculation_fields = [
                {"label": step_1_label, "value": _finalize_premium_output_text(calc_lines[0], default="")},
                {"label": step_2_label, "value": _finalize_premium_output_text(calc_lines[1], default="")},
                {
                    "label": result_label,
                    "value": _finalize_premium_output_text(heading_value_summary or result_statement, default=""),
                },
            ]
        enriched["profile_fields"] = calculation_fields + extra_profile_fields + list(payload.get("profile_fields") or [])
    elif extra_profile_fields:
        enriched["profile_fields"] = extra_profile_fields + list(payload.get("profile_fields") or [])
    enriched["explanation_lines"] = final_lines
    return enriched


def _build_grouped_premium_content(*, key: str, ctx: Dict[str, Any]) -> Dict[str, Any] | None:
    name_number = ctx["name_number"]
    mulank = ctx["mulank"]
    bhagyank = ctx["bhagyank"]
    mobile_total = ctx["mobile_total"]
    mobile_vibration = ctx["mobile_vibration"]
    personal_year = ctx["personal_year"]
    focus_text = ctx["focus_text"]
    goals = ctx["goals"]
    alignment_state = ctx["alignment_state"]
    planet_hi = ctx["planet_hi"]
    qualities_hi = ctx["qualities_hi"]
    direction = ctx["direction"]
    day = ctx["day"]
    colors = ctx["colors"]
    gemstone = ctx["gemstone"]
    mantra = ctx["mantra"]
    strongest_metric = ctx["strongest_metric"]
    weakest_metric = ctx["weakest_metric"]
    dominant_digits = ctx["dominant_digits"]
    missing_digits = ctx["missing_digits"]
    repeating_digits = ctx["repeating_digits"]
    supportive_numbers = ctx["supportive_numbers"]
    caution_numbers = ctx["caution_numbers"]
    metrics = ctx["metrics"]
    name_variations = ctx["name_variations"]
    business_name = ctx["business_name"]
    occupation = ctx.get("occupation")
    relationship_status = ctx.get("relationship_status")
    challenge_text = ctx["challenge_text"]
    challenge_or_focus = challenge_text or focus_text or "वर्तमान प्राथमिकता"
    example = _premium_topic_example_line(
        key=key,
        ctx={
            **ctx,
            "occupation": occupation,
            "relationship_status": relationship_status,
        },
    )

    if key == "advanced_name_numerology":
        return _premium_structured_content(
            verdict=f"नाम अंक {_format_number(name_number)} सार्वजनिक पहचान को स्पष्ट और ग्रहणीय बना सकता है।",
            reason=f"नाम अंक {_format_number(name_number)} और भाग्यांक {_format_number(bhagyank)} का मेल पहली छाप, याद रहने की क्षमता और अभिव्यक्ति की दिशा तय करता है।",
            impact=f"इसका सीधा असर {challenge_or_focus} के समय आपकी बाहरी प्रस्तुति, भरोसे की गति और व्यक्त होने की गुणवत्ता पर पड़ता है।",
            example=example,
            recommendation="सभी सार्वजनिक और पेशेवर संदर्भों में एक मानक नाम-रूप को लगातार रखें ताकि पहचान बिखरे नहीं।",
            bullets=[f"नाम अंक: {_format_number(name_number)}", f"भाग्यांक: {_format_number(bhagyank)}", f"सहायक अंक: {_join_numbers(supportive_numbers, default='-')}"],
        )
    if key == "karmic_name_analysis":
        return _premium_structured_content(
            verdict="वर्तमान नाम-पैटर्न भीतर एक दोहराने वाला अवरोध सक्रिय कर सकता है।",
            reason=f"नाम अंक {_format_number(name_number)} के साथ अनुपस्थित अंक {_join_numbers(missing_digits, default='-')} यह संकेत देते हैं कि दबाव में कौन-सी अंदरूनी प्रतिक्रिया बार-बार लौटती है।",
            impact=f"इससे {challenge_or_focus} के दौरान स्वयं को रोकना, भावनात्मक उलझन या पुराने व्यवहार की पुनरावृत्ति बढ़ सकती है।",
            example=example,
            recommendation="इस पैटर्न को पहचानकर प्रतिक्रिया से पहले ठहराव, लिखित स्पष्टता और आत्म-निरीक्षण को नियमित नियम बनाइए।",
            bullets=[f"अनुपस्थित अंक: {_join_numbers(missing_digits, default='-')}", f"दोहरते अंक: {_join_numbers(repeating_digits, default='-')}"],
        )
    if key == "planetary_name_support_mapping":
        return _premium_structured_content(
            verdict=f"{planet_hi} ऊर्जा नाम के माध्यम से कुछ विशेष क्षमताओं को सक्रिय करती है।",
            reason=f"नाम-ऊर्जा के साथ {qualities_hi or 'सहायक गुण'} अधिक उपलब्ध होते हैं और यही {goals} की दिशा में उपयोगी समर्थन बनते हैं।",
            impact=f"सही उपयोग होने पर यह समर्थन {challenge_or_focus} में गति, भरोसा और कार्यक्षमता बढ़ा सकता है।",
            example=example,
            recommendation=f"{planet_hi} से जुड़े दिन {day or 'उपयुक्त समय'} और दिशा {direction} को महत्त्वपूर्ण पहल के समय प्राथमिकता दें।",
            bullets=[f"ग्रह प्रभाव: {planet_hi}", f"सक्रिय गुण: {qualities_hi or 'उपलब्ध नहीं'}", f"दिशा: {direction}"],
        )
    if key == "multi_name_correction_options":
        return _premium_structured_content(
            verdict="नाम के अलग-अलग रूप अलग सामाजिक और व्यावहारिक परिणाम देते हैं।",
            reason=f"उपलब्ध नाम-रूप {name_variations or 'सीमित'} यह बताते हैं कि पूर्ण नाम, छोटा नाम या सार्वजनिक नाम किस संदर्भ में अधिक प्रभावी रहेगा।",
            impact=f"गलत नाम-रूप का बार-बार उपयोग {challenge_or_focus} के समय पहचान और संदेश की संगति को कम कर सकता है।",
            example=example,
            recommendation="पेशेवर, सामाजिक और निजी संदर्भों के लिए नाम-उपयोग का स्पष्ट नियम तय करें और बिना कारण उसे बदलते न रहें।",
            bullets=[f"नाम विकल्प: {name_variations or 'उपलब्ध नहीं'}", f"लक्ष्य: {goals}"],
        )
    if key == "name_optimization_scoring":
        return _premium_structured_content(
            verdict=f"वर्तमान नाम का अनुकूलन स्तर {alignment_state} श्रेणी में दिखाई देता है।",
            reason=f"यह संकेत नाम अंक {_format_number(name_number)}, मूलांक {_format_number(mulank)} और भाग्यांक {_format_number(bhagyank)} के कार्यात्मक मेल से बनता है।",
            impact=f"यदि अनुकूलन सीमित है, तो {challenge_or_focus} के समय स्थिरता और भरोसे का प्रभाव समान रूप से नहीं बन पाता।",
            example=example,
            recommendation="स्कोर को व्यावहारिक फिट-संकेत की तरह पढ़ें और केवल उन्हीं सुधारों पर विचार करें जो प्रणालीगत मेल को सचमुच बढ़ाएँ।",
            bullets=[f"मूलांक: {_format_number(mulank)}", f"भाग्यांक: {_format_number(bhagyank)}", f"नाम अंक: {_format_number(name_number)}"],
        )
    if key == "prefix_suffix_advanced_logic":
        return _premium_structured_content(
            verdict="प्रिफिक्स, सुफिक्स, इनिशियल और नाम-फ़ॉर्मेट नाम-ऊर्जा की संरचना को बदलते हैं।",
            reason=f"जब नाम अंक {_format_number(name_number)} और जन्म-आधारों का मेल आंशिक हो, तब छोटे फ़ॉर्मेट बदलाव उपयोगी हो सकते हैं; हर जोड़ उचित नहीं होता।",
            impact=f"गलत फ़ॉर्मेट {challenge_or_focus} में प्रस्तुति को भारी या असंगत बना सकता है, जबकि सही फ़ॉर्मेट संप्रेषण को सरल करता है।",
            example=example,
            recommendation="फ़ॉर्मेट-संबंधी सुधार छोटे, कार्यात्मक और संदर्भ-संगत रखें; अनावश्यक जोड़ से बचें।",
            bullets=[f"सुधार दिशा: {alignment_state}", f"सहायक अंक: {_join_numbers(supportive_numbers, default='-')}"],
        )

    if key in PREMIUM_MOBILE_KEYS:
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} मोबाइल-आधारित व्यवहार और संचार-पैटर्न की स्पष्ट दिशा देता है।",
            reason=f"मोबाइल योगफल {_format_number(mobile_total)}, ऊर्जा {_format_number(mobile_vibration)}, प्रमुख अंक {_join_numbers(dominant_digits, default='-')} और अनुपस्थित अंक {_join_numbers(missing_digits, default='-')} मिलकर यह संकेत बनाते हैं।",
            impact=f"इसका असर {challenge_or_focus} के समय संचार, प्रतिक्रिया-गति और दैनिक अनुशासन पर पड़ता है।",
            example=example,
            recommendation="मोबाइल उपयोग को महत्त्वपूर्ण कार्य, संवाद और प्रतिक्रिया-विंडो के साथ सुसंगत रखें।",
            bullets=[f"मोबाइल योगफल: {_format_number(mobile_total)}", f"प्रमुख अंक: {_join_numbers(dominant_digits, default='-')}", f"अनुपस्थित अंक: {_join_numbers(missing_digits, default='-')}"],
        )

    if key in PREMIUM_ALIGNMENT_KEYS:
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} का निष्कर्ष {alignment_state} स्थिति की ओर संकेत करता है।",
            reason=f"मूलांक {_format_number(mulank)}, भाग्यांक {_format_number(bhagyank)}, नाम अंक {_format_number(name_number)} और मोबाइल ऊर्जा {_format_number(mobile_vibration)} का संयोजन यहाँ प्रमाण के रूप में पढ़ा जाता है।",
            impact=f"इससे स्पष्ट होता है कि {challenge_or_focus} में आपकी प्रणालियाँ एक-दूसरे को सहारा दे रही हैं या परस्पर तनाव बना रही हैं।",
            example=example,
            recommendation="जहाँ मेल कम है वहाँ संरचनात्मक सुधार करें और जहाँ मेल अच्छा है वहाँ निरंतरता बनाए रखें।",
            bullets=_format_metric_bullets(metrics)[:4],
        )

    if key in PREMIUM_CORE_KEYS:
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} आपकी मूल संरचना का संकेत देता है।",
            reason=f"मूलांक {_format_number(mulank)}, भाग्यांक {_format_number(bhagyank)}, लो-शू संकेत और ग्रह-प्रभाव इस विश्लेषण का आधार हैं।",
            impact=f"इससे {challenge_or_focus} के मूल पैटर्न और उसकी जड़ें स्पष्ट होती हैं।",
            example=example,
            recommendation="बुनियादी संरचना को समझकर ही आगे की रणनीति या सुधार-चयन करें।",
        )

    if key in PREMIUM_TIMING_KEYS:
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} समय और जीवन-लय के उपयोगी संकेत देता है।",
            reason=f"व्यक्तिगत वर्ष {_format_number(personal_year)}, संबंधित अंक-संयोजन और वर्तमान चक्र इस अनुभाग की व्याख्या को प्रमाणित करते हैं।",
            impact=f"इससे {challenge_or_focus} में यह स्पष्ट होता है कि कब गति बढ़ानी है, कब समीक्षा करनी है और कहाँ सावधानी रखनी है।",
            example=example,
            recommendation="समय-संकेतों को निर्णय-नीति में शामिल करें ताकि प्रयास सही चरण पर लगे।",
        )

    if key in PREMIUM_REMEDY_KEYS:
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} सुधार और संतुलन के व्यावहारिक संकेत देता है।",
            reason=f"दिशा {direction}, रंग {colors}, रत्न {gemstone}, मंत्र {mantra} और संबद्ध अंक इस सुधार-तर्क का आधार हैं।",
            impact=f"सही अनुप्रयोग {challenge_or_focus} के समय बिखरी ऊर्जा को व्यवस्थित कर सकता है।",
            example=example,
            recommendation="उपायों को सीमित, सुसंगत और उपयोग-आधारित अनुशासन की तरह अपनाएँ।",
            bullets=[f"दिशा: {direction}", f"रंग: {colors}", f"रत्न: {gemstone}", f"मंत्र: {mantra}"],
        )

    if key in PREMIUM_CLOSING_KEYS:
        subject = business_name or "व्यक्तिगत प्रस्तुति"
        return _premium_structured_content(
            verdict=f"{_safe_text(ctx['title'])} पूरे विश्लेषण को लागू करने योग्य निष्कर्ष में बदलता है।",
            reason=f"यह अनुभाग {subject}, लक्ष्य {goals}, सहायक अंक {_join_numbers(supportive_numbers, default='-')} और सावधानी अंक {_join_numbers(caution_numbers, default='-')} को समेटता है।",
            impact=f"इससे {challenge_or_focus} केवल विश्लेषण नहीं रहता, बल्कि क्रियान्वयन-स्तर की दिशा बनता है।",
            example=example,
            recommendation="कम लेकिन निर्णायक प्राथमिकताओं को चुनें और उन्हें एक ही संरचना में लगातार लागू करें।",
        )

    return None


def _build_premium_section_content(
    *,
    key: str,
    title: str,
    raw_section: Dict[str, Any],
    identity: Dict[str, Any],
    birth_details: Dict[str, Any],
    canonical_input: Dict[str, Any],
    nested_input: Dict[str, Any],
    numerology_core: Dict[str, Any],
    metrics: Dict[str, Any],
    pythagorean: Dict[str, Any],
    chaldean: Dict[str, Any],
    traits_override: List[str] | None = None,
) -> Dict[str, Any]:
    date_of_birth = (
        canonical_input.get("dateOfBirth")
        or birth_details.get("date_of_birth")
        or identity.get("date_of_birth")
    )
    mulank = _derive_mulank(date_of_birth)
    bhagyank = _safe_int(pythagorean.get("life_path_number"), 0)
    destiny = _safe_int(pythagorean.get("destiny_number"), 0)
    expression = _safe_int(pythagorean.get("expression_number"), 0)
    name_number = _safe_int(chaldean.get("name_number"), 0)
    personal_year = _derive_personal_year(date_of_birth)

    mobile_analysis = numerology_core.get("mobile_analysis") or {}
    email_analysis = numerology_core.get("email_analysis") or {}
    guidance = numerology_core.get("guidance_profile") or {}
    dominant_planet = numerology_core.get("dominant_planet") or {}
    swar_profile = numerology_core.get("swar_profile") or {}
    business_analysis = numerology_core.get("business_analysis") or {}

    mobile_total = _safe_int(mobile_analysis.get("mobile_total"), 0)
    mobile_vibration = _safe_int(mobile_analysis.get("mobile_vibration"), 0)
    mobile_compatibility = _safe_text(mobile_analysis.get("compatibility_status"), "neutral")
    compatibility_hi = _map_value(
        mobile_compatibility,
        {
            "supportive": "सहायक",
            "neutral": "तटस्थ",
            "challenging": "संवेदनशील",
            "mixed": "मिश्रित",
        },
    )
    dominant_digits = _safe_list(mobile_analysis.get("dominant_digits"))
    missing_digits = _safe_list(mobile_analysis.get("missing_digits"))
    repeating_digits = _safe_list(mobile_analysis.get("repeating_digits"))

    email_number = _safe_int(email_analysis.get("email_number"), 0)

    supportive_numbers = _safe_list(guidance.get("supportiveNumbers"))
    caution_numbers = _safe_list(guidance.get("cautionNumbers"))
    colors = _map_list(guidance.get("colors"), COLOR_MAP)
    gemstone = _map_value(guidance.get("gemstone"), GEM_MAP)
    mantra = _hindi_only_text(guidance.get("mantra"), "उपलब्ध नहीं")
    direction = _map_value(guidance.get("direction"), {
        "East": "पूर्व",
        "West": "पश्चिम",
        "North": "उत्तर",
        "South": "दक्षिण",
        "North-East": "उत्तर-पूर्व",
        "North-West": "उत्तर-पश्चिम",
        "South-East": "दक्षिण-पूर्व",
        "South-West": "दक्षिण-पश्चिम",
    })
    day = _map_value(
        guidance.get("day"),
        {
            "Sunday": "रविवार",
            "Monday": "सोमवार",
            "Tuesday": "मंगलवार",
            "Wednesday": "बुधवार",
            "Thursday": "गुरुवार",
            "Friday": "शुक्रवार",
            "Saturday": "शनिवार",
        },
    )

    planet_hi = _map_value(dominant_planet.get("planet"), PLANET_MAP)
    qualities_hi = _map_list(dominant_planet.get("qualities"), QUALITY_MAP)
    element_hi = _map_value(dominant_planet.get("element"), {
        "Fire": "अग्नि",
        "Water": "जल",
        "Air": "वायु",
        "Earth": "पृथ्वी",
    })

    focus_text = _normalize_focus_text(
        canonical_input.get("currentProblem")
        or canonical_input.get("focusArea")
        or canonical_input.get("focus")
        or (nested_input.get("focus") or {}).get("life_focus")
    )
    goals_raw = (
        canonical_input.get("goals")
        or canonical_input.get("goal")
        or canonical_input.get("primaryGoal")
        or (canonical_input.get("preferences") or {}).get("primary_goal")
        or (nested_input.get("preferences") or {}).get("primary_goal")
    )
    goals = _normalize_context_phrase(_join_premium_values(goals_raw, "उपलब्ध नहीं"), "उपलब्ध नहीं")
    alignment_state = _alignment_state([mulank, bhagyank, name_number, mobile_vibration])
    strongest_metric, weakest_metric = _metric_extremes(metrics)
    category = SECTION_CATEGORY_MAP.get(key, "general")
    descriptor = SECTION_DESCRIPTOR.get(key, title)
    trait_pairs = TRAIT_BANK.get(category, TRAIT_BANK["general"])

    raw_summary = _sanitize_premium_value(_normalize_premium_body_text(raw_section.get("summary")))
    raw_strength = _sanitize_premium_value(_normalize_premium_body_text(raw_section.get("keyStrength")))
    raw_risk = _sanitize_premium_value(_normalize_premium_body_text(raw_section.get("keyRisk")))
    raw_action = _sanitize_premium_value(_normalize_premium_body_text(raw_section.get("practicalGuidance")))
    raw_explanations = _distinct_explanation_lines(
        raw_summary,
        _dedupe_lines([raw_strength, raw_risk, raw_action]),
    )[:4]

    summary = ""
    narrative = ""
    risk = ""
    action = ""
    bullets: List[str] = []
    profile_fields: List[Dict[str, str]] = []

    ai_has_content = _has_raw_ai_premium_content(
        raw_summary,
        raw_strength,
        raw_risk,
        raw_action,
        raw_explanations,
    )
    if ai_has_content:
        # AI-authored sections must render as-is; do not construct or mix fallback copy.
        ai_summary = raw_summary or (raw_explanations[0] if raw_explanations else "")
        ai_lines = raw_explanations
        if ai_summary and ai_lines and _normalize_premium_body_text(ai_lines[0]) == _normalize_premium_body_text(ai_summary):
            ai_lines = ai_lines[1:]
        if traits_override:
            traits = traits_override
        else:
            index = (mulank + bhagyank + name_number + mobile_vibration + len(key)) % len(trait_pairs)
            traits = list(trait_pairs[index])
        scores = _build_premium_scores(
            category,
            mulank=mulank,
            bhagyank=bhagyank,
            name_number=name_number,
            mobile_total=mobile_total,
            mobile_vibration=mobile_vibration,
            personal_year=personal_year,
            metrics=metrics,
        )
        return {
            "content_source": "ai",
            "summary_line": ai_summary,
            "traits": traits,
            "explanation_lines": ai_lines,
            "scores": scores,
            "bullets": [],
            "profile_fields": profile_fields,
        }

    normalized_challenge_text = _normalize_premium_challenge_for_key(
        key,
        canonical_input.get("currentProblem")
        or canonical_input.get("focusArea")
        or canonical_input.get("focus"),
        "उपलब्ध नहीं",
    )

    deterministic_numbers = {
        "pythagorean": pythagorean,
        "chaldean": chaldean,
        "mobile_analysis": mobile_analysis,
    }
    deterministic_input = {
        **canonical_input,
        "currentProblem": normalized_challenge_text,
        "focusArea": normalized_challenge_text,
        "primaryGoal": canonical_input.get("primaryGoal") or canonical_input.get("goal") or goals,
        "goal": canonical_input.get("goal") or canonical_input.get("primaryGoal") or goals,
        "incomeRangeMonthly": canonical_input.get("incomeRangeMonthly"),
        "debtRange": canonical_input.get("debtRange"),
        "industry": canonical_input.get("industry"),
        "occupation": canonical_input.get("occupation"),
        "relationshipStatus": canonical_input.get("relationshipStatus"),
        "businessName": canonical_input.get("businessName") or identity.get("business_name"),
        "nameVariations": canonical_input.get("nameVariations") or identity.get("name_variations"),
    }
    deterministic_scores = {
        "strongest_area": strongest_metric,
        "weakest_area": weakest_metric,
    }
    fallback_summary = _finalize_premium_output_text(
        _premium_section_summary(key, deterministic_numbers, deterministic_input),
        default="",
    )
    fallback_intro, fallback_detail, fallback_action = _premium_enterprise_body_blocks(
        key,
        deterministic_numbers,
        deterministic_input,
        deterministic_scores,
    )
    fallback_example = _finalize_premium_output_text(
        _premium_topic_example_line(
            key=key,
            ctx={
                "challenge_text": normalized_challenge_text,
                "goals": goals,
                "occupation": _safe_text(deterministic_input.get("industry") or deterministic_input.get("occupation")),
                "relationship_status": _safe_text(deterministic_input.get("relationshipStatus")),
                "business_name": _safe_text(deterministic_input.get("businessName")),
                "direction": direction,
                "day": day,
            },
        ),
        default="",
    )
    fallback_implication = _finalize_premium_output_text(
        _premium_topic_implication_line(
            key=key,
            ctx={
                "title": title,
                "challenge_text": normalized_challenge_text,
                "goals": goals,
            },
        ),
        default="",
    )
    fallback_lines = [fallback_intro, fallback_detail, fallback_implication, fallback_example, fallback_action]
    fallback_explanation_lines = _finalize_premium_explanation_lines(
        title=title,
        summary=fallback_summary,
        lines=fallback_lines[:8],
    )
    if key not in {"full_identity_profile", "core_numbers"} and fallback_summary and fallback_explanation_lines:
        if traits_override:
            traits = traits_override
        else:
            index = (mulank + bhagyank + name_number + mobile_vibration + len(key)) % len(trait_pairs)
            traits = list(trait_pairs[index])
        scores = _build_premium_scores(
            category,
            mulank=mulank,
            bhagyank=bhagyank,
            name_number=name_number,
            mobile_total=mobile_total,
            mobile_vibration=mobile_vibration,
            personal_year=personal_year,
            metrics=metrics,
        )
        return {
            "content_source": "template",
            "summary_line": fallback_summary,
            "traits": traits,
            "explanation_lines": fallback_explanation_lines,
            "scores": scores,
            "bullets": [],
            "profile_fields": profile_fields,
        }

    if key == "full_identity_profile":
        full_name = _sanitize_premium_value(canonical_input.get("fullName") or identity.get("full_name"))
        dob = _sanitize_premium_value(date_of_birth)
        mobile = _sanitize_premium_value(canonical_input.get("mobileNumber") or identity.get("mobile_number"))
        city = _sanitize_premium_value(canonical_input.get("city") or canonical_input.get("currentCity") or identity.get("city"))
        gender = _sanitize_premium_value(canonical_input.get("gender") or identity.get("gender"))
        email = _sanitize_premium_value(canonical_input.get("email") or identity.get("email"))
        focus = _normalize_context_phrase(
            canonical_input.get("currentProblem")
            or canonical_input.get("focusArea")
            or canonical_input.get("focus")
            or focus_text,
            "जीवन दिशा",
        )
        name_variations_raw = canonical_input.get("nameVariations") or identity.get("name_variations") or []
        name_variations_list = [
            item
            for item in _safe_list(name_variations_raw)
            if _sanitize_premium_value(item, "") and _sanitize_premium_value(item, "") != full_name
        ]
        name_variations = _join_premium_values(name_variations_list, "उपलब्ध नहीं")
        birth_place = ", ".join(
            [part for part in [
                _safe_text(birth_details.get("birthplace_city")),
                _safe_text(birth_details.get("birthplace_country")),
            ] if part]
        )
        birth_time = _sanitize_premium_value(
            (nested_input.get("birth_details") or {}).get("time_of_birth")
            or birth_details.get("time_of_birth")
        )
        birth_details_text = " | ".join(
            [
                f"तिथि {dob}" if dob != "उपलब्ध नहीं" else "",
                f"समय {birth_time}" if birth_time != "उपलब्ध नहीं" else "",
                f"स्थान {birth_place}" if birth_place else "",
            ]
        ).strip(" |") or "उपलब्ध नहीं"

        profile_fields = [
            {"label": "नाम", "value": full_name},
            {"label": "जन्मतिथि", "value": dob},
            {"label": "मोबाइल", "value": mobile},
            {"label": "शहर", "value": city},
            {"label": "लिंग", "value": gender},
            {"label": "ईमेल", "value": email},
            {"label": "फोकस", "value": focus},
            {"label": "लक्ष्य", "value": goals},
            {"label": "नाम विकल्प", "value": name_variations},
            {"label": "जन्म विवरण", "value": birth_details_text},
        ]

        summary = "प्रोफ़ाइल आपके दिए गए विवरण और अंक-ऊर्जाओं पर आधारित है।"
        narrative = (
            f"मूलांक { _format_number(mulank) } और भाग्यांक { _format_number(bhagyank) } आपकी मूल दिशा तय करते हैं। "
            f"नाम अंक { _format_number(name_number) } और मोबाइल ऊर्जा { _format_number(mobile_vibration) } आपके व्यवहार और संचार शैली को आकार देते हैं। "
            f"वर्तमान फोकस: {focus}।"
        )
        risk = "यदि लक्ष्य स्पष्ट नहीं होंगे तो ऊर्जा बिखर सकती है।"
        action = "एक मुख्य लक्ष्य चुनकर 21-दिवसीय अनुशासन तय करें।"
        bullets = [
            f"सिस्टम एलाइनमेंट: {alignment_state}",
            f"व्यक्तिगत वर्ष: {_format_number(personal_year)}",
        ]

    elif key == "core_numbers":
        summary = f"मूलांक { _format_number(mulank) } और भाग्यांक { _format_number(bhagyank) } आपके मुख्य आधार हैं।"
        narrative = (
            f"नाम अंक { _format_number(name_number) }, मोबाइल ऊर्जा { _format_number(mobile_vibration) } और ईमेल ऊर्जा { _format_number(email_number) } "
            f"मिलकर आपकी निर्णय-गति और सार्वजनिक छवि को तय करते हैं।"
        )
        risk = "अंकों में दूरी होने पर निर्णयों में खिंचाव महसूस हो सकता है।"
        action = "सबसे स्थिर अंक के अनुरूप दिनचर्या और प्राथमिकताएँ सेट करें।"
        bullets = [
            f"डेस्टिनी: {_format_number(destiny)}",
            f"एक्सप्रेशन: {_format_number(expression)}",
            f"एलाइनमेंट: {alignment_state}",
        ]

    elif key == "advanced_name_numerology":
        summary = f"नाम अंक { _format_number(name_number) } आपकी अभिव्यक्ति ऊर्जा को परिभाषित करता है।"
        narrative = (
            f"नाम ऊर्जा आपके संवाद, भरोसे और पहचान की तीव्रता तय करती है। "
            f"यदि नाम अंक { _format_number(name_number) } और भाग्यांक { _format_number(bhagyank) } में सामंजस्य है, तो स्पष्टता बढ़ती है।"
        )
        risk = "नाम की अलग-अलग वर्तनी पहचान को कमजोर कर सकती है।"
        action = "एक स्थिर वर्तनी अपनाकर सभी दस्तावेज़ों में वही उपयोग करें।"
        bullets = [f"समर्थक अंक: {_join_numbers(supportive_numbers, default='-')}"]

    elif key == "karmic_name_analysis":
        summary = "नाम ऊर्जा से जुड़े कर्मिक पैटर्न इस अनुभाग में सामने आते हैं।"
        narrative = (
            f"नाम अंक { _format_number(name_number) } और भाग्यांक { _format_number(bhagyank) } बार-बार आने वाली सीखों को दर्शाते हैं। "
            f"इन पैटर्न को समझकर आप अपनी प्रतिक्रिया-शैली को संतुलित कर सकते हैं।"
        )
        risk = "पुराने पैटर्न पर टिके रहने से प्रगति धीमी हो सकती है।"
        action = "हर सप्ताह एक व्यवहारिक सुधार तय कर उसका ट्रैक रखें।"
        bullets = [f"वर्तमान फोकस: {focus_text}"]

    elif key == "planetary_name_support_mapping":
        summary = f"नाम ऊर्जा पर {planet_hi} का प्रभाव प्रमुख रूप से दिखता है।"
        narrative = (
            f"यह प्रभाव {qualities_hi} जैसे गुणों को सक्रिय करता है और नाम से जुड़े निर्णयों में दिशा देता है। "
            f"तत्व: {element_hi}।"
        )
        risk = "ग्रह-समर्थन का अति-उपयोग निर्णयों को कठोर बना सकता है।"
        action = f"{planet_hi} के दिन ({_safe_text(day) or '—'}) और दिशा ({direction}) में महत्त्वपूर्ण काम करें।"
        bullets = [f"मुख्य गुण: {qualities_hi}"]

    elif key == "multi_name_correction_options":
        summary = "एक से अधिक नाम विकल्पों में ऊर्जा का सूक्ष्म अंतर दिखता है।"
        narrative = (
            "विकल्पों की ऊर्जा अलग-अलग सामाजिक प्रभाव देती है। चुने हुए विकल्प को स्थिर रखना ही सर्वोत्तम परिणाम देता है।"
        )
        risk = "बहुत अधिक विकल्प पहचान में भ्रम पैदा कर सकते हैं।"
        action = "2 से 3 व्यावहारिक विकल्प चुनकर उसी पर टिके रहें।"
        bullets = [f"विकल्प: {_join_premium_values(canonical_input.get('nameVariations') or [], 'उपलब्ध नहीं')}"]

    elif key == "name_optimization_scoring":
        summary = f"नाम अनुकूलन स्कोर का संकेत: {alignment_state}।"
        narrative = (
            f"नाम अंक { _format_number(name_number) } और मूलांक { _format_number(mulank) } का सामंजस्य स्कोर को तय करता है। "
            f"मज़बूत क्षेत्र: {strongest_metric}, ध्यान योग्य: {weakest_metric}।"
        )
        risk = "यदि स्कोर कमजोर है तो पहचान-विश्वास में कमी आ सकती है।"
        action = "नाम में छोटे सुधार करके ऊर्जा को संतुलित रखें।"
        bullets = [f"समर्थक अंक: {_join_numbers(supportive_numbers, default='-')}"]

    elif key == "prefix_suffix_advanced_logic":
        summary = "प्रिफिक्स/सुफिक्स नाम ऊर्जा को सूक्ष्म रूप से बदलते हैं।"
        narrative = (
            f"नाम अंक { _format_number(name_number) } को मूलांक { _format_number(mulank) } या भाग्यांक { _format_number(bhagyank) } के साथ मिलाने पर सामंजस्य बेहतर हो सकता है।"
        )
        risk = "अत्यधिक जोड़ से नाम की स्पष्टता कम हो सकती है।"
        action = "केवल आवश्यक और छोटे जोड़ ही अपनाएँ।"
        bullets = [f"लक्ष्य सामंजस्य: {alignment_state}"]

    elif key == "mobile_numerology_advanced":
        summary = f"मोबाइल योगफल { _format_number(mobile_total) } और ऊर्जा { _format_number(mobile_vibration) } प्रमुख संकेत देते हैं।"
        narrative = (
            f"मोबाइल ऊर्जा और जीवन अंक का मेल {compatibility_hi} प्रकृति दिखाता है। "
            f"यह संचार शैली और निर्णय गति पर असर डालता है।"
        )
        risk = "यदि मेल कम है तो संवाद में असंगति दिख सकती है।"
        action = "महत्वपूर्ण कॉल/निर्णय उसी समय करें जब आप सबसे स्थिर हों।"
        bullets = [f"प्रमुख अंक: {_join_numbers(dominant_digits, default='-')}"]

    elif key == "mobile_digit_micro_analysis":
        summary = "मोबाइल अंकों के वितरण से सूक्ष्म ऊर्जा पैटर्न बनता है।"
        narrative = (
            f"प्रमुख अंक {_join_numbers(dominant_digits, default='-')} दोहराव को दर्शाते हैं, जबकि अनुपस्थित अंक {_join_numbers(missing_digits, default='-')} संभावित खालीपन दिखाते हैं।"
        )
        risk = "अत्यधिक दोहराव से एक ही व्यवहार-पैटर्न बढ़ सकता है।"
        action = "अनुपस्थित अंकों से जुड़ी आदतों पर ध्यान दें।"
        bullets = [
            f"दोहराव: {_join_numbers(repeating_digits, default='-')}",
            f"अनुपस्थित: {_join_numbers(missing_digits, default='-')}",
        ]

    elif key == "mobile_energy_forecasting":
        summary = "मोबाइल ऊर्जा का प्रभाव वर्तमान वार्षिक चक्र से जुड़ता है।"
        narrative = (
            f"व्यक्तिगत वर्ष {_format_number(personal_year)} में मोबाइल ऊर्जा { _format_number(mobile_vibration) } निर्णयों की गति तय कर सकता है। "
            "यह चरण संचार की स्पष्टता पर निर्भर रहेगा।"
        )
        risk = "अत्यधिक तेज़ निर्णय असंतुलन पैदा कर सकते हैं।"
        action = "सप्ताह में एक दिन संचार समीक्षा और प्राथमिकता तय करें।"

    elif key == "name_mobile_alignment":
        summary = f"नाम अंक { _format_number(name_number) } और मोबाइल ऊर्जा { _format_number(mobile_vibration) } का संबंध {alignment_state} है।"
        narrative = (
            "जब नाम और मोबाइल ऊर्जा एक दिशा में हों, तो आपकी सार्वजनिक छवि अधिक स्थिर रहती है।"
        )
        risk = "मेल कमजोर होने पर बाहरी संदेश असंगत हो सकता है।"
        action = "एक स्थिर संवाद शैली अपनाएँ और उसी पर टिके रहें।"

    elif key == "dob_name_alignment":
        summary = f"जन्म अंक { _format_number(mulank) } और नाम अंक { _format_number(name_number) } के बीच सामंजस्य देखा जाता है।"
        narrative = "जन्म ऊर्जा आपकी स्वाभाविक प्रतिक्रिया तय करती है और नाम ऊर्जा बाहरी प्रस्तुति को संतुलित करती है।"
        risk = "दोनों में अधिक दूरी होने पर आत्मविश्वास में गिरावट हो सकती है।"
        action = "प्रोफ़ाइल में वही नाम-वर्तनी रखें जो सबसे स्थिर लगे।"

    elif key == "dob_mobile_alignment":
        summary = f"जन्म अंक { _format_number(mulank) } और मोबाइल ऊर्जा { _format_number(mobile_vibration) } का मेल {alignment_state} है।"
        narrative = "यह मेल रोज़मर्रा की प्रतिक्रिया और संचार ऊर्जा को प्रभावित करता है।"
        risk = "मेल कमजोर होने पर थकान और निर्णय-भ्रम बढ़ सकता है।"
        action = "महत्त्वपूर्ण कॉल से पहले 2-3 मिनट का मानसिक रीसेट रखें।"

    elif key == "full_system_alignment_score":
        summary = f"पूर्ण सिस्टम एलाइनमेंट स्थिति: {alignment_state}।"
        narrative = (
            f"मूलांक, भाग्यांक, नाम अंक और मोबाइल ऊर्जा का संयुक्त व्यवहार आपकी कुल स्थिरता तय करता है। "
            f"मज़बूत क्षेत्र: {strongest_metric}, सुधार क्षेत्र: {weakest_metric}।"
        )
        risk = "कमजोर क्षेत्र को नजरअंदाज करने से परिणाम धीमे हो सकते हैं।"
        action = "सुधार क्षेत्र पर 21-दिवसीय अनुशासन लागू करें।"
        bullets = _format_metric_bullets(metrics)[:4]

    elif key == "strength_vs_risk_matrix":
        summary = f"ताकत: {strongest_metric} | जोखिम: {weakest_metric}"
        narrative = "यह मैट्रिक्स बताता है कि किस क्षेत्र में स्वाभाविक समर्थन है और किसमें सतर्कता चाहिए।"
        risk = f"यदि {weakest_metric} कमजोर रहा तो प्रगति धीमी हो सकती है।"
        action = f"{weakest_metric} से जुड़ा साप्ताहिक रिव्यू और सुधार तय करें।"

    elif key == "life_area_scores":
        summary = "जीवन-क्षेत्र स्कोर आपके मुख्य क्षेत्रों की स्थिति दिखाते हैं।"
        narrative = "स्कोर यह बताते हैं कि किस क्षेत्र में स्थिरता है और कहाँ सुधार की जरूरत है।"
        risk = "कम स्कोर वाले क्षेत्रों में निर्णयों का दबाव बढ़ सकता है।"
        action = "प्राथमिकता वाले 2 क्षेत्रों पर फोकस रखें।"
        bullets = _format_metric_bullets(metrics)

    elif key == "mulank_deep_analysis":
        trait = NUMBER_TRAITS_HI.get(mulank, {"strength": "स्थिरता", "risk": "अनिश्चितता"})
        summary = f"मूलांक { _format_number(mulank) } आपकी स्वाभाविक प्रतिक्रिया तय करता है।"
        narrative = f"इस अंक से {trait['strength']} सक्रिय होती है और निर्णयों में दिशा मिलती है।"
        risk = f"यदि यह असंतुलित रहा तो {trait['risk']} बढ़ सकती है।"
        action = "रोज़ाना एक स्थिर आदत जोड़कर संतुलन रखें।"

    elif key == "bhagyank_destiny_roadmap":
        trait = NUMBER_TRAITS_HI.get(bhagyank, {"strength": "दिशा", "risk": "भटकाव"})
        summary = f"भाग्यांक { _format_number(bhagyank) } आपकी दीर्घकालिक दिशा दिखाता है।"
        narrative = f"यह अंक आपको {trait['strength']} की ओर ले जाता है और जीवन-थीम तय करता है।"
        risk = f"गलत समय पर निर्णय लेने से {trait['risk']} हो सकता है।"
        action = "लक्ष्यों को व्यक्तिगत वर्ष के साथ संरेखित करें।"

    elif key == "lo_shu_grid_advanced":
        summary = f"उपस्थित अंक: {_join_numbers(_safe_list(numerology_core.get('loshu_grid', {}).get('present_numbers')), default='-')} | अनुपस्थित अंक: {_join_numbers(_safe_list(numerology_core.get('loshu_grid', {}).get('missing_numbers')), default='-')}"
        narrative = "लो-शू ग्रिड ऊर्जा संतुलन और व्यवहारिक झुकाव बताता है।"
        risk = "अनुपस्थित अंक वाले क्षेत्रों में अनुशासन की कमी हो सकती है।"
        action = "अनुपस्थित अंक से जुड़ी आदतों पर छोटे सुधार लागू करें।"

    elif key == "planetary_influence_mapping":
        summary = f"प्रमुख ग्रह प्रभाव: {planet_hi}"
        narrative = f"{planet_hi} आपके निर्णय-स्वर और ऊर्जा प्रवाह को प्रभावित करता है।"
        risk = "अत्यधिक ग्रह-प्रभाव से प्रतिक्रिया कठोर हो सकती है।"
        action = f"{planet_hi} के अनुकूल दिन/दिशा का समर्थन लें।"

    elif key == "current_planetary_phase":
        summary = f"वर्तमान चरण {planet_hi} ऊर्जा के साथ जुड़ा है।"
        narrative = "इस चरण में निर्णयों में स्पष्टता और स्थिरता बढ़ाने पर ध्यान देना चाहिए।"
        risk = "अचानक बदलाव से असंतुलन बढ़ सकता है।"
        action = "हर सप्ताह एक स्थिर निर्णय नियम लागू करें।"

    elif key == "upcoming_transit_highlights":
        summary = "आगामी गोचर संकेत निर्णय समय को प्रभावित कर सकते हैं।"
        narrative = "आने वाले 90 दिनों में योजना और अनुशासन से प्रगति अधिक स्थिर होगी।"
        risk = "बिना योजना के बड़े निर्णय जोखिम बढ़ा सकते हैं।"
        action = "महत्वपूर्ण निर्णयों से पहले 48 घंटे का विचार समय रखें।"

    elif key == "personal_year_analysis":
        trait = NUMBER_TRAITS_HI.get(personal_year, {"strength": "परिवर्तन", "risk": "अनिश्चितता"})
        summary = f"व्यक्तिगत वर्ष { _format_number(personal_year) } का मुख्य संकेत {trait['strength']} है।"
        narrative = "इस वर्ष का टोन आपकी प्राथमिकताओं और गति को तय करता है।"
        risk = f"यदि यह असंतुलित रहा तो {trait['risk']} बढ़ सकती है।"
        action = "साल की शुरुआत में तीन मुख्य लक्ष्य तय करें।"

    elif key == "monthly_cycle_analysis":
        summary = "मासिक चक्र में ऊर्जा का उतार-चढ़ाव अपेक्षित है।"
        narrative = "हर माह के पहले सप्ताह को योजना, दूसरे को क्रियान्वयन और तीसरे को समीक्षा के लिए रखें।"
        risk = "अनियमित चक्र से फोकस टूट सकता है।"
        action = "मासिक लक्ष्य और समीक्षा निश्चित दिन पर करें।"

    elif key == "critical_decision_windows":
        summary = "निर्णय समय-खिड़कियाँ स्थिरता बनाए रखने में मदद करती हैं।"
        narrative = f"{day or 'उचित दिन'} और {direction} दिशा में किए गए निर्णय अधिक सहायक हो सकते हैं।"
        risk = "जल्दबाज़ी में निर्णय लेने से जोखिम बढ़ सकता है।"
        action = "महत्वपूर्ण निर्णयों के लिए पूर्व-निर्धारित समय चुनें।"

    elif key == "wealth_cycle_analysis":
        summary = "धन चक्र का आधार वित्त अनुशासन है।"
        narrative = f"वित्त अनुशासन स्कोर { _safe_int(metrics.get('financial_discipline_index'), 0) }/100 है, जो गति और स्थिरता बताता है।"
        risk = "यदि खर्च असंतुलित रहे तो बचत प्रभावित होगी।"
        action = "साप्ताहिक वित्त समीक्षा और एक बचत नियम तय करें।"

    elif key == "career_growth_timeline":
        summary = "करियर विकास स्थिरता और निर्णय स्पष्टता से जुड़ा है।"
        narrative = f"जीवन स्थिरता { _safe_int(metrics.get('life_stability_index'), 0) } और निर्णय स्पष्टता { _safe_int(metrics.get('confidence_score'), 0) }/100 के अनुसार ग्रोथ गति तय होगी।"
        risk = "लक्ष्य अस्पष्ट होने पर ग्रोथ धीमी हो सकती है।"
        action = "त्रैमासिक लक्ष्य और कौशल-सुधार योजना बनाएं।"

    elif key == "relationship_timing_patterns":
        summary = "संबंधों की टाइमिंग भावनात्मक संतुलन से जुड़ी है।"
        narrative = f"भावनात्मक संतुलन स्कोर { _safe_int(metrics.get('emotional_regulation_index'), 0) }/100 है, जिससे संबंधों का प्रवाह तय होगा।"
        risk = "अस्थिर भावनात्मक चक्र से गलतफहमियाँ बढ़ सकती हैं।"
        action = "नियमित संवाद और स्पष्ट सीमाएँ तय करें।"

    elif key == "dynamic_lucky_numbers":
        summary = "गतिशील शुभ अंक आपके वर्तमान चक्र में सहायता देते हैं।"
        narrative = "इन अंकों का उपयोग निर्णय और योजना के दौरान सहायक रह सकता है।"
        risk = "अंधा पालन करने से निर्णय गुणवत्ता घट सकती है।"
        action = "शुभ अंकों को प्राथमिकता संकेत की तरह उपयोग करें।"
        bullets = [f"शुभ अंक: {_join_numbers(supportive_numbers, default='-')}"]

    elif key == "situational_caution_numbers":
        summary = "कुछ अंक स्थितिजन्य सावधानी की मांग करते हैं।"
        narrative = "इन अंकों के प्रभाव में निर्णय अधिक सोच-समझकर करें।"
        risk = "जल्दबाजी से नुकसान हो सकता है।"
        action = "सावधानी अंकों के दिनों में बड़े फैसले टालें।"
        bullets = [f"सावधानी अंक: {_join_numbers(caution_numbers, default='-')}"]

    elif key == "neutral_number_strategy_usage":
        neutral_numbers = _dedupe_phrases([str(item) for item in [mulank, bhagyank, name_number] if item])
        summary = "तटस्थ अंक स्थिरता बनाए रखने में सहायक होते हैं।"
        narrative = "इन अंकों का उपयोग नियमित कार्यों और छोटे निर्णयों में किया जा सकता है।"
        risk = "तटस्थ अंकों का अत्यधिक उपयोग ऊर्जा को स्थिर कर सकता है।"
        action = "तटस्थ अंकों को बैकअप संकेत की तरह रखें।"
        bullets = [f"तटस्थ अंक: {', '.join(neutral_numbers) if neutral_numbers else 'उपलब्ध नहीं'}"]

    elif key == "color_strategy":
        summary = "रंग रणनीति मानसिक संतुलन को मजबूत करती है।"
        narrative = f"आपकी ऊर्जा के लिए सुझाए गए रंग: {colors}।"
        risk = "अत्यधिक गहरे रंग ऊर्जा को भारी बना सकते हैं।"
        action = "कपड़ों और कार्यस्थल में सुझाए गए रंग शामिल करें।"

    elif key == "energy_objects_recommendation":
        summary = "ऊर्जा वस्तुएँ स्थिरता और फोकस को सहारा देती हैं।"
        narrative = f"उपयुक्त रत्न/ऊर्जा वस्तु: {gemstone}।"
        risk = "गलत चयन से अपेक्षित लाभ नहीं मिलेगा।"
        action = "उपयोग से पहले उचित सलाह और समय तय करें।"

    elif key == "advanced_remedies_engine":
        summary = "उन्नत उपाय आपके कमजोर क्षेत्रों को संतुलित करते हैं।"
        narrative = f"दिशा {direction}, रंग {colors} और मंत्र का संयुक्त उपयोग ऊर्जा स्थिर करता है।"
        risk = "अनियमितता से असर कम हो सकता है।"
        action = "21 दिनों का नियमित उपाय चक्र अपनाएँ।"
        bullets = [
            f"नाम सुधार: {_format_number(name_number)}",
            f"अंक रणनीति: {_join_numbers(supportive_numbers, default='-')}",
            f"मंत्र: {mantra}",
            f"दिशा मार्गदर्शन: {direction}",
            f"स्थान संरेखण: {direction}",
        ]

    elif key == "business_brand_naming":
        business_number = _safe_int(business_analysis.get("business_number"), 0)
        summary = "व्यवसाय/ब्रांड नाम का अंक व्यावसायिक प्रभाव तय करता है।"
        narrative = f"ब्रांड अंक { _format_number(business_number) } और नाम अंक { _format_number(name_number) } का मेल भरोसा बढ़ाता है।"
        risk = "असंतुलित नाम से ब्रांड स्पष्टता घट सकती है।"
        action = "ब्रांड नाम को स्थिर और यादगार रखें।"

    elif key == "signature_energy_analysis":
        dominant_vowel = _hindi_only_text(swar_profile.get("dominantVowel"), "उपलब्ध नहीं")
        dominant_quality = _hindi_only_text(swar_profile.get("dominantQuality"), "उपलब्ध नहीं")
        summary = "हस्ताक्षर ऊर्जा सूक्ष्म पहचान संकेत देती है।"
        narrative = (
            f"प्रमुख स्वर {dominant_vowel or '—'} आपकी ऊर्जा टोन बनाता है और गुणवत्ता {dominant_quality or 'उपलब्ध नहीं'} संकेत करती है।"
        )
        risk = "यदि हस्ताक्षर बदलते रहें तो पहचान अस्थिर हो सकती है।"
        action = "एक स्थिर हस्ताक्षर पैटर्न अपनाएँ।"

    elif key == "mobile_optimization_strategy":
        summary = "मोबाइल अनुकूलन रणनीति संचार स्थिरता बढ़ाती है।"
        narrative = (
            f"मोबाइल ऊर्जा { _format_number(mobile_vibration) } और जीवन अंक { _format_number(bhagyank) } के अनुसार उपयोग पैटर्न तय करें।"
        )
        risk = "अनियमित उपयोग से फोकस टूट सकता है।"
        action = "महत्वपूर्ण कॉल के लिए निश्चित समय स्लॉट और उपयोग सीमा तय करें।"
        bullets = [f"प्रमुख अंक: {_join_numbers(dominant_digits, default='-')}"]

    elif key == "life_strategy_recommendations":
        summary = "जीवन रणनीति आपके लक्ष्यों और अंक-ऊर्जा को जोड़ती है।"
        narrative = f"वर्तमान फोकस {focus_text} और लक्ष्य {goals} के अनुसार 90-दिवसीय योजना बनाएं।"
        risk = "लक्ष्य बिखरे होने पर ऊर्जा कमजोर हो सकती है।"
        action = "एक मुख्य लक्ष्य चुनकर शेष लक्ष्यों को सहायक भूमिका दें।"
        bullets = [
            "अल्पकाल: अगले 14 दिन का स्पष्ट लक्ष्य",
            "मध्यमकाल: 60 दिन की प्रगति तालिका",
            "दीर्घकाल: 6 माह का संरेखण लक्ष्य",
        ]

    elif key == "priority_action_plan":
        summary = "प्राथमिक कार्य योजना अगले 30-90 दिनों का रोडमैप देती है।"
        narrative = f"कमजोर क्षेत्र {weakest_metric} पर आधारित तीन प्राथमिक कदम तय करें।"
        risk = "बिना प्राथमिकता के प्रयास बिखर सकते हैं।"
        action = "हर सप्ताह एक measurable सुधार दर्ज करें।"
        bullets = [
            f"7 दिन: {weakest_metric} पर छोटा सुधार",
            "30 दिन: अनुशासन आधारित ट्रैकिंग",
            "90 दिन: परिणाम समीक्षा और नई दिशा",
        ]

    elif key == "risk_alerts_and_mitigation":
        summary = "जोखिम चेतावनी कमजोर क्षेत्रों में सतर्कता देती है।"
        narrative = f"{weakest_metric} कमजोर होने पर निर्णयों में दबाव बढ़ सकता है।"
        risk = "यदि इसे नजरअंदाज किया तो प्रगति धीमी होगी।"
        action = "सावधानी अंकों और स्थिर रूटीन से संतुलन रखें।"
        bullets = [f"सावधानी अंक: {_join_numbers(caution_numbers, default='-')}"]

    elif key == "premium_summary_narrative":
        summary = "प्रीमियम सार आपके पूरे प्रोफ़ाइल का निष्कर्ष है।"
        narrative = (
            f"मूलांक { _format_number(mulank) }, भाग्यांक { _format_number(bhagyank) }, नाम अंक { _format_number(name_number) } "
            f"और मोबाइल ऊर्जा { _format_number(mobile_vibration) } मिलकर आपकी जीवन-दिशा तय करते हैं। "
            f"मुख्य फोकस {focus_text} और लक्ष्य {goals} हैं।"
        )
        risk = f"कमजोर क्षेत्र {weakest_metric} पर सतर्कता आवश्यक है।"
        action = "साप्ताहिक समीक्षा और अनुशासन से स्थिर प्रगति सुनिश्चित करें।"

    else:
        summary = f"{title} के लिए प्रमुख संकेत इस अनुभाग में दिए गए हैं।"
        narrative = "यह अनुभाग आपके इनपुट और संख्यात्मक ऊर्जा के आधार पर तैयार किया गया है।"
        risk = "यदि अनुशासन कमजोर हुआ तो प्रभाव घट सकता है।"
        action = "एक स्थिर रूटीन अपनाकर दिशा स्पष्ट रखें।"

    extra_line = ""
    if category == "name":
        extra_line = f"नाम ऊर्जा {_format_number(name_number)} संकेत की दिशा तय करती है।"
    elif category == "mobile":
        extra_line = f"मोबाइल ऊर्जा {_format_number(mobile_vibration)} निर्णय लय पर असर डालती है।"
    elif category == "alignment":
        extra_line = f"अंकों का तालमेल {alignment_state} दिखता है।"
    elif category == "karmic":
        extra_line = f"वर्तमान फोकस {focus_text} में सुधार चक्र सक्रिय है।"
    elif category == "career_money":
        extra_line = f"{strongest_metric} में समर्थन है, {weakest_metric} पर सुधार चाहिए।"
    elif category == "relationship":
        extra_line = "संबंधों में स्थिरता भावनात्मक संतुलन पर निर्भर रहती है।"
    elif category == "planetary":
        extra_line = f"{planet_hi} ऊर्जा इस चरण में दिशा देती है।"
    elif category == "timing":
        extra_line = f"समय चयन से निर्णय गुणवत्ता बेहतर होती है।"
    elif category == "remedy":
        extra_line = f"दिशा {direction} और रंग {colors} से संतुलन बनता है।"
    elif category == "strategy":
        extra_line = f"प्राथमिकता स्पष्ट रहने पर परिणाम स्थिर होते हैं।"
    else:
        extra_line = f"{descriptor} पर ध्यान देने से स्पष्टता बढ़ती है।"

    explanation_lines = _dedupe_lines([extra_line, narrative, risk, action])
    fillers = [
        f"{descriptor} के संकेत आपके अगले कदम स्पष्ट करते हैं।",
        "साप्ताहिक समीक्षा से स्थिरता बनी रहती है।",
        "अनुशासन बनाए रखने से परिणाम मजबूत होते हैं।",
        f"व्यक्तिगत वर्ष {_format_number(personal_year)} में स्थिर निर्णय लाभ देंगे।",
    ]
    for line in fillers:
        if len(explanation_lines) >= 4:
            break
        explanation_lines.extend(_dedupe_lines([line]))
    explanation_lines = explanation_lines[:4]

    if traits_override:
        traits = traits_override
    else:
        index = (mulank + bhagyank + name_number + mobile_vibration + len(key)) % len(trait_pairs)
        traits = list(trait_pairs[index])

    scores = _build_premium_scores(
        category,
        mulank=mulank,
        bhagyank=bhagyank,
        name_number=name_number,
        mobile_total=mobile_total,
        mobile_vibration=mobile_vibration,
        personal_year=personal_year,
        metrics=metrics,
    )

    return {
        "summary_line": _sanitize_premium_value(summary),
        "traits": traits,
        "explanation_lines": explanation_lines,
        "scores": scores,
        "bullets": [item for item in bullets if _safe_text(item)],
        "profile_fields": profile_fields,
    }

def _as_uri(path: Path) -> str:
    if path.exists():
        return path.resolve().as_uri()
    return ""


def _as_image_src(path: Path, max_dim: int = 220) -> str:
    if not path.exists():
        return ""
    try:
        from PIL import Image

        with Image.open(path) as image:
            image = image.copy()
            image.thumbnail((max_dim, max_dim))
            buffer = BytesIO()
            has_alpha = (
                "A" in image.getbands()
                or image.info.get("transparency") is not None
            )
            if has_alpha:
                if image.mode not in ("RGBA", "LA"):
                    image = image.convert("RGBA")
                image.save(
                    buffer,
                    format="PNG",
                    optimize=True,
                    compress_level=9,
                )
                mime = "image/png"
            else:
                if image.mode != "RGB":
                    image = image.convert("RGB")
                image.save(
                    buffer,
                    format="JPEG",
                    quality=68,
                    optimize=True,
                    progressive=True,
                )
                mime = "image/jpeg"
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception:
        mime, _ = mimetypes.guess_type(str(path))
        mime = mime or "image/png"
        try:
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            return _as_uri(path)
        return f"data:{mime};base64,{encoded}"

    if not encoded:
        return _as_uri(path)
    return f"data:{mime};base64,{encoded}"


def _as_background_src(path: Path, max_dim: int = 680) -> str:
    if not path.exists():
        return ""
    try:
        from PIL import Image

        with Image.open(path) as image:
            image = image.convert("RGB")
            image.thumbnail((max_dim, max_dim))
            buffer = BytesIO()
            image.save(
                buffer,
                format="JPEG",
                quality=44,
                optimize=True,
                progressive=True,
            )
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{encoded}"
    except Exception:
        return _as_uri(path)


def _build_context(data: Dict[str, Any], watermark: bool) -> Dict[str, Any]:
    payload = data or {}
    identity = payload.get("identity") or {}
    birth_details = payload.get("birth_details") or {}
    meta = payload.get("meta") or {}

    metrics = payload.get("core_metrics") or {}
    metric_explanations = payload.get("metric_explanations") or {}
    metrics_spine = payload.get("metrics_spine") or {}
    numerology_core = payload.get("numerology_core") or {}

    primary_insight = payload.get("primary_insight") or {}
    architecture_text = payload.get("numerology_architecture") or {}
    archetype = payload.get("archetype_intelligence") or {}
    loshu = payload.get("loshu_diagnostic") or {}
    planetary = payload.get("planetary_mapping") or {}
    deficit_model = payload.get("structural_deficit_model") or {}
    circadian = payload.get("circadian_alignment") or {}
    environment = payload.get("environment_alignment") or {}
    vedic = payload.get("vedic_remedy_protocol") or {}
    execution = payload.get("execution_plan") or {}
    report_sections = payload.get("report_sections") if isinstance(payload.get("report_sections"), list) else []
    report_blueprint = payload.get("report_blueprint") or {}
    canonical_input = payload.get("normalizedInput") if isinstance(payload.get("normalizedInput"), dict) else {}
    deterministic = payload.get("deterministic") if isinstance(payload.get("deterministic"), dict) else {}
    nested_input = (
        deterministic.get("normalizedInputNested")
        if isinstance(deterministic.get("normalizedInputNested"), dict)
        else {}
    )
    plan_tier = _safe_text(
        meta.get("plan_tier")
        or report_blueprint.get("plan_tier"),
        "basic",
    ).lower()

    has_structured_basic_sections = any(
        isinstance(item, dict) and _safe_text(item.get("key")).startswith("basic_")
        for item in report_sections
    )

    if plan_tier == "basic" and has_structured_basic_sections:
        section_payloads = _legacy_sections_to_payloads(report_sections)
    else:
        section_payloads = payload.get("section_payloads") or {}
        if not isinstance(section_payloads, dict) or not section_payloads:
            section_payloads = _legacy_sections_to_payloads(report_sections)

    pythagorean = numerology_core.get("pythagorean") or {}
    chaldean = numerology_core.get("chaldean") or {}
    loshu_grid = numerology_core.get("loshu_grid") or {}

    # Keep BASIC concise so each section reads as a clean waterfall page.
    narrative_limit = 360 if plan_tier == "basic" else 580
    card_limit = 120 if plan_tier == "basic" else 140

    foundation = architecture_text.get("foundation") or pythagorean.get("life_path_number")
    left_pillar = architecture_text.get("left_pillar") or pythagorean.get("destiny_number")
    right_pillar = architecture_text.get("right_pillar") or pythagorean.get("expression_number")
    facade = architecture_text.get("facade") or chaldean.get("name_number")

    metric_rows: List[Dict[str, Any]] = []
    radar_labels: List[str] = []
    radar_values: List[int] = []

    for metric in METRIC_CONFIG:
        key = metric["key"]
        value = max(0, min(100, _safe_int(metrics.get(key), 50)))
        details = metric_explanations.get(key) if isinstance(metric_explanations, dict) else {}
        details = details if isinstance(details, dict) else {}

        meaning = _clip_text(
            details.get("meaning"),
            max_chars=card_limit,
            default="à¤¯à¤¹ score numerology à¤”à¤° intake data à¤¸à¥‡ à¤¨à¤¿à¤•à¤²à¤¾ deterministic signal à¤¹à¥ˆà¥¤",
        )
        driver = _clip_text(
            details.get("driver"),
            max_chars=card_limit,
            default="Primary driver inference profile à¤”à¤° behavior signals à¤ªà¤° à¤†à¤§à¤¾à¤°à¤¿à¤¤ à¤¹à¥ˆà¥¤",
        )
        risk = _clip_text(
            details.get("risk"),
            max_chars=card_limit,
            default="à¤‡à¤¸ area à¤®à¥‡à¤‚ low score execution quality à¤•à¥‹ à¤•à¤® à¤•à¤° à¤¸à¤•à¤¤à¤¾ à¤¹à¥ˆà¥¤",
        )
        improvement = _clip_text(
            details.get("improvement"),
            max_chars=card_limit,
            default="à¤‡à¤¸ metric à¤•à¥‡ à¤²à¤¿à¤ measurable 21-day practice install à¤•à¤°à¥‡à¤‚à¥¤",
        )

        metric_rows.append(
            {
                "label": metric["label"],
                "value": value,
                "status": _status_label(_safe_text(details.get("status"), _status_from_score(value))),
                "meaning": _hindi_major_text(meaning),
                "driver": _hindi_major_text(driver),
                "risk": _hindi_major_text(risk),
                "improvement": _hindi_major_text(improvement),
            }
        )

        radar_labels.append(metric["chart_label"])
        radar_values.append(value)

    present_numbers = _safe_list(loshu.get("present_numbers") or loshu_grid.get("present_numbers"))
    missing_numbers = _safe_list(loshu.get("missing_numbers") or loshu_grid.get("missing_numbers"))

    center_presence = loshu.get("center_presence")
    if isinstance(center_presence, bool):
        center_present = center_presence
    else:
        center_present = 5 in {_safe_int(item, 0) for item in present_numbers}

    architecture_svg = build_numerology_architecture_svg(
        foundation=foundation,
        left_pillar=left_pillar,
        right_pillar=right_pillar,
        facade=facade,
    )
    loshu_svg = build_loshu_grid_svg(
        grid_counts=loshu_grid.get("grid_counts") or {},
        missing_numbers=missing_numbers,
    )
    deficit_svg = build_structural_deficit_svg(deficit_model)
    planetary_svg = build_planetary_orbit_svg(planetary, numerology_core)

    brand_logo_uri = _as_image_src(ASSETS_ROOT / "branding" / "numai_logo.png", max_dim=56)
    if not brand_logo_uri:
        brand_logo_uri = _as_image_src(ASSETS_ROOT / "branding" / "logo.png", max_dim=56)

    deva_font_regular = _as_uri(ASSETS_ROOT / "fonts" / "NotoSansDevanagari-Regular.ttf")
    deva_font_bold = _as_uri(ASSETS_ROOT / "fonts" / "NotoSansDevanagari-Bold.ttf")

    full_name = _safe_text(
        canonical_input.get("fullName")
        or identity.get("full_name"),
        "Strategic Client",
    )
    display_dob = _format_display_date(
        canonical_input.get("dateOfBirth")
        or birth_details.get("date_of_birth")
        or identity.get("date_of_birth")
    )
    report_date = _format_timestamp(meta.get("generated_at"))
    cover_title = (
        "अंक जीवन मार्गदर्शन रिपोर्ट | Life Signify Basic Numerology Report"
        if plan_tier == "basic"
        else "लाइफ सिग्निफाई प्रीमियम न्यूमरोलॉजी रिपोर्ट | Life Signify Premium Numerology Report"
    )
    cover_subtitle = (
        "Pure Numerology + Quick Insight + Correction (हिंदी-प्रधान संस्करण)"
        if plan_tier == "basic"
        else "व्यक्तिगत अंकों, जीवन-चक्र और व्यावहारिक दिशा का विस्तृत विश्लेषण"
    )

    cover_ganesha_uri = _as_image_src(ASSETS_ROOT / "cover" / "ganesha.png", max_dim=168)
    cover_krishna_uri = _as_image_src(ASSETS_ROOT / "cover" / "krishna.png", max_dim=152)
    cover_ganesh_yantra_uri = (
        _as_image_src(ASSETS_ROOT / "cover" / "ganesh_yantra.png", max_dim=300)
        or _as_image_src(ASSETS_ROOT / "cover" / "ganesh_yantra.png.png", max_dim=300)
    )
    lotus_gold_uri = _as_image_src(ASSETS_ROOT / "lotus" / "lotus_gold.png", max_dim=72)
    lotus_chart_uri = (
        _as_image_src(ASSETS_ROOT / "lotus" / "lotus_numerology_chart.svg", max_dim=300)
        or _as_image_src(ASSETS_ROOT / "lotus" / "lotus_numerology_chart.png", max_dim=300)
        or lotus_gold_uri
    )
    mandala_bg_uri = _as_background_src(ASSETS_ROOT / "sacred" / "mandala_bg.png", max_dim=680)
    om_gold_uri = _as_image_src(ASSETS_ROOT / "sacred" / "om_gold.png", max_dim=72)
    chakra_icon_uri = _as_image_src(ASSETS_ROOT / "icons" / "chakra.png", max_dim=72)

    deity_uris = {
        "surya": _as_image_src(ASSETS_ROOT / "deities" / "surya.png", max_dim=72),
        "chandra": _as_image_src(ASSETS_ROOT / "deities" / "chandra.png", max_dim=72),
        "guru": _as_image_src(ASSETS_ROOT / "deities" / "guru.png", max_dim=72),
        "rahu": _as_image_src(ASSETS_ROOT / "deities" / "rahu.png", max_dim=72),
        "budh": _as_image_src(ASSETS_ROOT / "deities" / "budh.png", max_dim=72),
        "shukra": _as_image_src(ASSETS_ROOT / "deities" / "shukra.png", max_dim=72),
        "ketu": _as_image_src(ASSETS_ROOT / "deities" / "ketu.png", max_dim=72),
        "shani": _as_image_src(ASSETS_ROOT / "deities" / "shani.png", max_dim=72),
        "mangal": _as_image_src(ASSETS_ROOT / "deities" / "mangal.png", max_dim=72),
    }

    blueprint_sections = report_blueprint.get("sections") if isinstance(report_blueprint, dict) else []
    blueprint_sections = blueprint_sections or []
    blueprint_title_by_key = {
        _safe_text(item.get("key")): _safe_text(item.get("title"))
        for item in blueprint_sections
        if isinstance(item, dict) and _safe_text(item.get("key"))
    }
    ordered_basic_keys = [
        _safe_text(item.get("key"))
        for item in blueprint_sections
        if isinstance(item, dict) and _safe_text(item.get("key")) in BASIC_SECTION_KEYS
    ]

    if plan_tier == "basic":
        ordered_from_report_sections = [
            _safe_text(item.get("key"))
            for item in report_sections
            if isinstance(item, dict)
            and _safe_text(item.get("key")).startswith("basic_")
            and _safe_text(item.get("key")) in section_payloads
        ]
        if ordered_from_report_sections:
            ordered_basic_keys = ordered_from_report_sections
        elif not ordered_basic_keys:
            ordered_basic_keys = [key for key in BASIC_SECTION_KEYS if key in section_payloads]
    elif not ordered_basic_keys:
        ordered_basic_keys = [key for key in BASIC_SECTION_KEYS if key in section_payloads]

    icon_by_section = {
        "profile": chakra_icon_uri,
        "dashboard": lotus_gold_uri,
        "executive_summary": cover_ganesha_uri,
        "core_numbers": cover_krishna_uri,
        "number_interaction": chakra_icon_uri,
        "personality_profile": deity_uris["mangal"],
        "focus_snapshot": deity_uris["guru"],
        "personal_year": deity_uris["guru"],
        "lucky_dates": lotus_gold_uri,
        "color_alignment": chakra_icon_uri,
        "remedy": om_gold_uri,
        "closing_summary": lotus_gold_uri,
        "lo_shu_grid": deity_uris["rahu"],
        "missing_numbers": deity_uris["ketu"],
        "repeating_numbers": deity_uris["shani"],
        "mobile_numerology": deity_uris["budh"],
        "mobile_life_compatibility": deity_uris["chandra"],
        "career_financial": deity_uris["shukra"],
        "relationship_patterns": deity_uris["chandra"],
        "health_tendencies": deity_uris["surya"],
        "decision_style": deity_uris["budh"],
        "growth_blockers": deity_uris["shani"],
        "action_plan_90_days": chakra_icon_uri,
        "life_timeline": deity_uris["guru"],
        "strategic_life_theme": lotus_gold_uri,
        "leadership_archetype": deity_uris["mangal"],
        "wealth_strategy": deity_uris["shukra"],
        "opportunity_windows": deity_uris["surya"],
        "decision_timing": deity_uris["budh"],
        "roadmap_12_months": chakra_icon_uri,
        "outlook_3_years": deity_uris["guru"],
        "life_alignment_scorecard": lotus_gold_uri,
        "strategic_correction": om_gold_uri,
        "growth_blueprint": lotus_gold_uri,
        "executive_numerology_summary": cover_ganesha_uri,
        "core_numbers_analysis": cover_krishna_uri,
        "mulank_description": deity_uris["surya"],
        "bhagyank_description": deity_uris["guru"],
        "name_number_analysis": deity_uris["budh"],
        "number_interaction_analysis": chakra_icon_uri,
        "loshu_grid_interpretation": deity_uris["rahu"],
        "missing_numbers_analysis": deity_uris["ketu"],
        "repeating_numbers_impact": deity_uris["shani"],
        "mobile_number_numerology": deity_uris["budh"],
        "mobile_life_number_compatibility": deity_uris["chandra"],
        "email_numerology": deity_uris["budh"],
        "numerology_personality_profile": deity_uris["mangal"],
        "current_life_phase_insight": deity_uris["guru"],
        "career_financial_tendencies": deity_uris["shukra"],
        "relationship_compatibility_patterns": deity_uris["chandra"],
        "health_tendencies_from_numbers": deity_uris["surya"],
        "personal_year_forecast": deity_uris["guru"],
        "lucky_numbers_favorable_dates": lotus_gold_uri,
        "color_alignment": chakra_icon_uri,
        "remedies_lifestyle_adjustments": om_gold_uri,
        "closing_numerology_guidance": lotus_gold_uri,
    }
    diagram_by_section = {
        "core_numbers": "numerology_architecture",
        "number_interaction": "numerology_architecture",
        "lo_shu_grid": "loshu_grid",
        "missing_numbers": "loshu_grid",
        "repeating_numbers": "loshu_grid",
        "personal_year": "planetary_orbit",
        "lucky_dates": "planetary_orbit",
        "remedy": "structural_deficit",
        "closing_summary": "structural_deficit",
        "core_numbers_analysis": "numerology_architecture",
        "number_interaction_analysis": "numerology_architecture",
        "loshu_grid_interpretation": "loshu_grid",
        "missing_numbers_analysis": "loshu_grid",
        "repeating_numbers_impact": "loshu_grid",
        "personal_year_forecast": "planetary_orbit",
        "lucky_numbers_favorable_dates": "planetary_orbit",
        "remedies_lifestyle_adjustments": "structural_deficit",
        "closing_numerology_guidance": "structural_deficit",
    }
    diagram_svg_by_key = {
        "numerology_architecture": architecture_svg,
        "loshu_grid": loshu_svg,
        "planetary_orbit": planetary_svg,
        "structural_deficit": deficit_svg,
    }

    basic_sections: List[Dict[str, Any]] = []
    for key in ordered_basic_keys:
        section = section_payloads.get(key)
        if not isinstance(section, dict):
            continue
        is_profile_snapshot = key in {"profile", "profile_snapshot"}
        is_structured_basic = key.startswith("basic_")
        card_cap = 0 if is_structured_basic else (10 if plan_tier == "basic" else 6)
        bullet_cap = 20 if is_structured_basic else (10 if plan_tier == "basic" else 4)
        narrative_default = "" if is_structured_basic else "à¤‡à¤¨à¤ªà¥à¤Ÿ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚"

        cards = []
        for card in _safe_list(section.get("cards"))[:card_cap]:
            if not isinstance(card, dict):
                continue
            label = _hindi_major_text(_safe_text(card.get("label"), "-"), "-")
            value = _hindi_major_text(
                _clip_text(card.get("value"), max_chars=card_limit, default="à¤‡à¤¨à¤ªà¥à¤Ÿ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚"),
                "à¤‡à¤¨à¤ªà¥à¤Ÿ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚",
            )
            cards.append({"label": label, "value": value})

        bullets = [
            _hindi_major_text(_clip_text(item, max_chars=card_limit))
            for item in _safe_list(section.get("bullets"))
            if _safe_text(item)
        ][:bullet_cap]

        diagram_key = diagram_by_section.get(key)
        basic_sections.append(
            {
                "key": key,
                "title": _safe_text(
                    section.get("title"),
                    blueprint_title_by_key.get(key, key.replace("_", " ").title()),
                ),
                "narrative": _hindi_major_text(
                    _clip_text(section.get("narrative"), max_chars=narrative_limit, default=narrative_default),
                    narrative_default,
                ),
                "cards": cards,
                "bullets": bullets,
                "icon_uri": icon_by_section.get(key, chakra_icon_uri),
                "diagram_key": diagram_key or "",
                "diagram_svg": diagram_svg_by_key.get(diagram_key or "", ""),
                "single_page_layout": is_profile_snapshot,
                "profile_ui": _build_profile_snapshot_ui(
                    section=section,
                    full_name=full_name,
                    payload=payload,
                    identity=identity,
                    birth_details=birth_details,
                    pythagorean=pythagorean,
                    chaldean=chaldean,
                )
                if is_profile_snapshot
                else {},
            }
        )

    basic_section_pages = [
        {
            "page_number": index + 2,
            "section": section,
        }
        for index, section in enumerate(basic_sections)
    ]
    basic_total_pages = 1 + len(basic_sections)

    raw_sections = payload.get("sections") if isinstance(payload.get("sections"), list) else []
    raw_section_index = {
        _safe_text(section.get("sectionKey")): section
        for section in raw_sections
        if isinstance(section, dict) and _safe_text(section.get("sectionKey"))
    }

    premium_sections: List[Dict[str, Any]] = []
    if plan_tier == "enterprise":
        last_traits: List[str] = []
        last_category = ""
        trait_labels = {
            "name": "पहचान संकेत",
            "mobile": "व्यवहार संकेत",
            "alignment": "सामंजस्य बिंदु",
            "timing": "समय संकेत",
            "remedy": "सुधार संकेत",
            "closing": "मुख्य निष्कर्ष",
            "career_money": "रणनीतिक संकेत",
            "relationship": "संबंध संकेत",
            "strategy": "प्राथमिक संकेत",
            "general": "मुख्य गुण",
        }
        for key in ENTERPRISE_SECTIONS:
            raw_section = raw_section_index.get(key, {})
            title_hi = PREMIUM_HI_TITLES.get(
                key,
                _safe_text(raw_section.get("sectionTitle"), key.replace("_", " ").title()),
            )
            category = SECTION_CATEGORY_MAP.get(key, "general")
            trait_pairs = TRAIT_BANK.get(category, TRAIT_BANK["general"])
            seed = (len(key) + ENTERPRISE_SECTIONS.index(key)) % len(trait_pairs)
            traits_override = list(trait_pairs[seed])
            if traits_override == last_traits and len(trait_pairs) > 1:
                traits_override = list(trait_pairs[(seed + 1) % len(trait_pairs)])
            last_traits = traits_override
            premium_content = _build_premium_section_content(
                key=key,
                title=title_hi,
                raw_section=raw_section,
                identity=identity,
                birth_details=birth_details,
                canonical_input=canonical_input,
                nested_input=nested_input,
                numerology_core=numerology_core,
                metrics=metrics,
                pythagorean=pythagorean,
                chaldean=chaldean,
                traits_override=traits_override,
            )
            premium_content = _enforce_premium_numerology_structure(
                key=key,
                title=title_hi,
                payload=premium_content,
                identity=identity,
                birth_details=birth_details,
                canonical_input=canonical_input,
                numerology_core=numerology_core,
                metrics=metrics,
                pythagorean=pythagorean,
                chaldean=chaldean,
            )
            last_category = category
            base_summary_line = _finalize_premium_output_text(premium_content.get("summary_line"), default="")
            display_scores = [
                {
                    "label": _safe_text(score.get("label")),
                    "value": _safe_text(score.get("value")),
                }
                for score in premium_content.get("scores", [])[:4]
                if _safe_text(score.get("label")) and _safe_text(score.get("value"))
            ]
            explanation_lines: List[str] = [
                _finalize_premium_output_text(line, default="")
                for line in premium_content.get("explanation_lines", [])[:5]
                if _finalize_premium_output_text(line, default="")
            ]
            explanation_lines = [
                line
                for line in explanation_lines
                if re.sub(r"[\s\x00]+", "", line or "") != re.sub(r"[\s\x00]+", "", base_summary_line or "")
            ][:5]
            body_lines = list(explanation_lines)
            if key == "core_numbers":
                core_date_of_birth = (
                    canonical_input.get("dateOfBirth")
                    or birth_details.get("date_of_birth")
                    or identity.get("date_of_birth")
                )
                core_parsed = _parse_date(core_date_of_birth)
                core_mulank = _derive_mulank(core_date_of_birth)
                if core_mulank > 0:
                    base_summary_line = _finalize_premium_output_text(
                        f"आपका मूलांक {core_mulank} है।",
                        default="",
                    )
                mulank_calc_line = ""
                if core_parsed and core_mulank > 0:
                    mulank_calc_line = _finalize_premium_output_text(
                        f"गणना: {core_parsed.day} → {_sum_digits_text(core_parsed.day)} = {core_mulank}",
                        default="",
                    )
                core_body_lines: List[str] = []
                if mulank_calc_line:
                    core_body_lines.append(mulank_calc_line)
                core_body_lines.extend(body_lines)
                body_lines = _dedupe_lines(core_body_lines)

            premium_sections.append(
                {
                    "key": key,
                    "title": title_hi,
                    "subtitle": "",
                    "summary_line": base_summary_line,
                    "body_lines": body_lines,
                    "traits": [],
                    "trait_label": trait_labels.get(category, "मुख्य गुण"),
                    "explanation_lines": [],
                    "scores": display_scores,
                    "bullets": premium_content.get("bullets", [])[:6],
                    "profile_fields": premium_content.get("profile_fields", []),
                }
            )

    if premium_sections:
        premium_sections = _reduce_premium_report_phrase_repetition(premium_sections)
        premium_sections = [
            _finalize_premium_section_cleanup(section)
            for section in premium_sections
        ]

    premium_section_pages = [
        {"page_number": index + 2, "section": section}
        for index, section in enumerate(premium_sections)
    ]
    premium_total_pages = 1 + len(premium_sections) if premium_sections else 0

    return {
        "watermark": watermark,
        "report": payload,
        "meta": {
            "plan_tier": plan_tier,
            "report_date": report_date,
            "plan": plan_tier.upper(),
            "version": _safe_text(meta.get("report_version"), "6.0"),
            "engine_version": _safe_text(meta.get("engine_version"), "1.0.0"),
            "section_count": _safe_int(report_blueprint.get("section_count"), len(basic_sections)),
        },
        "cover": {
            "title": cover_title,
            "subtitle": cover_subtitle,
            "name": full_name,
            "dob": display_dob or "इनपुट उपलब्ध नहीं",
            "risk_band": _risk_band(metrics),
        },
        "primary_insight": {
            "core_archetype": _hindi_major_text(_safe_text(
                primary_insight.get("core_archetype")
                or (payload.get("numerology_archetype") or {}).get("archetype_name"),
                "Strategic Adaptive Profile",
            )),
            "strength": _hindi_major_text(_safe_text(
                primary_insight.get("strength")
                or (payload.get("executive_brief") or {}).get("key_strength"),
                "Pattern recognition and adaptive execution.",
            )),
            "critical_deficit": _hindi_major_text(_safe_text(
                primary_insight.get("critical_deficit")
                or (payload.get("executive_brief") or {}).get("key_risk"),
                "Decision structure under pressure requires calibration.",
            )),
            "stability_risk": _hindi_major_text(_safe_text(
                primary_insight.get("stability_risk"),
                _risk_band(metrics),
            )),
            "phase_1": _hindi_major_text(_safe_text(
                primary_insight.get("phase_1_diagnostic")
                or (payload.get("growth_blueprint") or {}).get("phase_1"),
                "Establish baseline rhythm and signal clarity.",
            )),
            "phase_2": _hindi_major_text(_safe_text(
                primary_insight.get("phase_2_blueprint")
                or (payload.get("growth_blueprint") or {}).get("phase_2"),
                "Build structural blueprint around weakest metric.",
            )),
            "phase_3": _hindi_major_text(_safe_text(
                primary_insight.get("phase_3_intervention_protocol")
                or (payload.get("growth_blueprint") or {}).get("phase_3"),
                "Run 21-day intervention protocol with checkpoints.",
            )),
            "narrative": _hindi_major_text(_clip_text(
                primary_insight.get("narrative")
                or (payload.get("executive_brief") or {}).get("summary"),
                max_chars=narrative_limit,
                default="Deterministic insight indicates that long-term scaling depends on consistency and disciplined execution.",
            )),
        },
        "metrics": {
            "rows": metric_rows,
            "radar_labels_json": json.dumps(radar_labels, ensure_ascii=False),
            "radar_values_json": json.dumps(radar_values, ensure_ascii=False),
            "risk_band": _risk_band(metrics),
            "spine": {
                "primary_strength": _hindi_major_text(_safe_text(
                    metrics_spine.get("primary_strength"),
                    metric_rows[0]["label"] if metric_rows else "Life Stability",
                )),
                "primary_deficit": _hindi_major_text(_safe_text(
                    metrics_spine.get("primary_deficit"),
                    metric_rows[-1]["label"] if metric_rows else "Karma Pressure",
                )),
                "structural_cause": _hindi_major_text(_clip_text(
                    metrics_spine.get("structural_cause"),
                    max_chars=180,
                    default="Current weakest axis is linked to structural pattern gaps and stress-reactivity.",
                )),
                "intervention_focus": _hindi_major_text(_clip_text(
                    metrics_spine.get("intervention_focus"),
                    max_chars=180,
                    default="Install 21-day rhythm and decision protocol before scale actions.",
                )),
            },
        },
        "architecture": {
            "foundation": _safe_text(foundation, "-"),
            "left_pillar": _safe_text(left_pillar, "-"),
            "right_pillar": _safe_text(right_pillar, "-"),
            "facade": _safe_text(facade, "-"),
            "narrative": _hindi_major_text(_clip_text(
                architecture_text.get("narrative"),
                max_chars=narrative_limit,
                default="Foundation numbers interact as a system. Life Path sets the core operating baseline, Destiny and Expression define strategic movement, and Name Number shapes social projection.",
            )),
        },
        "archetype": {
            "signature": _hindi_major_text(_clip_text(
                archetype.get("signature"),
                max_chars=narrative_limit,
                default="This archetype blends analytical depth and adaptive strategy.",
            )),
            "leadership_traits": _hindi_major_text(_clip_text(
                archetype.get("leadership_traits"),
                max_chars=200,
                default="Leads through pattern recognition, timing, and structured execution.",
            )),
            "shadow_traits": _hindi_major_text(_clip_text(
                archetype.get("shadow_traits"),
                max_chars=200,
                default="Under pressure, this profile can over-analyze and delay decisive action.",
            )),
            "growth_path": _hindi_major_text(_clip_text(
                archetype.get("growth_path"),
                max_chars=200,
                default="Install cadence, track behavior weekly, and refine decisions with written filters.",
            )),
        },
        "loshu": {
            "present_numbers": _join_numbers(present_numbers, default="-"),
            "missing_numbers": _join_numbers(missing_numbers, default="-"),
            "center_presence": "à¤‰à¤ªà¤¸à¥à¤¥à¤¿à¤¤ | Present" if center_present else "à¤…à¤¨à¥à¤ªà¤¸à¥à¤¥à¤¿à¤¤ | Missing",
            "energy_imbalance": _hindi_major_text(_clip_text(
                loshu.get("energy_imbalance"),
                max_chars=120,
                default="Energy distribution suggests selective strength with patchable blind spots.",
            )),
            "narrative": _hindi_major_text(_clip_text(
                loshu.get("narrative"),
                max_chars=narrative_limit,
                default="Lo Shu geometry highlights where behavior is naturally stable versus where conscious design is required.",
            )),
            "missing_number_meanings": [
                _hindi_major_text(_clip_text(item, max_chars=100))
                for item in _safe_list(loshu.get("missing_number_meanings"))
                if _safe_text(item)
            ][:3],
        },
        "planetary": {
            "background_forces": _hindi_major_text(_clip_text(
                planetary.get("background_forces"),
                max_chars=190,
                default="Planetary map indicates background strategic pressure and momentum channels.",
            )),
            "primary_intervention_planet": _hindi_major_text(_safe_text(
                planetary.get("primary_intervention_planet"),
                "Budh",
            )),
            "calibration_cluster": _hindi_major_text(_clip_text(
                planetary.get("calibration_cluster"),
                max_chars=120,
                default="clarity, discipline, measured response",
            )),
            "narrative": _hindi_major_text(_clip_text(
                planetary.get("narrative"),
                max_chars=narrative_limit,
                default="Planetary mapping is treated as a calibration system for intervention, not a prediction table.",
            )),
        },
        "deficit": {
            "deficit": _hindi_major_text(_clip_text(
                deficit_model.get("deficit") or deficit_model.get("structural_deficit"),
                max_chars=140,
                default="Missing center 5",
            )),
            "symptom": _hindi_major_text(_clip_text(
                deficit_model.get("symptom") or deficit_model.get("behavioral_symptom"),
                max_chars=140,
                default="Decision instability during high-noise phases.",
            )),
            "patch": _hindi_major_text(_clip_text(
                deficit_model.get("patch") or deficit_model.get("engineered_patch"),
                max_chars=140,
                default="Deploy a daily protocol with measurable decision filters.",
            )),
            "summary": _hindi_major_text(_clip_text(
                deficit_model.get("summary"),
                max_chars=220,
                default="Deficit-symptom-patch framework translates numerology into operational behavior.",
            )),
        },
        "circadian": {
            "morning": _hindi_major_text(_clip_text(
                circadian.get("morning_routine"),
                max_chars=170,
                default="Start with light exposure, breath reset, and one strategic intention.",
            )),
            "work": _hindi_major_text(_clip_text(
                circadian.get("work_alignment"),
                max_chars=170,
                default="Anchor the first deep work block to the highest-leverage outcome.",
            )),
            "evening": _hindi_major_text(_clip_text(
                circadian.get("evening_shutdown"),
                max_chars=170,
                default="Close with device slowdown, review, and next-day priority lock.",
            )),
            "narrative": _hindi_major_text(_clip_text(
                circadian.get("narrative"),
                max_chars=220,
                default="Rhythm quality directly affects decision quality and emotional recovery.",
            )),
        },
        "environment": {
            "physical_space": _hindi_major_text(_clip_text(
                environment.get("physical_space"),
                max_chars=170,
                default="Use low-clutter zones for deep work, admin, and decompression.",
            )),
            "color_alignment": _hindi_major_text(_clip_text(
                environment.get("color_alignment"),
                max_chars=170,
                default="Use calming and grounding palettes in workspace and device themes.",
            )),
            "mobile_number_analysis": _hindi_major_text(_clip_text(
                environment.get("mobile_number_analysis"),
                max_chars=170,
                default="Mobile vibration signal should support focus and communication stability.",
            )),
            "digital_behavior": _hindi_major_text(_clip_text(
                environment.get("digital_behavior"),
                max_chars=170,
                default="Reduce notification noise and avoid high-impact decisions late at night.",
            )),
            "narrative": _hindi_major_text(_clip_text(
                environment.get("narrative"),
                max_chars=220,
                default="Environment and digital behavior are treated as strategic levers for stability.",
            )),
        },
        "vedic": {
            "focus": _hindi_major_text(_clip_text(
                vedic.get("focus"),
                max_chars=120,
                default="Primary focus: stabilize weakest intelligence metric.",
            )),
            "code": _safe_text(vedic.get("code"), "Om Budhaya Namah"),
            "parameter": _hindi_major_text(_clip_text(
                vedic.get("parameter"),
                max_chars=120,
                default="21 days x 108 chants with fixed timing.",
            )),
            "output": _hindi_major_text(_clip_text(
                vedic.get("output"),
                max_chars=120,
                default="Donate food or learning support weekly.",
            )),
            "purpose": _hindi_major_text(_clip_text(
                vedic.get("purpose"),
                max_chars=200,
                default="Remedy protocol aligns attention, discipline, and planetary calibration.",
            )),
            "pronunciation": _safe_text(vedic.get("pronunciation"), ""),
            "planetary_alignment": _hindi_major_text(_clip_text(
                vedic.get("planetary_alignment"),
                max_chars=120,
                default="Intervention aligned to dominant planetary pattern.",
            )),
        },
        "execution": {
            "install_rhythm": _hindi_major_text(_clip_text(
                execution.get("install_rhythm"),
                max_chars=140,
                default="Days 1-7: install rhythm, reset sleep, and simplify priorities.",
            )),
            "deploy_anchor": _hindi_major_text(_clip_text(
                execution.get("deploy_anchor"),
                max_chars=140,
                default="Days 8-14: deploy metric anchor and enforce decision rules.",
            )),
            "run_protocol": _hindi_major_text(_clip_text(
                execution.get("run_protocol"),
                max_chars=140,
                default="Days 15-21: run intervention without breaks and track checkpoints.",
            )),
            "summary": _hindi_major_text(_clip_text(
                execution.get("summary"),
                max_chars=220,
                default="Execution consistency converts insight into measurable life stability.",
            )),
            "checkpoints": [
                _hindi_major_text(_clip_text(item, max_chars=120))
                for item in _safe_list(execution.get("checkpoints"))
                if _safe_text(item)
            ][:3],
        },
        "diagrams": {
            "numerology_architecture": architecture_svg,
            "loshu_grid": loshu_svg,
            "structural_deficit": deficit_svg,
            "planetary_orbit": planetary_svg,
        },
        "basic_report": {
            "intro_sections": basic_sections[:2],
            "section_pages": basic_section_pages,
            "all_sections": basic_sections,
            "total_pages": basic_total_pages,
        },
        "premium_report": {
            "section_pages": premium_section_pages,
            "all_sections": premium_sections,
            "total_pages": premium_total_pages,
        },
        "assets": {
            "brand_logo_uri": brand_logo_uri,
            "deva_font_regular": deva_font_regular,
            "deva_font_bold": deva_font_bold,
            "cover_ganesha_uri": cover_ganesha_uri,
            "cover_krishna_uri": cover_krishna_uri,
            "cover_ganesh_yantra_uri": cover_ganesh_yantra_uri,
            "lotus_gold_uri": lotus_gold_uri,
            "lotus_chart_uri": lotus_chart_uri,
            "mandala_bg_uri": mandala_bg_uri,
            "om_gold_uri": om_gold_uri,
            "chakra_icon_uri": chakra_icon_uri,
            "deity_uris": deity_uris,
        },
    }


def _render_html(context: Dict[str, Any]) -> str:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    plan_tier = _safe_text((context.get("meta") or {}).get("plan_tier"), "basic").lower()
    if plan_tier == "basic":
        template_name = BASIC_TEMPLATE_NAME
    elif plan_tier == "enterprise":
        template_name = PREMIUM_TEMPLATE_NAME
    else:
        template_name = STRATEGIC_TEMPLATE_NAME
    template = env.get_template(template_name)
    return template.render(context)


def _render_pdf_with_playwright(html_content: str) -> bytes:
    if sync_playwright is None:
        raise RuntimeError(
            "Playwright is not installed. Install dependency with `pip install playwright` and browser runtime with `playwright install chromium`."
        )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1240, "height": 1754})
            page.set_content(html_content, wait_until="networkidle")
            page.emulate_media(media="print")

            try:
                page.wait_for_function("window.__numaiReady === true", timeout=20000)
            except PlaywrightError:
                logger.warning("Timed out waiting for Chart.js readiness flag; continuing PDF render.")

            pdf_bytes = page.pdf(
                format="A4",
                print_background=True,
                margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
                prefer_css_page_size=True,
            )
            browser.close()
            return pdf_bytes
    except PlaywrightError as exc:
        message = str(exc)
        if "Executable doesn't exist" in message:
            raise RuntimeError(
                "Playwright Chromium runtime is missing. Rebuild backend image so Dockerfile installs it, "
                "or run `python -m playwright install --with-deps chromium` inside the backend container."
            ) from exc
        raise RuntimeError(f"Playwright PDF generation failed: {exc}") from exc


def _optimize_pdf_bytes(pdf_bytes: bytes) -> bytes:
    if PdfReader is None or PdfWriter is None:
        return pdf_bytes

    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        writer = PdfWriter(clone_from=reader)

        for page in writer.pages:
            try:
                page.compress_content_streams()
            except Exception:
                continue

        writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)

        output = BytesIO()
        writer.write(output)
        optimized = output.getvalue()
        if optimized and len(optimized) < len(pdf_bytes):
            logger.info(
                "Optimized PDF size from %s bytes to %s bytes",
                len(pdf_bytes),
                len(optimized),
            )
            return optimized
        return pdf_bytes
    except Exception:
        logger.exception("Post-processing PDF optimization failed; using original bytes")
        return pdf_bytes


def generate_report_pdf(data: Dict[str, Any], watermark: bool = False) -> BytesIO:
    context = _build_context(data, watermark=watermark)
    if _safe_text((context.get("meta") or {}).get("plan_tier"), "basic").lower() == "enterprise":
        _assert_valid_premium_render_context(context)
    html_content = _render_html(context)
    html_content = _sanitize_rendered_html(html_content)
    if _safe_text((context.get("meta") or {}).get("plan_tier"), "basic").lower() == "enterprise":
        _assert_core_numbers_page_contract(context, html_content)
        _assert_no_post_traits_body_blocks(html_content)
        _assert_no_broken_hindi_html(html_content)
        if '<ul class="tag-list">' in html_content:
            raise AssertionError("Premium HTML still contains post-Key-Traits body blocks.")
        malformed = _detect_malformed_premium_tokens(html_content)
        if malformed:
            raise AssertionError(f"Premium HTML still contains malformed Hindi tokens: {malformed}")
        mixed = _detect_mixed_premium_challenge_text(html_content)
        if mixed:
            raise AssertionError(f"Premium HTML still contains unnormalized mixed challenge text: {mixed}")
    pdf_bytes = _render_pdf_with_playwright(html_content)
    pdf_bytes = _optimize_pdf_bytes(pdf_bytes)
    buffer = BytesIO(pdf_bytes)
    buffer.seek(0)
    return buffer

