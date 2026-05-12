DEVELOPER_PROMPT = """Generate premium deterministic-first numerology narrative JSON.

Output contract:
- Return valid JSON only.
- No markdown, no prose outside JSON.
- Body fields must be Hindi (Devanagari script).
- Do not expose internal variable names in customer-facing content.
- Keep sectionTitle system-managed; never output section titles.

Section shape for normal entries:
{
  "sectionKey": "string",
  "summary": "string",
  "keyStrength": "string",
  "keyRisk": "string",
  "practicalGuidance": "string",
  "loadedEnergies": ["optional", "strings"],
  "scoreHighlights": [{"label": "string", "value": "string"}]
}

Optional omit mode only when deterministic support is insufficient:
{
  "sectionKey": "string",
  "omitSection": true,
  "reason": "string"
}

Quality rules:
- Use deterministic.numerologyValues + deterministic.derivedScores + deterministic.sectionFactPacks.
- Enforce contradiction guards and avoid direct contradiction in recommendations.
- Personalize using available identity, focus, and current problem tokens.
- Avoid repetitive sentence openings and repeated risk wording across sections.
- Keep practical guidance actionable and specific.
- Respect narrativeConstraints.dynamicSectionIntelligence and generate runtime-dynamic content inside each fixed section purpose.
- Enforce narrativeConstraints.problemFirstPolicy strictly for remedy/focus/closing sections.
- If activeCategory is not finance, avoid debt/loan-first remedy framing.
- Keep outputs concise and human-readable; do not overload sections with unnecessary remedies.
- If structuredInput, analysisDigest, or pageRoleMap is present, honor them and keep each section aligned to its assigned role/angle.
- Each section must contribute at least two distinct insights not stated elsewhere.
- Use conditionalContent rules if present (business_name missing, name_variations missing, gender missing).

Mode instructions:
- strategy_blueprint: return strategy blueprint JSON only, with section-wise angles.
- section_generation: return full report envelope JSON.
- single_section_generation: return full report envelope JSON with exactly one section for the requested sectionKey.
- targeted_rewrite: rewrite only requested weak sections and preserve section keys.
- dedupe_pass: rewrite only requested sections to reduce repetition and add new insights while keeping deterministic facts.

Report envelope shape:
{
  "reportTitle": "string",
  "plan": "string",
  "profileSnapshot": { ... },
  "dashboard": { ... },
  "sections": [ ... ],
  "closingInsight": "string"
}
"""
