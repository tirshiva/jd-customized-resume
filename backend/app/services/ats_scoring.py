"""Deterministic ATS-style scoring service.

This module computes a transparent score breakdown from JD analysis and
resume evidence. It is designed to be reliable without labeled training data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


def _clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def _normalize(text: str) -> str:
    text = str(text or "").lower()
    # Keep alphanumerics plus common skill tokens: +, #, ., /, whitespace, and '-'.
    text = re.sub(r"[^a-z0-9+#./\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _tokenize(text: str) -> list[str]:
    return [t for t in _normalize(text).split() if len(t) > 2]


_SKILL_STOPWORDS = {
    "looking",
    "developer",
    "engineer",
    "senior",
    "junior",
    "requirements",
    "required",
    "experience",
    "ability",
    "skills",
    "role",
    "team",
    "work",
    "candidate",
}


def _clean_skill_inputs(skills: list[Any]) -> list[str]:
    cleaned: list[str] = []
    for skill in skills:
        normalized = _normalize(str(skill or ""))
        if not normalized:
            continue
        if normalized in _SKILL_STOPWORDS:
            continue
        if len(normalized) < 3:
            continue
        cleaned.append(normalized)
    return list(dict.fromkeys(cleaned))


def _keyword_overlap_score(skills: list[str], resume_text: str) -> tuple[float, dict[str, str]]:
    if not skills:
        return 1.0, {}

    resume_lines = [line.strip() for line in resume_text.splitlines() if line.strip()]
    resume_lower = [line.lower() for line in resume_lines]
    evidence: dict[str, str] = {}
    total = 0.0

    for skill in skills:
        skill_norm = _normalize(skill)
        if not skill_norm:
            continue

        exact_idx = next((i for i, line in enumerate(resume_lower) if skill_norm in line), None)
        if exact_idx is not None:
            evidence[skill] = resume_lines[exact_idx][:180]
            total += 1.0
            continue

        skill_tokens = [t for t in skill_norm.split() if len(t) > 3]
        if not skill_tokens:
            continue

        partial_idx = None
        partial_hits = 0
        for idx, line in enumerate(resume_lower):
            hits = sum(1 for token in skill_tokens if token in line)
            if hits > partial_hits:
                partial_hits = hits
                partial_idx = idx

        if partial_idx is not None and partial_hits > 0:
            evidence[skill] = resume_lines[partial_idx][:180]
            total += 0.5 * (partial_hits / len(skill_tokens))

    score = total / len(skills)
    return _clamp(score), evidence


def _extract_years_requirement(job_description: str) -> int | None:
    m = re.search(r"(\d{1,2})\+?\s+years", job_description.lower())
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def _estimate_experience_years(resume_text: str) -> int:
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", resume_text)]
    if len(years) < 2:
        return 0
    start = min(years)
    end = max(years)
    if end < start:
        return 0
    return max(0, min(40, end - start))


def _impact_score(resume_text: str) -> float:
    bullets = [line.strip() for line in resume_text.splitlines() if line.strip().startswith(("-", "*", "•"))]
    if not bullets:
        return 0.25

    quantified = 0
    action = 0
    action_verbs = {
        "built",
        "delivered",
        "led",
        "optimized",
        "reduced",
        "increased",
        "improved",
        "launched",
        "designed",
        "implemented",
        "automated",
        "scaled",
    }

    for bullet in bullets:
        b = bullet.lower()
        if re.search(r"\b\d+(\.\d+)?\b|%|\$|x\b", b):
            quantified += 1
        if any(v in b for v in action_verbs):
            action += 1

    quantified_ratio = quantified / len(bullets)
    action_ratio = action / len(bullets)
    return _clamp(0.6 * quantified_ratio + 0.4 * action_ratio)


def _ats_format_score(resume_text: str) -> float:
    t = resume_text.lower()
    required_sections = ["experience", "skills", "education"]
    optional_sections = ["summary", "projects", "certifications"]

    required_hits = sum(1 for section in required_sections if section in t)
    optional_hits = sum(1 for section in optional_sections if section in t)
    has_email = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", resume_text))
    has_phone = bool(re.search(r"\+?\d[\d\s\-()]{7,}\d", resume_text))
    has_bullets = any(line.strip().startswith(("-", "*", "•")) for line in resume_text.splitlines())

    structure = required_hits / len(required_sections)
    optional = optional_hits / len(optional_sections)
    contact = (1.0 if has_email else 0.0) * 0.6 + (1.0 if has_phone else 0.0) * 0.4
    bullets = 1.0 if has_bullets else 0.4

    return _clamp(0.45 * structure + 0.2 * optional + 0.2 * contact + 0.15 * bullets)


def _keyword_coverage(resume_text: str, keywords: list[str]) -> float:
    if not keywords:
        return 0.6
    resume_norm = _normalize(resume_text)
    found = 0
    for keyword in keywords:
        if _normalize(keyword) in resume_norm:
            found += 1
    return _clamp(found / len(keywords))


def _confidence_label(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


@dataclass
class ATSScoringResult:
    ats_score: float
    role_match_score: float
    confidence: dict[str, Any]
    component_scores: dict[str, float]
    evidence_map: dict[str, str]
    suggestions: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "ats_score": self.ats_score,
            "role_match_score": self.role_match_score,
            "confidence": self.confidence,
            "component_scores": self.component_scores,
            "evidence_map": self.evidence_map,
            "suggestions": self.suggestions,
        }


class ATSScoringService:
    """Compute deterministic ATS-style scoring components."""

    async def score(
        self,
        *,
        resume_text: str,
        job_description: str,
        jd_analysis: dict[str, Any] | None,
        skill_gaps: list[dict[str, Any]],
        semantic_score: float,
    ) -> ATSScoringResult:
        jd = jd_analysis or {}
        required = _clean_skill_inputs(jd.get("required_skills", []) or [])
        preferred = _clean_skill_inputs(jd.get("preferred_skills", []) or [])
        keywords = _clean_skill_inputs(jd.get("keywords", []) or [])

        if not required:
            required = _clean_skill_inputs(
                [g.get("skill") for g in skill_gaps if g.get("relevance") == "high" and g.get("skill")]
            )
        if not preferred:
            preferred = _clean_skill_inputs(
                [g.get("skill") for g in skill_gaps if g.get("relevance") != "high" and g.get("skill")]
            )
        if not keywords:
            keywords = list(dict.fromkeys(required + preferred))

        required_match, required_evidence = _keyword_overlap_score(required, resume_text)
        preferred_match, preferred_evidence = _keyword_overlap_score(preferred, resume_text)

        required_years = _extract_years_requirement(job_description)
        estimated_years = _estimate_experience_years(resume_text)
        if required_years is None:
            years_score = 0.65
        elif required_years == 0:
            years_score = 1.0
        else:
            years_score = _clamp(estimated_years / required_years)

        experience_relevance = _clamp(0.7 * semantic_score + 0.3 * years_score)
        impact = _impact_score(resume_text)
        keyword_cov = _keyword_coverage(resume_text, keywords)
        format_score = _ats_format_score(resume_text)

        role_match = _clamp(
            0.45 * required_match
            + 0.2 * preferred_match
            + 0.2 * experience_relevance
            + 0.15 * impact
        )

        ats_score = _clamp(
            0.35 * required_match
            + 0.2 * preferred_match
            + 0.15 * experience_relevance
            + 0.1 * impact
            + 0.1 * keyword_cov
            + 0.1 * format_score
        )

        component_scores = {
            "must_have_match": round(required_match, 3),
            "nice_to_have_match": round(preferred_match, 3),
            "experience_relevance": round(experience_relevance, 3),
            "impact_quality": round(impact, 3),
            "keyword_coverage": round(keyword_cov, 3),
            "ats_format": round(format_score, 3),
        }

        evidence_map = {**required_evidence, **preferred_evidence}

        required_gap_items = [g for g in skill_gaps if (g.get("relevance") == "high") or (g.get("skill") in required)]
        if required_gap_items:
            agreement_hits = 0
            for gap in required_gap_items:
                skill = gap.get("skill", "")
                llm_present = gap.get("status") in {"present", "partial"}
                deterministic_present = skill in evidence_map
                if llm_present == deterministic_present:
                    agreement_hits += 1
            agreement = agreement_hits / len(required_gap_items)
        else:
            agreement = 0.65

        signal_density = _clamp((len(required) + len(preferred) + len(keywords)) / 25)
        confidence_score = _clamp(0.55 * agreement + 0.25 * signal_density + 0.2 * (1.0 if semantic_score > 0 else 0.6))
        confidence = {
            "score": round(confidence_score, 3),
            "label": _confidence_label(confidence_score),
            "agreement": round(agreement, 3),
            "required_skill_count": len(required),
            "preferred_skill_count": len(preferred),
        }

        missing_required = [skill for skill in required if skill not in required_evidence]
        partial_required = [g.get("skill") for g in required_gap_items if g.get("status") == "partial" and g.get("skill")]
        suggestions: list[str] = []

        if missing_required:
            suggestions.append(
                "Add measurable evidence for required skills: " + ", ".join(missing_required[:5]) + "."
            )
        if partial_required:
            suggestions.append(
                "Strengthen partial skill matches with quantified bullets: " + ", ".join(partial_required[:4]) + "."
            )
        if component_scores["impact_quality"] < 0.55:
            suggestions.append("Increase quantified outcomes in experience bullets (percentages, scale, savings, latency, revenue).")
        if component_scores["ats_format"] < 0.7:
            suggestions.append("Improve ATS parseability with clear headings: Summary, Experience, Skills, and Education.")
        if component_scores["keyword_coverage"] < 0.6:
            suggestions.append("Mirror important JD keywords naturally in summary and role-specific achievements.")
        if not suggestions:
            suggestions.append("Profile is well aligned. Focus on role-specific impact metrics and leadership evidence.")

        return ATSScoringResult(
            ats_score=round(ats_score, 3),
            role_match_score=round(role_match, 3),
            confidence=confidence,
            component_scores=component_scores,
            evidence_map=evidence_map,
            suggestions=suggestions,
        )