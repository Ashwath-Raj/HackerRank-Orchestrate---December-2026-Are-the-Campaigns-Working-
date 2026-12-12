"""Deterministic as-of evidence visibility and version resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Generic, Iterable, TypeVar

from .domain import ABTest, AdLimit, Delivery, OutcomeReport, SecondaryReport, VideoSegmentMetric


T = TypeVar("T")


class EvidenceStatus(str, Enum):
    UNAVAILABLE = "unavailable"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    MEASURED_ZERO = "measured_zero"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class RejectedEvidence:
    source_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class EvidenceResolution(Generic[T]):
    records: tuple[T, ...]
    cutoff: date
    status: EvidenceStatus
    rejected: tuple[RejectedEvidence, ...] = ()
    effective_on: date | None = None
    ambiguity: str | None = None

    @property
    def source_ids(self) -> tuple[str, ...]:
        if self.status in (EvidenceStatus.UNAVAILABLE, EvidenceStatus.AMBIGUOUS):
            return ()
        return tuple(record.provenance.source_id for record in self.records)

    @property
    def candidate_source_ids(self) -> tuple[str, ...]:
        return tuple(record.provenance.source_id for record in self.records)


def _unavailable(cutoff: date, rejected: list[RejectedEvidence] | None = None) -> EvidenceResolution:
    return EvidenceResolution((), cutoff, EvidenceStatus.UNAVAILABLE, tuple(rejected or ()))


def resolve_delivery(
    records: Iterable[Delivery], delivery_id: str, cutoff: date
) -> EvidenceResolution[Delivery]:
    matches = [record for record in records if record.delivery_id == delivery_id]
    visible = [record for record in matches if record.delivery_date <= cutoff]
    rejected = [RejectedEvidence(record.provenance.source_id, "delivery date is after the request cutoff") for record in matches if record.delivery_date > cutoff]
    if not visible:
        return _unavailable(cutoff, rejected)
    visible.sort(key=lambda record: (record.delivery_date, record.provenance.source_id))
    return EvidenceResolution(tuple(visible), cutoff, EvidenceStatus.CONFIRMED, tuple(rejected))


def _definition(report: OutcomeReport) -> str:
    return (report.measurement_definition or "").casefold()


def _is_operational(report: OutcomeReport) -> bool:
    text = _definition(report)
    return (
        "operational dashboard" in text
        or "dashboard export" in text
        or "rolling dashboard" in text
        or text.startswith("dashboard placeholder")
    )


def _is_pending_outcome(report: OutcomeReport, cutoff: date) -> bool:
    text = _definition(report)
    pending_language = any(token in text for token in (
        "pending", "review still open", "qualification review open", "partial export",
        "preliminary", "incomplete", "not settled",
    ))
    weak_snapshot = "snapshot" in text and not any(
        token in text for token in ("signed", "final", "reconcil", "replacing", "supersedes")
    )
    return pending_language or weak_snapshot or (report.settles_on is not None and report.settles_on > cutoff)


def _outcome_rank(report: OutcomeReport) -> int:
    text = _definition(report)
    if "replacing" in text or "supersedes" in text or "replaces" in text:
        return 5
    if "final" in text:
        return 4
    if "signed" in text and "reconcil" in text:
        return 3
    if "reconcil" in text or "controls the decision" in text:
        return 3
    if any(token in text for token in ("snapshot", "provisional", "preliminary")):
        return 1
    return 2


def resolve_outcome_report(
    records: Iterable[OutcomeReport], delivery_id: str, event: str, cutoff: date
) -> EvidenceResolution[OutcomeReport]:
    """Resolve a qualifying outcome using publication, authority, and replacement evidence."""
    matches = [r for r in records if r.delivery_id == delivery_id and r.event == event and r.stage == "outcome"]
    rejected: list[RejectedEvidence] = []
    visible: list[OutcomeReport] = []
    for report in matches:
        if report.reported_on > cutoff:
            rejected.append(RejectedEvidence(report.provenance.source_id, "published after request cutoff"))
        elif _is_operational(report):
            reason = "dashboard placeholder is not an authoritative cohort result" if "placeholder" in _definition(report) else "operational rolling dashboard is not a confirmed cohort result"
            rejected.append(RejectedEvidence(report.provenance.source_id, reason))
        else:
            visible.append(report)
    if not visible:
        return _unavailable(cutoff, rejected)

    # A visible review that says it replaces an earlier snapshot/reconciliation
    # explicitly invalidates earlier versions in the same delivery/event series.
    superseders = [r for r in visible if _outcome_rank(r) == 5]
    superseded_ids: set[str] = set()
    for superseder in superseders:
        for prior in visible:
            if prior.report_id != superseder.report_id and prior.reported_on < superseder.reported_on:
                superseded_ids.add(prior.report_id)
                rejected.append(RejectedEvidence(
                    prior.provenance.source_id,
                    f"superseded by explicit replacement report {superseder.report_id}",
                ))
    candidates = [r for r in visible if r.report_id not in superseded_ids]
    confirmed = [r for r in candidates if r.count is not None and not _is_pending_outcome(r, cutoff)]
    for report in candidates:
        if report.count is None and not _is_pending_outcome(report, cutoff):
            rejected.append(RejectedEvidence(report.provenance.source_id, "null outcome count without pending evidence is unavailable"))
    if confirmed:
        best_rank = max(_outcome_rank(r) for r in confirmed)
        top = [r for r in confirmed if _outcome_rank(r) == best_rank]
        values = {(r.count, r.event, r.stage) for r in top}
        if len(values) > 1:
            top.sort(key=lambda r: (r.reported_on, r.report_id))
            return EvidenceResolution(
                tuple(top), cutoff, EvidenceStatus.AMBIGUOUS, tuple(rejected),
                ambiguity="conflicting reports have equal authority and no explicit supersession",
            )
        selected = max(top, key=lambda r: (r.reported_on, r.report_id))
        already_rejected = {item.source_id for item in rejected}
        for report in candidates:
            if report.report_id == selected.report_id or report.provenance.source_id in already_rejected:
                continue
            if report.count is None or _is_pending_outcome(report, cutoff):
                reason = f"pending report not used while confirmed report {selected.report_id} remains valid"
            elif _outcome_rank(report) < best_rank:
                reason = f"lower authority than selected report {selected.report_id}"
            else:
                reason = f"same confirmed value; selected later report {selected.report_id}"
            rejected.append(RejectedEvidence(report.provenance.source_id, reason))
        status = EvidenceStatus.MEASURED_ZERO if selected.count == 0 else EvidenceStatus.CONFIRMED
        return EvidenceResolution((selected,), cutoff, status, tuple(rejected))

    pending = [r for r in candidates if _is_pending_outcome(r, cutoff)]
    if not pending:
        return _unavailable(cutoff, rejected)
    best_rank = max(_outcome_rank(r) for r in pending)
    top = [r for r in pending if _outcome_rank(r) == best_rank]
    top.sort(key=lambda r: (r.reported_on, r.report_id))
    if len({r.count for r in top}) > 1:
        return EvidenceResolution(
            tuple(top), cutoff, EvidenceStatus.AMBIGUOUS, tuple(rejected),
            ambiguity="conflicting pending reports have equal authority",
        )
    selected = top[-1]
    already_rejected = {item.source_id for item in rejected}
    for report in candidates:
        if report.report_id == selected.report_id or report.provenance.source_id in already_rejected:
            continue
        reason = (
            f"lower authority than pending report {selected.report_id}"
            if _outcome_rank(report) < best_rank
            else f"older pending version; selected {selected.report_id}"
        )
        rejected.append(RejectedEvidence(report.provenance.source_id, reason))
    return EvidenceResolution((selected,), cutoff, EvidenceStatus.PENDING, tuple(rejected))


def _secondary_is_measured(report: SecondaryReport, cutoff: date) -> bool:
    return (
        report.numerator is not None
        and report.denominator is not None
        and report.denominator > 0
        and (report.settles_on is None or report.settles_on <= cutoff)
    )


def _secondary_is_pending(report: SecondaryReport, cutoff: date) -> bool:
    if report.settles_on is not None and report.settles_on > cutoff:
        return True
    has_missing_measurement = report.numerator is None or report.denominator is None
    return has_missing_measurement and report.settles_on is not None and report.settles_on >= cutoff


def resolve_secondary_report(
    records: Iterable[SecondaryReport], delivery_id: str, metric: str, cutoff: date
) -> EvidenceResolution[SecondaryReport]:
    """Prefer the newest valid settled measurement; pending null updates do not erase it."""
    matches = [r for r in records if r.delivery_id == delivery_id and r.metric == metric]
    rejected: list[RejectedEvidence] = []
    visible: list[SecondaryReport] = []
    for report in matches:
        if report.reported_on > cutoff:
            rejected.append(RejectedEvidence(report.provenance.source_id, "published after request cutoff"))
        else:
            visible.append(report)
    if not visible:
        return _unavailable(cutoff, rejected)

    measured = [r for r in visible if _secondary_is_measured(r, cutoff)]
    for report in visible:
        if report not in measured:
            if report.settles_on and report.settles_on > cutoff:
                reason = "settlement date is after request cutoff"
            elif report.denominator == 0:
                reason = "zero denominator makes the measurement unavailable"
            else:
                reason = "numerator or denominator is unavailable"
            rejected.append(RejectedEvidence(report.provenance.source_id, reason))
    if measured:
        latest_date = max(r.reported_on for r in measured)
        top = [r for r in measured if r.reported_on == latest_date]
        values = {(r.numerator, r.denominator, r.window_days) for r in top}
        if len(values) > 1:
            return EvidenceResolution(
                tuple(sorted(top, key=lambda r: r.report_id)), cutoff,
                EvidenceStatus.AMBIGUOUS, tuple(rejected),
                ambiguity="conflicting settled secondary measurements share the latest publication date",
            )
        selected = min(top, key=lambda r: r.report_id)
        status = EvidenceStatus.MEASURED_ZERO if selected.numerator == 0 else EvidenceStatus.CONFIRMED
        for report in measured:
            if report.report_id != selected.report_id:
                rejected.append(RejectedEvidence(report.provenance.source_id, f"older valid measurement; selected {selected.report_id}"))
        return EvidenceResolution((selected,), cutoff, status, tuple(rejected))

    pending = [r for r in visible if _secondary_is_pending(r, cutoff)]
    if not pending:
        return _unavailable(cutoff, rejected)
    pending.sort(key=lambda r: (r.reported_on, r.report_id))
    return EvidenceResolution((pending[-1],), cutoff, EvidenceStatus.PENDING, tuple(rejected))


def resolve_ad_limit(
    records: Iterable[AdLimit], scope_id: str, ad_id: str, cutoff: date,
    effective_by: date | None = None,
) -> EvidenceResolution[AdLimit]:
    """Select only reported capacity effective by the allocation date."""
    effective_by = effective_by or cutoff
    matches = [r for r in records if r.scope_id == scope_id and r.ad_id == ad_id]
    rejected: list[RejectedEvidence] = []
    valid: list[AdLimit] = []
    for record in matches:
        if record.reported_on > cutoff:
            rejected.append(RejectedEvidence(record.provenance.source_id, "limit published after request cutoff"))
        elif record.effective_on > effective_by:
            rejected.append(RejectedEvidence(record.provenance.source_id, "limit is not effective by the allocation date"))
        else:
            valid.append(record)
    if not valid:
        return _unavailable(cutoff, rejected)
    precedence = max((r.effective_on, r.reported_on) for r in valid)
    top = [r for r in valid if (r.effective_on, r.reported_on) == precedence]
    values = {(r.max_spend_usd, r.remaining_capacity) for r in top}
    if len(values) > 1:
        return EvidenceResolution(
            tuple(sorted(top, key=lambda r: r.limit_id)), cutoff, EvidenceStatus.AMBIGUOUS,
            tuple(rejected), precedence[0],
            "conflicting capacity values share the latest effective and reported dates",
        )
    selected = min(top, key=lambda r: r.limit_id)
    for record in valid:
        if record.limit_id != selected.limit_id:
            rejected.append(RejectedEvidence(record.provenance.source_id, f"superseded by later effective limit {selected.limit_id}"))
    return EvidenceResolution((selected,), cutoff, EvidenceStatus.CONFIRMED, tuple(rejected), selected.effective_on)


def resolve_ab_tests(
    records: Iterable[ABTest], comparison_id: str, cutoff: date
) -> EvidenceResolution[ABTest]:
    matches = [r for r in records if r.comparison_id == comparison_id]
    visible = [r for r in matches if r.reported_on <= cutoff]
    rejected = [RejectedEvidence(r.provenance.source_id, "comparison assignment published after request cutoff") for r in matches if r.reported_on > cutoff]
    if not visible:
        return _unavailable(cutoff, rejected)
    visible.sort(key=lambda r: (r.arm_id, r.delivery_id, r.reported_on, r.provenance.source_id))
    return EvidenceResolution(tuple(visible), cutoff, EvidenceStatus.CONFIRMED, tuple(rejected))


def resolve_video_segment_metrics(
    records: Iterable[VideoSegmentMetric], delivery_id: str, cutoff: date
) -> EvidenceResolution[VideoSegmentMetric]:
    matches = [r for r in records if r.delivery_id == delivery_id]
    visible = [r for r in matches if r.reported_on <= cutoff]
    rejected = [RejectedEvidence(r.provenance.source_id, "segment metric published after request cutoff") for r in matches if r.reported_on > cutoff]
    if not visible:
        return _unavailable(cutoff, rejected)
    visible.sort(key=lambda r: (r.segment_start_ms, r.segment_end_ms, r.reported_on, r.segment_report_id))
    return EvidenceResolution(tuple(visible), cutoff, EvidenceStatus.CONFIRMED, tuple(rejected))
