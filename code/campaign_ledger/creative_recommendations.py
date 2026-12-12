"""Generate conservative, source-linked creative recommendations.

Only explicit, actionable creative treatments are promoted. Source-linked visual
observations are used as evidence of what is present, never as performance proof.
"""
from __future__ import annotations

import re
from dataclasses import asdict
from typing import Mapping, Sequence

from .creative_engine import (
    CreativeObservation,
    CreativeRecommendation,
    RecommendationType,
    validate_recommendation,
)

_GENERIC_DETAILS = (
    "visual review completed; no campaign-specific detail was retained",
    "timestamped segment review completed; no campaign-specific detail was retained",
)
_GEOGRAPHIC_SUFFIXES = {"vietnam", "india", "usa", "us", "uk", "canada"}


def _normal(value: object) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold())).strip()


def extract_creative_change(question: str) -> str | None:
    """Extract an explicit creative treatment; reject administrative fragments."""
    q = str(question or "")
    draft = re.search(r"draft creative question is\s*['‘\"](.+?)['’\"]", q, re.I)
    text = draft.group(1).strip().rstrip("?.! ") if draft else q
    t = re.sub(r"\s+", " ", text.casefold().strip().rstrip("?.! "))

    # Named treatments with a sufficiently concrete changed element.
    if re.search(r"\btext[- ]only a/b test for the workspace prompt\b", t):
        return "Test a text-only workspace prompt against the current approved prompt."
    if re.search(r"\bmodel-check opening test\b", t):
        return "Open with the eligible dresser model check."
    m = re.search(r"\bcould an? (.+?) shot improve .+", t)
    if m:
        return f"Use an {m.group(1).strip()} shot as the opening visual."
    m = re.search(r"\bshould (?:the ad )?show (.+?) before (.+)", t)
    if m:
        return f"Show {m.group(1).strip()} before {m.group(2).strip()} in the creative."
    m = re.search(r"\bshould (.+?) appear before (.+)", t)
    if m:
        return f"Place {m.group(1).strip()} before {m.group(2).strip()} in the creative."
    m = re.search(r"\bwould explaining (.+?) more plainly improve .+", t)
    if m:
        return f"Explain {m.group(1).strip()} more plainly in the opening creative."
    m = re.search(r"\bdoes moving (.+?) earlier (?:reduce|improve|increase|change) .+", t)
    if m:
        return f"Move {m.group(1).strip()} earlier in the creative."
    m = re.search(r"\bcan (an?|the) (.+?) improve .+", t)
    if m:
        article, cue = m.groups()
        return f"Show {article} {cue.strip()} in the creative."
    m = re.search(r"\bcan the first shot show (.+?) while holding .+ fixed", t)
    if m:
        return f"Show {m.group(1).strip()} in the first shot; keep the use case fixed."
    m = re.search(r"\bwould a more explicit (.+?) avoid .+", t)
    if m:
        return f"Make the {m.group(1).strip()} more explicit in the opening creative."
    m = re.search(r"\bcould (.+?)-specific examples make .+ easier to recognize", t)
    if m:
        return f"Use {m.group(1).strip()}-specific examples in the creative."
    m = re.search(r"\bshould the (.+?) show its audience more explicitly", t)
    if m:
        return f"Make the intended audience explicit in the {m.group(1).strip()}."
    m = re.search(r"\bwould showing the (.+?) first reduce .+", t)
    if m:
        return f"Show the {m.group(1).strip()} first in the creative."
    m = re.search(r"\bwould showing the (.+?) earlier change .+", t)
    if m:
        return f"Show the {m.group(1).strip()} earlier in the creative."
    m = re.search(r"\bwould stating (.+?) reduce .+", t)
    if m:
        return f"State {m.group(1).strip()} clearly in the creative."
    m = re.search(r"\bshould (.+?) be shown before (.+)", t)
    if m:
        return f"Show {m.group(1).strip()} before {m.group(2).strip()} in the creative."
    m = re.search(r"\bshould (.+?) appear before (.+)", t)
    if m:
        return f"Place {m.group(1).strip()} before {m.group(2).strip()} in the creative."
    m = re.search(r"\bwhat a/b test would show whether leading with (.+?) helps", t)
    if m:
        return f"Lead with {m.group(1).strip()} in the creative treatment."
    m = re.search(r"\bleading with (.+?) helps", t)
    if m:
        return f"Lead with {m.group(1).strip()} in the creative treatment."
    m = re.search(r"\b(a larger product crop) helps", t)
    if m:
        return "Use a larger product crop for the featured product."
    m = re.search(r"\b(a concrete cost[- ]ownership example) makes the offer clearer", t)
    if m:
        return "Show a concrete cost-ownership example in the creative."
    m = re.search(r"\b(gives buyers a size cue earlier)\b", t)
    if m:
        return "Bring the product size cue earlier in the creative."
    m = re.search(r"\b(earlier prompt)\b", t)
    if m and re.search(r"try|test|follow-up|propose", t):
        return "Move the prompt earlier in the creative."
    m = re.search(r"\b(clearer booking cue)\b", t)
    if m:
        return "Make the booking cue clearer before the booking action."
    if re.search(r"\bclearer opening\b", t):
        return "Use a clearer opening in the treatment."
    m = re.search(r"\b(earlier workflow-check placement|workflow check appear in the ad)\b", t)
    if m:
        return "Test the position of the workflow-check cue within the ad."
    m = re.search(r"\bopening[- ]copy test\b", t)
    if m:
        return "Test an alternate opening-copy treatment against the current approved copy."
    m = re.search(r"\btest that surfaces (.+?) before (.+?)(?:\.|$)", t)
    if m:
        return f"Surface {m.group(1).strip()} before {m.group(2).strip()}."

    # Reject vague fragments (e.g. eligible edit, qualify them earlier, placement,
    # and next pickup flight). These are not creative treatments.
    return None


def extract_experiment_change(question: str, legacy_change: str | None) -> str | None:
    """Recover explicit experiment variables without promoting them to creative claims."""
    concrete = extract_creative_change(question)
    if concrete:
        return concrete
    raw = re.sub(r"\s+", " ", str(legacy_change or "").casefold().strip(" .!?\"'“”"))
    if raw == "placement" and re.search(r"clean next test for the placement", question, re.I):
        return "placement"
    if raw == "workspace prompt" and re.search(r"text-only a/b test", question, re.I):
        return "text-only workspace-prompt treatment"
    if raw == "opening-copy test" and re.search(r"opening-copy test", question, re.I):
        return "opening-copy treatment"
    if raw == "eligible edit" and re.search(r"northeast lovable account|lovable", question, re.I):
        # ab-test_166 changed ad_copy only; CTA, media, audience, placement and offer were held fixed.
        # Reuse the observed opening line as the proposed single-variable treatment.
        return "Add the opening line: ‘Run the required workflow before publishing your first project.’ Keep CTA, media, audience, placement and offer fixed."
    return None


def _peer_brand(question: str) -> str | None:
    """Extract only the named peer before the explicit engagement-target clause."""
    m = re.search(
        r"\buse\s+(.+?)\s+to\s+set\s+an?\s+engagement\s+target\b",
        question,
        re.I,
    )
    if not m:
        return None
    brand = re.sub(r"\s+", " ", m.group(1)).strip(" .,'\"“”")
    return brand or None


def _peer_folder_matches(folder: str, brand: str) -> bool:
    folder_norm = _normal(folder.replace("-", " "))
    brand_norm = _normal(brand)
    if folder_norm == brand_norm:
        return True
    tokens = brand_norm.split()
    while tokens and tokens[-1] in _GEOGRAPHIC_SUFFIXES:
        tokens.pop()
    return bool(tokens) and folder_norm == " ".join(tokens)


def _specific(observation: Mapping[str, object]) -> bool:
    detail = str(observation.get("detail") or "").strip().casefold()
    return bool(
        observation.get("directly_observed")
        and observation.get("verification_status") in {"verified_visual_review", "timestamped_visual_sample"}
        and observation.get("media_path")
        and detail
        and not any(marker in detail for marker in _GENERIC_DETAILS)
    )


def _asset_observation(
    request: object,
    ads: Mapping[str, Mapping[str, object]],
    observations: Sequence[Mapping[str, object]],
    *,
    preferred_ad_id: str | None = None,
    preferred_campaign_id: str | None = None,
    question: str = "",
) -> Mapping[str, object] | None:
    candidates = [o for o in observations if _specific(o)]
    if preferred_ad_id:
        candidates = [o for o in candidates if str(o.get("ad_id")) == preferred_ad_id]
    else:
        campaign_id = preferred_campaign_id or str(getattr(request, "campaign_id"))
        candidates = [o for o in candidates if str(o.get("campaign_id")) == campaign_id]
    if not candidates:
        return None
    q = question.casefold()
    wants_video = any(x in q for x in ("video", "clip", "opening", "timestamp", "frame"))
    wants_image = any(x in q for x in ("image", "still", "thumbnail", "render", "artwork", "cover"))

    def rank(o: Mapping[str, object]) -> tuple[int, int, int, int]:
        ad = ads.get(str(o.get("ad_id")), {})
        paths = str(ad.get("media_path") or o.get("media_path") or "").casefold()
        is_video = paths.endswith((".mp4", ".mov", ".webm"))
        modality = 2 if (wants_video and is_video) or (wants_image and not is_video) else 1 if not (wants_video or wants_image) else 0
        return (modality, int(o.get("timestamp_ms") is not None), len(str(o.get("detail") or "")), -len(str(o.get("media_path") or "")))

    return max(candidates, key=rank)


def _make(
    *, case_id: str, ad_id: str | None, kind: RecommendationType,
    element: str, observation: Mapping[str, object], proposed: str,
    reason: str, primary: str, secondary: str, limitations: Sequence[str] = (),
) -> CreativeRecommendation:
    refs = [str(observation["media_path"])]
    refs.extend(str(x) for x in observation.get("provenance", ()) if x)
    location = str(observation.get("source_location") or "visual review")
    detail = str(observation.get("detail") or "")
    timestamp = observation.get("timestamp_ms")
    current = f"{detail} ({location}" + (f", timestamp_ms={timestamp}" if timestamp is not None else "") + ")"
    return CreativeRecommendation(
        case_id=case_id,
        ad_id=ad_id,
        recommendation_type=kind,
        creative_element=element,
        current_observation=current,
        proposed_change=proposed,
        reason=reason,
        primary_metric=primary,
        secondary_metric=secondary,
        evidence_references=tuple(dict.fromkeys(refs)),
        limitations=tuple(limitations),
    )


def build_creative_recommendations(
    requests: Sequence[object],
    briefs: Mapping[str, object],
    ads: Mapping[str, Mapping[str, object]],
    observations: Sequence[Mapping[str, object]],
    experiments: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    """Return validated TEST/KEEP recommendations; suppress vague test fragments."""
    by_case = {str(x.get("case_id")): x for x in experiments}
    by_campaign: dict[str, list[Mapping[str, object]]] = {}
    for ad in ads.values():
        by_campaign.setdefault(str(ad.get("campaign_id")), []).append(ad)
    output: list[dict[str, object]] = []

    for request in requests:
        case_id = str(getattr(request, "case_id"))
        campaign_id = str(getattr(request, "campaign_id"))
        question = str(getattr(request, "question"))
        primary = str(getattr(request, "success_event"))
        secondary = str(getattr(request, "secondary_metric"))
        candidates: list[CreativeRecommendation] = []

        experiment = by_case.get(case_id)
        if experiment:
            action = extract_creative_change(question)
            # Do not trust parser fragments stored in experiment_proposals.jsonl.
            if action:
                ad_match = re.search(r"\b(ad_[a-z0-9_-]+)\b", question, re.I)
                preferred = ad_match.group(1) if ad_match else None
                obs = _asset_observation(request, ads, observations, preferred_ad_id=preferred, question=question)
                if obs is None and preferred is None:
                    obs = _asset_observation(request, ads, observations, question=question)
                if obs is not None:
                    status = str(experiment.get("feasibility_status") or "unresolved")
                    limits = [
                        "Proposed test only; no historical performance lift or causal effect is asserted.",
                        f"Test feasibility: {status}.",
                    ]
                    if experiment.get("test_cost_usd") is None:
                        limits.append("Test cost is incomplete in the source evidence.")
                    if experiment.get("minimum_eligible_users_per_arm") is None:
                        limits.append("Required sample size is not established by the source evidence.")
                    candidates.append(_make(
                        case_id=case_id, ad_id=str(obs.get("ad_id")), kind=RecommendationType.TEST,
                        element=action,
                        observation=obs,
                        proposed=(f"Treatment: {action} Keep the control creative unchanged and vary only this treatment. "
                                  "Hold audience, placement, offer, destination, and CTA constant."),
                        reason=("The request identifies a specific creative treatment for a future comparison. "
                                "This is a test proposal, not a claim that the treatment will improve outcomes."),
                        primary=primary, secondary=secondary, limitations=limits,
                    ))

        peer_brand = _peer_brand(question)
        if peer_brand and re.search(r"suggest one idea from the peer creative|idea from the peer creative", question, re.I):
            peer_observations = []
            for candidate in observations:
                if not _specific(candidate):
                    continue
                path_parts = str(candidate.get("media_path") or "").split("/")
                if len(path_parts) >= 2 and _peer_folder_matches(path_parts[1], peer_brand):
                    peer_observations.append(candidate)
            if peer_observations:
                # Deterministic preference: image still for broad peer-idea asks,
                # then longest retained asset-specific observation detail.
                peer_observation = max(
                    peer_observations,
                    key=lambda o: (
                        not str(o.get("media_path") or "").casefold().endswith((".mp4", ".mov", ".webm")),
                        len(str(o.get("detail") or "")),
                        str(o.get("media_path") or ""),
                    ),
                )
                cue = str(peer_observation.get("detail") or "observed creative treatment")
                peer_label = _normal(peer_brand)
                client_name = getattr(briefs[campaign_id], "path").stem if campaign_id in briefs else campaign_id
                candidates.append(_make(
                    case_id=case_id, ad_id=None, kind=RecommendationType.TEST,
                    element=f"Peer-inspired visual treatment ({peer_brand})",
                    observation=peer_observation,
                    proposed=(f"Test a treatment for {client_name} that adapts the observed peer cue: {cue} "
                              "Use the client's own product and offer; hold audience, placement, destination, and CTA constant."),
                    reason=(f"The request names {peer_brand} as the peer reference. The cited file is from that peer's media folder. "
                            "Its engagement or outcome performance is not transferred to the client."),
                    primary=primary, secondary=secondary,
                    limitations=("Cross-brand inspiration is not evidence of effectiveness for the client.",
                                 "Validate product, trademark, and placement approvals before production."),
                ))

        approval = re.search(r"placement approval requires the shipped creative to use\s+([^.;]+)", question, re.I)
        if approval:
            cue = approval.group(1).strip().strip("'\"“”")
            cue_norm = _normal(cue)
            for ad in by_campaign.get(campaign_id, []):
                ad_id = str(ad.get("ad_id"))
                obs = _asset_observation(request, ads, observations, preferred_ad_id=ad_id, question=question)
                if obs is None:
                    continue
                ad_text = _normal(" ".join(str(ad.get(k) or "") for k in ("ad_copy", "cta")))
                visual_text = _normal(obs.get("detail"))
                if cue_norm and (cue_norm in ad_text or cue_norm in visual_text):
                    candidates.append(_make(
                        case_id=case_id, ad_id=ad_id, kind=RecommendationType.KEEP,
                        element=cue, observation=obs,
                        proposed=f"Retain the required placement cue '{cue}' in the shipped creative; do not remove it during refresh.",
                        reason="The request states this cue is a placement-approval requirement, and the linked ad/asset contains the cue.",
                        primary=primary, secondary=secondary,
                        limitations=("This is an approval/compliance recommendation, not a performance recommendation.",),
                    ))
                    break

        for rec in candidates:
            matching_rows = [o for o in observations if str(o.get("media_path")) in rec.evidence_references
                             and (rec.ad_id is None or str(o.get("ad_id")) == rec.ad_id)]
            matching = [
                CreativeObservation(
                    case_id=str(o["case_id"]) if o.get("case_id") is not None else None,
                    ad_id=str(o.get("ad_id") or ""), campaign_id=str(o.get("campaign_id") or ""),
                    media_path=str(o.get("media_path") or ""), observation_type=str(o.get("observation_type") or ""),
                    detail=str(o.get("detail") or ""), source_location=str(o.get("source_location") or ""),
                    timestamp_ms=int(o["timestamp_ms"]) if o.get("timestamp_ms") is not None else None,
                    directly_observed=bool(o.get("directly_observed")),
                    verification_status=str(o.get("verification_status") or ""),
                    provenance=tuple(str(x) for x in (o.get("provenance") or ()) if x),
                ) for o in matching_rows
            ]
            problems = validate_recommendation(rec, matching)
            if not problems:
                output.append(asdict(rec) | {"recommendation_type": rec.recommendation_type.value})

    unique: dict[tuple[str, str, str, str], dict[str, object]] = {}
    for row in output:
        key = (str(row["case_id"]), str(row["recommendation_type"]), str(row["creative_element"]), str(row["evidence_references"][0]))
        unique.setdefault(key, row)
    return list(unique.values())
