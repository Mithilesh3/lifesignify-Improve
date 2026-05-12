from __future__ import annotations

from typing import Dict, Optional, Any
import re

from app.core.config import settings
from app.modules.reports.pipeline_types import DeterministicPipelineOutput
from app.modules.numerology.knowledge_store import get_prompt_notes
from app.modules.reports.plan_config import PlanConfig
from app.modules.reports.problem_policy_config import merge_category_fields

PROBLEM_CATEGORY_POLICY = {
    "finance": {
        "focusTokens": ["debt", "loan", "cashflow", "savings", "emi", "budget", "financial discipline"],
        "mustInclude": ["cash-protection discipline", "weekly money review cadence"],
        "avoidWhenPrimary": [],
    },
    "career": {
        "focusTokens": ["career", "job", "work", "interview", "promotion", "execution", "business growth"],
        "mustInclude": ["daily execution priorities", "outcome review cadence"],
        "avoidWhenPrimary": ["debt-only remedy framing", "loan-first framing when not requested"],
    },
    "confidence": {
        "focusTokens": ["confidence", "visibility", "hesitation", "self-expression", "public speaking"],
        "mustInclude": ["small visible actions", "decision-confidence routine"],
        "avoidWhenPrimary": ["debt-only remedy framing", "cashflow-only advice"],
    },
    "consistency": {
        "focusTokens": ["consistency", "discipline", "routine", "focus", "procrastination", "execution rhythm"],
        "mustInclude": ["no-skip routine protocol", "weekly reset structure"],
        "avoidWhenPrimary": ["debt-only remedy framing", "finance-only corrective plan"],
    },
    "general": {
        "focusTokens": ["current problem", "primary challenge", "execution", "measurable progress"],
        "mustInclude": ["challenge-specific actions", "21-day measurable protocol"],
        "avoidWhenPrimary": ["template-only generic remedy bundle"],
    },
}

SECTION_EXECUTION_ORDER = []

CHALLENGE_DIMENSIONS = {
    "communication": ["clarity", "timing", "confidence", "response-quality"],
    "consistency": ["routine", "discipline", "follow-through", "focus"],
    "confidence": ["visibility", "self-belief", "decision-speed", "presence"],
    "finance": ["cashflow", "debt-control", "saving-habit", "risk-discipline"],
    "career": ["execution", "positioning", "skill-depth", "promotion-strategy"],
    "relationship": ["empathy", "boundaries", "trust", "communication"],
    "health": ["energy", "sleep", "stress", "recovery"],
    "study": ["focus", "retention", "expression", "practice-rhythm"],
    "education": ["focus", "retention", "expression", "practice-rhythm"],
    "business": ["positioning", "client-trust", "sales-rhythm", "decision-clarity"],
}

GOAL_DIMENSIONS = {
    "study": ["focus", "retention", "expression", "practice-rhythm"],
    "career": ["execution", "visibility", "promotion", "skill-depth"],
    "business": ["revenue-quality", "positioning", "client-trust", "decision-clarity"],
    "finance": ["saving-rate", "debt-control", "cashflow", "risk-discipline"],
    "relationship": ["stability", "communication", "trust", "boundaries"],
    "health": ["energy", "sleep", "stress", "recovery"],
}

NARRATIVE_NORMALIZATION_RULES = {
    "unable to focous": "focus issues",
    "unable to focus": "focus issues",
    "focous": "focus",
    "confindence": "confidence",
    "confidance": "confidence",
    "decesion": "decision",
    "strees": "stress",
}


def _normalize_narrative_phrase(text: str) -> str:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return ""
    for source, target in NARRATIVE_NORMALIZATION_RULES.items():
        normalized = normalized.replace(source, target)
    normalized = re.sub(r"\s+", " ", normalized).strip(" ,|/-")
    return normalized

SECTION_ROLE_HINTS = {
    "advanced_name_numerology": {
        "role": "Public identity and first impression",
        "angle": "explain how the present name creates first impression, social recall, credibility, and visible identity in the outer world",
        "avoidThemes": ["karmic backlog", "self-sabotage cycles", "name correction options", "prefix suffix advice", "optimization scoring"],
        "template": {
            "fieldSchema": {
                "summary": "identity summary and visible impression",
                "keyStrength": "public effect and expression style",
                "keyRisk": "how first impression can distort or limit perception",
                "practicalGuidance": "expression advice only",
            },
            "focusOnly": ["public identity", "expression style", "first impression"],
            "mustAvoid": ["remedies", "karmic block explanation", "score interpretation", "name correction list"],
            "paragraphLogic": [
                "Describe the outer image and visible impression created by the current name",
                "Explain how expression style, communication tone, and recall value affect public interactions",
                "Connect that first-impression pattern to the user's challenge from an external-perception angle",
                "Close with image-positioning guidance only, not remedies or routines",
            ],
            "closingStyle": "identity-positioning guidance",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "karmic_name_analysis": {
        "role": "Karmic and self-sabotage pattern",
        "angle": "focus on hidden friction, repeated self-undermining loops, emotional traps, and karmic drag linked to the present name signal",
        "avoidThemes": ["public identity summary", "first impression language", "prefix suffix advice", "scoring language", "mobile effects"],
        "template": {
            "fieldSchema": {
                "summary": "hidden repeating inner pattern",
                "keyStrength": "what awareness can interrupt this pattern",
                "keyRisk": "trigger and self-sabotage pathway",
                "practicalGuidance": "caution guidance only",
            },
            "focusOnly": ["repeating inner pattern", "self-sabotage", "emotional block"],
            "mustAvoid": ["public identity explanation", "first impression recap", "score interpretation", "name variation advice"],
            "paragraphLogic": [
                "Identify the inner repeating pattern triggered by the current name vibration",
                "Explain how that pattern becomes self-sabotage under stress or uncertainty",
                "Relate the pattern to the user's challenge from an emotional-block angle",
                "Close with inner-awareness guidance only, not public-image advice or routines",
            ],
            "closingStyle": "inner-pattern reflection",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "planetary_name_support_mapping": {
        "role": "Activated strengths by name energy",
        "angle": "show which strengths, talents, and productive behaviors get amplified by the current name vibration and how they can serve the user's challenge and goal",
        "avoidThemes": ["repeat name meaning", "correction option list", "mobile discussion", "karmic recap", "first impression recap"],
        "template": {
            "fieldSchema": {
                "summary": "support energy theme",
                "keyStrength": "where this support helps the user's goal most",
                "keyRisk": "where support gets wasted or underused",
                "practicalGuidance": "how to use the support energy",
            },
            "focusOnly": ["planetary support themes", "activated strengths", "energy-backed capacities"],
            "mustAvoid": ["karmic explanation", "public identity recap", "score explanation", "correction options"],
            "paragraphLogic": [
                "Map the supportive energetic or planetary themes activated by the current name",
                "Explain which strengths become easier to access because of that support",
                "Connect those strengths to the user's goal from a capacity-building angle",
                "Close with strength-activation guidance only, not karmic repair or correction logic",
            ],
            "closingStyle": "strength-activation guidance",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "multi_name_correction_options": {
        "role": "Name variation and usage strategy",
        "angle": "present how full name, short name, professional usage, or alternate spelling should be used in different contexts to support the challenge and goal",
        "avoidThemes": ["repeat base analysis", "repeat karmic reading", "scoring explanation", "prefix suffix logic", "planetary strength recap"],
        "template": {
            "fieldSchema": {
                "summary": "name-form options overview",
                "keyStrength": "which form suits which context",
                "keyRisk": "where wrong usage creates mismatch",
                "practicalGuidance": "public-name or nickname strategy",
            },
            "focusOnly": ["name form comparison", "nickname/public-name use", "usage strategy"],
            "mustAvoid": ["repeat name-energy explanation", "karmic recap", "score explanation", "prefix suffix logic"],
            "paragraphLogic": [
                "Compare likely effects of full name, short name, nickname, or public-facing usage forms",
                "Explain when one form is better for visibility, trust, intimacy, or professional setting",
                "Relate name-form choice to the user's challenge from a context-of-use angle",
                "Close with usage-strategy guidance only, not score interpretation or correction logic",
            ],
            "closingStyle": "context-based usage strategy",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "name_optimization_scoring": {
        "role": "Name fit and optimization score explanation",
        "angle": "explain why the current name is a strong, average, or weak fit for the full numerology system and what the score means in practice",
        "avoidThemes": ["repeat correction list", "repeat karmic meaning", "mobile analysis", "prefix suffix tips", "same variation strategy advice"],
        "template": {
            "fieldSchema": {
                "summary": "current alignment score meaning",
                "keyStrength": "what the score confirms as aligned",
                "keyRisk": "what the score reveals as misaligned",
                "practicalGuidance": "score interpretation only",
            },
            "focusOnly": ["alignment status", "score meaning", "fit explanation"],
            "mustAvoid": ["generic advice", "name variation strategy", "prefix suffix usage", "karmic recap"],
            "paragraphLogic": [
                "State whether the current name appears strongly aligned, moderately aligned, or weakly aligned",
                "Explain what the score means in practical terms for consistency, trust, or momentum",
                "Clarify why the score is at that level using fit language, not broad name-energy narration",
                "Close with score-based implication guidance only, not generic action coaching",
            ],
            "closingStyle": "score-interpretation implication",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "prefix_suffix_advanced_logic": {
        "role": "Prefix suffix logic and advanced name guidance",
        "angle": "explain when prefixes, suffixes, initials, or formal-vs-informal presentation should be used, and when they should be avoided",
        "avoidThemes": ["repeat scoring", "repeat base name reading", "repeat option list", "mobile overlap", "same usage strategy wording"],
        "template": {
            "fieldSchema": {
                "summary": "correction logic overview",
                "keyStrength": "when prefix, suffix, or formatting helps",
                "keyRisk": "when formatting creates excess or dilution",
                "practicalGuidance": "practical naming-format guidance",
            },
            "focusOnly": ["correction logic", "prefix/suffix effect", "practical name-format guidance"],
            "mustAvoid": ["page 06 usage comparison", "page 07 score explanation", "broad name-energy recap", "karmic explanation"],
            "paragraphLogic": [
                "Explain the logic behind prefixes, suffixes, initials, or formal formatting choices",
                "Show when such adjustments help and when they create excess or dilution",
                "Relate format logic to the user's challenge from a presentation-structure angle",
                "Close with practical formatting guidance only, not score talk or option comparison",
            ],
            "closingStyle": "formatting-logic guidance",
            "banPhrases": [],
        },
        "cluster": "name-analysis",
    },
    "mobile_numerology_advanced": {
        "role": "Mobile effect on behavior and communication",
        "angle": "analyze how the phone number shapes daily behavior, response style, speaking tone, and communication impact in real interactions",
        "avoidThemes": ["digit frequency detail", "forecast wording", "alignment explanation", "generic communication advice", "stress-response analysis"],
        "cluster": "mobile-analysis",
    },
    "mobile_digit_micro_analysis": {
        "role": "Stress-response and decision rhythm",
        "angle": "use the mobile digit pattern to explain pressure response, decision tempo, hesitation, impulsive moves, and mental rhythm under stress",
        "avoidThemes": ["overall mobile summary", "forecasting advice", "alignment explanation", "generic mobile recommendation", "communication-style recap"],
        "cluster": "mobile-analysis",
    },
    "mobile_energy_forecasting": {
        "role": "Near-term mobile energy forecast",
        "angle": "explain the next-phase mobile energy trend, where momentum may rise, where friction may build, and how the number may affect short-term outcomes",
        "avoidThemes": ["digit-by-digit recap", "overall mobile vibration recap", "alignment recap", "timing-career advice", "same stress-response wording"],
        "cluster": "mobile-analysis",
    },
    "name_mobile_alignment": {
        "role": "Name and mobile match",
        "angle": "compare the identity signal of the name with the communication signal of the mobile number and explain where they support or disturb each other",
        "avoidThemes": ["dob alignment wording", "system score wording", "mobile-only recap", "name-only recap", "forecast recap", "stress-response recap", "generic timing advice"],
        "cluster": "alignment-analysis",
    },
    "dob_name_alignment": {
        "role": "DOB and name match",
        "angle": "measure whether the current name supports the birth pattern, life path, and inborn direction shown by date-of-birth energy",
        "avoidThemes": ["mobile interaction recap", "system score recap", "dob-mobile recap", "generic alignment language", "same timing suggestion"],
        "cluster": "alignment-analysis",
    },
    "dob_mobile_alignment": {
        "role": "DOB and mobile match",
        "angle": "show whether the mobile number supports or disturbs the natural birth-energy pattern and day-to-day execution flow",
        "avoidThemes": ["name-mobile recap", "birth-name recap", "system score recap", "generic compatibility copy", "same timing suggestion"],
        "cluster": "alignment-analysis",
    },
    "full_system_alignment_score": {
        "role": "Overall alignment score explanation",
        "angle": "synthesize name, dob, and mobile into one coherent alignment verdict and explain what the score means in real-life functioning",
        "avoidThemes": ["pairwise alignment explanations", "generic summary of all previous pages", "mobile recap", "name recap", "same timing language"],
        "cluster": "alignment-analysis",
    },
    "strength_vs_risk_matrix": {
        "role": "Strengths versus risks matrix",
        "angle": "convert the alignment result into a matrix of strongest supports versus active liabilities instead of repeating matching mechanics",
        "avoidThemes": ["alignment mechanics recap", "score recap only", "generic caution language", "timing overlap", "same score explanation"],
        "cluster": "alignment-analysis",
    },
    "life_area_scores": {
        "role": "Life-area score interpretation",
        "angle": "interpret how the system alignment affects different life areas such as career, money, emotional balance, and stability",
        "avoidThemes": ["pairwise alignment recap", "same score explanation", "same strengths-risks matrix wording", "generic timing suggestion"],
        "cluster": "alignment-analysis",
    },
    "current_planetary_phase": {
        "role": "Current phase reading",
        "angle": "diagnose the present energetic climate and what it demands right now",
        "avoidThemes": ["future windows recap", "career advice reuse", "relationship advice reuse", "general timing filler"],
        "cluster": "timing-cluster",
    },
    "upcoming_transit_highlights": {
        "role": "Near-future timing highlights",
        "angle": "show upcoming shifts and transitions, not current-state advice",
        "avoidThemes": ["current phase recap", "career roadmap reuse", "relationship timing reuse", "general caution repeat"],
        "cluster": "timing-cluster",
    },
    "personal_year_analysis": {
        "role": "Personal-year mission",
        "angle": "interpret the annual theme and its decision style for this year",
        "avoidThemes": ["monthly cadence recap", "career advice reuse", "relationship advice reuse", "transit recap"],
        "cluster": "timing-cluster",
    },
    "monthly_cycle_analysis": {
        "role": "Monthly cadence planning",
        "angle": "break the annual theme into month-level rhythm and pacing",
        "avoidThemes": ["personal year recap", "career timeline reuse", "relationship timing reuse", "same action list"],
        "cluster": "timing-cluster",
    },
    "critical_decision_windows": {
        "role": "Decision-window filter",
        "angle": "identify when caution, speed, patience, or review are best for major decisions",
        "avoidThemes": ["career roadmap recap", "relationship timing recap", "repeat monthly advice", "generic timing language"],
        "cluster": "timing-cluster",
    },
    "wealth_cycle_analysis": {
        "role": "Wealth timing lens",
        "angle": "focus on money rhythm, capital caution, and income stability cycles only",
        "avoidThemes": ["career progression advice", "relationship timing advice", "general annual theme recap", "generic prosperity filler"],
        "cluster": "timing-cluster",
    },
    "career_growth_timeline": {
        "role": "Career trajectory map",
        "angle": "focus on positioning, effort sequence, and growth stages in career only",
        "avoidThemes": ["wealth cycle reuse", "relationship timing reuse", "planetary recap", "same risk sentence from timing pages"],
        "cluster": "timing-cluster",
    },
    "relationship_timing_patterns": {
        "role": "Relationship rhythm map",
        "angle": "focus on emotional timing, communication windows, and partnership rhythm only",
        "avoidThemes": ["career advice reuse", "wealth advice reuse", "same caution windows recap", "generic emotional filler"],
        "cluster": "timing-cluster",
    },
    "business_brand_naming": {
        "role": "Brand identity strategy",
        "angle": "if business data exists, analyze brand naming; otherwise convert to personal branding and visible identity strategy",
        "avoidThemes": ["signature advice reuse", "final remedy recap", "generic branding filler", "same conclusion language"],
        "cluster": "closing-cluster",
    },
    "signature_energy_analysis": {
        "role": "Signature and self-presentation",
        "angle": "focus on signature stroke authority or self-presentation cues if signature data is sparse",
        "avoidThemes": ["brand naming recap", "mobile optimization recap", "same closing advice", "generic authority filler"],
        "cluster": "closing-cluster",
    },
    "mobile_optimization_strategy": {
        "role": "Communication optimization strategy",
        "angle": "turn the mobile analysis into a practical optimization strategy, not repeat diagnosis",
        "avoidThemes": ["repeat mobile vibration analysis", "brand recap", "same remedy plan", "same conclusion wording"],
        "cluster": "closing-cluster",
    },
    "life_strategy_recommendations": {
        "role": "Integrated life strategy",
        "angle": "convert earlier diagnostics into coordinated life strategy across challenge and goal",
        "avoidThemes": ["recycled analysis summaries", "same remedy bullets", "same action plan language", "generic closing summary"],
        "cluster": "closing-cluster",
    },
    "priority_action_plan": {
        "role": "Priority execution plan",
        "angle": "give the sequence of immediate actions and implementation order",
        "avoidThemes": ["broad analysis recap", "same remedy sentences", "same risk summary", "generic motivational close"],
        "cluster": "closing-cluster",
    },
    "risk_alerts_and_mitigation": {
        "role": "Risk control protocol",
        "angle": "focus on prevention rules, warning signs, and mitigation actions",
        "avoidThemes": ["action plan recap", "broad analysis recap", "same remedy wording", "same summary sentence"],
        "cluster": "closing-cluster",
    },
    "premium_summary_narrative": {
        "role": "Premium closing synthesis",
        "angle": "close the report with an elevated synthesis, not recycled analysis or duplicate remedy copy",
        "avoidThemes": ["full analysis recap", "same action list", "same risk warnings", "same branding or signature advice"],
        "cluster": "closing-cluster",
    },
}


def _split_dimensions(text: str, mapping: Dict[str, list[str]]) -> list[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return []
    collected: list[str] = []
    for key, dims in mapping.items():
        if key in normalized:
            collected.extend(dims)
    if not collected:
        tokens = [token for token in re.split(r"[\s,|/]+", normalized) if token]
        collected = tokens[:4]
    deduped: list[str] = []
    for item in collected:
        if item and item not in deduped:
            deduped.append(item)
    return deduped[:4]


def _metric_extremes(scores: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(scores, dict):
        return {}
    candidates = [
        "life_stability_index",
        "financial_discipline_index",
        "emotional_regulation_index",
        "dharma_alignment_score",
        "confidence_score",
    ]
    pairs = []
    for key in candidates:
        try:
            value = int(scores.get(key, 0))
        except (TypeError, ValueError):
            value = 0
        pairs.append((key, value))
    strongest = max(pairs, key=lambda item: item[1]) if pairs else ("", 0)
    weakest = min(pairs, key=lambda item: item[1]) if pairs else ("", 0)
    return {
        "strongest_metric": strongest[0],
        "strongest_value": strongest[1],
        "weakest_metric": weakest[0],
        "weakest_value": weakest[1],
    }


def _build_page_role_map(
    section_keys: list[str],
    *,
    focus: str,
    challenge: str,
    goal: str,
) -> Dict[str, Dict[str, Any]]:
    used_roles: set[str] = set()
    mapping: Dict[str, Dict[str, Any]] = {}
    for key in section_keys:
        hint = SECTION_ROLE_HINTS.get(key)
        if isinstance(hint, dict):
            role = str(hint.get("role") or "").strip()
            angle = str(hint.get("angle") or "").strip()
        else:
            readable = key.replace("_", " ").strip()
            role = f"{readable} lens"
            angle = f"unique analysis angle for {readable}"
        if role in used_roles:
            role = f"{role} (distinct)"
        used_roles.add(role)
        avoid_themes = hint.get("avoidThemes") if isinstance(hint, dict) and isinstance(hint.get("avoidThemes"), list) else []
        cluster = str(hint.get("cluster") or "").strip() if isinstance(hint, dict) else ""
        mapping[key] = {
            "role": role,
            "angle": angle,
            "mustUse": [token for token in (focus, challenge, goal) if token],
            "avoidThemes": [str(item).strip() for item in avoid_themes if str(item).strip()],
            "cluster": cluster,
        }
    return mapping


def build_ai_payload(
    *,
    plan_config: PlanConfig,
    deterministic: DeterministicPipelineOutput,
    basic_mobile_core: Optional[Dict[str, Any]] = None,
) -> Dict:
    category_policy_map = merge_category_fields(
        defaults=PROBLEM_CATEGORY_POLICY,
        config_key="problemCategoryPolicy",
        fields=("focusTokens", "mustInclude", "avoidWhenPrimary"),
    )
    problem_profile = deterministic.problem_profile if isinstance(deterministic.problem_profile, dict) else {}
    active_problem_category = str(problem_profile.get("category") or "general").strip().lower() or "general"
    category_policy = category_policy_map.get(active_problem_category, category_policy_map["general"])
    current_problem = str(deterministic.canonical_normalized_input.get("currentProblem") or "").strip()
    normalized_current_problem = _normalize_narrative_phrase(current_problem)
    goals_raw = deterministic.canonical_normalized_input.get("goals")
    if isinstance(goals_raw, list):
        primary_goal = " | ".join(str(item) for item in goals_raw if str(item).strip())
    else:
        primary_goal = str(
            goals_raw
            or (deterministic.normalized_input.get("preferences") or {}).get("primary_goal")
            or ""
        ).strip()

    if settings.AI_REPORT_FORCE_LLM_NARRATIVE:
        enabled_sections = list(plan_config.enabled_sections)
    else:
        enabled_sections = [
            key for key, enabled in deterministic.section_eligibility.items() if enabled
        ]
    personalization_tokens = [
        str(deterministic.canonical_normalized_input.get("fullName") or "").strip(),
        str(deterministic.canonical_normalized_input.get("focusArea") or "").strip(),
        str(deterministic.canonical_normalized_input.get("currentProblem") or "").strip(),
        str(deterministic.canonical_normalized_input.get("industry") or "").strip(),
        str(deterministic.canonical_normalized_input.get("workMode") or "").strip(),
    ]
    personalization_tokens = [token for token in personalization_tokens if token]

    language_mode = (
        str(deterministic.canonical_normalized_input.get("language") or "").strip().lower()
        or str(deterministic.normalized_input.get("preferences", {}).get("language_preference") or "").strip().lower()
        or "hindi"
    )

    profile_payload = {
        "name": deterministic.canonical_normalized_input.get("fullName"),
        "dob": deterministic.canonical_normalized_input.get("dateOfBirth"),
        "mobileNumber": deterministic.canonical_normalized_input.get("mobileNumber"),
        "city": deterministic.canonical_normalized_input.get("city"),
        "currentCity": deterministic.canonical_normalized_input.get("currentCity"),
        "country": deterministic.canonical_normalized_input.get("country"),
        "gender": deterministic.canonical_normalized_input.get("gender"),
        "maritalStatus": deterministic.canonical_normalized_input.get("maritalStatus"),
        "currentProblem": deterministic.canonical_normalized_input.get("currentProblem"),
    }

    focus_area = str(deterministic.canonical_normalized_input.get("focusArea") or "").strip()
    name_variations = (
        deterministic.canonical_normalized_input.get("nameVariations")
        or (deterministic.normalized_input.get("identity") or {}).get("name_variations")
        or ""
    )
    business_name = (
        deterministic.canonical_normalized_input.get("businessName")
        or (deterministic.normalized_input.get("identity") or {}).get("business_name")
        or ""
    )
    structured_input = {
        "full_name": deterministic.canonical_normalized_input.get("fullName"),
        "dob": deterministic.canonical_normalized_input.get("dateOfBirth"),
        "city": deterministic.canonical_normalized_input.get("city"),
        "mobile": deterministic.canonical_normalized_input.get("mobileNumber"),
        "email": deterministic.canonical_normalized_input.get("email"),
        "name_variations": name_variations,
        "business_name": business_name,
        "primary_challenge": current_problem,
        "primary_challenge_normalized": normalized_current_problem,
        "goal": primary_goal,
        "focus_area": focus_area,
        "numerology": {
            "pythagorean": (deterministic.numerology_values or {}).get("pythagorean", {}),
            "chaldean": (deterministic.numerology_values or {}).get("chaldean", {}),
            "mobile_analysis": (deterministic.numerology_values or {}).get("mobile_analysis", {}),
            "loshu_grid": (deterministic.numerology_values or {}).get("loshu_grid", {}),
            "personal_year": (deterministic.numerology_values or {}).get("personal_year", {}),
        },
    }
    analysis_digest = {
        "metric_extremes": _metric_extremes(deterministic.derived_scores or {}),
        "risk_band": (deterministic.derived_scores or {}).get("risk_band"),
        "confidence_score": (deterministic.derived_scores or {}).get("confidence_score"),
        "problem_category": (problem_profile or {}).get("category"),
    }
    page_role_map = _build_page_role_map(
        enabled_sections,
        focus=focus_area,
        challenge=current_problem,
        goal=primary_goal,
    )

    payload = {
        "plan": plan_config.key.upper(),
        "requiredFields": plan_config.required_fields,
        "languageMode": language_mode,
        "sectionKeys": enabled_sections,
        "profile": profile_payload,
        "enabledSections": enabled_sections,
        "sectionDeterministicAvailability": deterministic.section_deterministic_availability,
        "sectionExecutionOrder": list(enabled_sections),
        "aiNarrativeDepth": plan_config.ai_narrative_depth,
        "narrativeConstraints": {
            "progressiveIntelligence": True,
            "avoidRepetition": True,
            "deterministicOnlyClaims": False,
            "mustUseSectionFactPacks": False,
            "mustHonorContradictionGuards": False,
            "problemFirstPolicy": {
                "enabled": True,
                "activeCategory": active_problem_category,
                "primaryChallenge": current_problem,
                "focusTokens": category_policy.get("focusTokens") or [],
                "mustInclude": category_policy.get("mustInclude") or [],
                "avoidWhenPrimary": category_policy.get("avoidWhenPrimary") or [],
                "remedyRules": {
                    "mustBeChallengeSpecific": True,
                    "noDebtBiasUnlessFinanceCategory": active_problem_category == "finance",
                    "avoidGenericTemplateRemedies": True,
                    "mustProduceMeasurableActions": True,
                },
            },
            "personalization": {
                "mustUseTokens": personalization_tokens,
                "minimumUniqueSectionAngles": min(len(enabled_sections), 6),
                "disallowGenericOneSizeFitsAll": True,
            },
            "antiRepetition": {
                "minNewInsightsPerSection": 2,
                "enforceUniqueOpenings": True,
            },
            "multiStep": {
                "mode": "strategy_then_sections",
                "usePreviousSummaries": True,
                "enableFinalDedupe": True,
            },
        },
        "structuredInput": structured_input,
        "analysisDigest": analysis_digest,
        "narrativeInput": {
            "normalizedChallenge": normalized_current_problem,
            "normalizedGoal": _normalize_narrative_phrase(primary_goal),
        },
        "pageRoleMap": page_role_map,
        "challengeBreakdown": _split_dimensions(current_problem, CHALLENGE_DIMENSIONS),
        "goalBreakdown": _split_dimensions(primary_goal, GOAL_DIMENSIONS),
        "conditionalContent": {
            "business_name_missing": not bool(str(business_name or "").strip()),
            "name_variations_missing": not bool(str(name_variations or "").strip()),
            "gender_missing": not bool(str(deterministic.canonical_normalized_input.get("gender") or "").strip()),
        },
        "sectionSchema": {
            "requiredKeys": [
                "sectionKey",
                "sectionTitle",
                "sectionTitleHindi",
                "sectionTitleEnglish",
                "content",
                "keyPoints",
                "logicalReason",
            ],
            "titlesAreSystemManaged": False,
            "omitMode": {
                "enabled": True,
                "shape": {
                    "sectionKey": "string",
                    "omitSection": "boolean",
                    "reason": "string",
                },
            },
        },
        "profileSnapshot": deterministic.profile_snapshot,
        "dashboard": deterministic.dashboard,
        "deterministic": {
            "normalizedInput": deterministic.canonical_normalized_input,
            "normalizedInputNested": deterministic.normalized_input,
            "problemProfile": problem_profile,
            "knowledgeNotes": get_prompt_notes(),
        },
        "meta": {
            "llmOnly": settings.AI_REPORT_FORCE_LLM_NARRATIVE,
        },
    }

    if plan_config.key == "basic" and isinstance(basic_mobile_core, dict) and basic_mobile_core:
        payload["deterministicBasicCore"] = basic_mobile_core
        payload["narrativeConstraints"]["basicMode"] = {
            "deterministicFirst": not settings.AI_REPORT_FORCE_LLM_NARRATIVE,
            "mustNarrateUsingDeterministicCore": True,
            "noCalculationDisclosure": True,
            "focus": "mobile_numerology_only",
        }

    return payload
