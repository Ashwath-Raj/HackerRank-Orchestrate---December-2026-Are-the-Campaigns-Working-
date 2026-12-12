"""Read-only loading and integrity checks for the supplied campaign dataset."""

from __future__ import annotations

import csv
import re
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from typing import Iterable, Mapping

from .domain import (
    ABTest,
    AdLimit,
    CampaignBrief,
    CampaignRequest,
    Dataset,
    Delivery,
    EvidenceCatalog,
    OutcomeReport,
    SecondaryReport,
    SourceProvenance,
    VideoSegmentMetric,
)


REQUEST_COLUMNS = (
    "case_id", "campaign_id", "question", "as_of", "decision_deadline",
    "budget_usd", "objective", "success_event", "outcome_value_usd",
    "incentive_cost_usd", "secondary_metric", "secondary_operator",
    "secondary_limit_pct",
)
DATABASE_TABLES = {
    "ab_tests.sqlite": "ab_tests",
    "ad_limits.sqlite": "ad_limits",
    "ads.sqlite": "ads",
    "case_scopes.sqlite": "case_scopes",
    "delivery_report.sqlite": "delivery_report",
    "outcome_reports.sqlite": "outcome_reports",
    "secondary_reports.sqlite": "secondary_reports",
    "video_segment_metrics.sqlite": "video_segment_metrics",
}


class DatasetError(ValueError):
    """Raised when an input file violates the dataset contract."""


def _decimal(value: str, field: str, case_id: str, *, optional: bool = False) -> Decimal | None:
    if value == "" and optional:
        return None
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise DatasetError(f"{case_id}: {field} is not a decimal: {value!r}") from exc
    if not result.is_finite():
        raise DatasetError(f"{case_id}: {field} must be finite")
    if result < 0:
        raise DatasetError(f"{case_id}: {field} must not be negative")
    return result


def _date(value: str, field: str, case_id: str, *, optional: bool = False) -> date | None:
    if not value and optional:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise DatasetError(f"{case_id}: {field} must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise DatasetError(f"{case_id}: {field} must use YYYY-MM-DD")
    return parsed


def load_requests(path: Path) -> tuple[CampaignRequest, ...]:
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != REQUEST_COLUMNS:
            raise DatasetError(f"{path}: unexpected CSV header")
        requests: list[CampaignRequest] = []
        seen: set[str] = set()
        for line_number, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise DatasetError(f"{path}:{line_number}: malformed CSV row")
            case_id = row["case_id"].strip()
            if not case_id or case_id in seen:
                raise DatasetError(f"{path}:{line_number}: blank or duplicate case_id {case_id!r}")
            seen.add(case_id)
            required = ("campaign_id", "question", "objective", "success_event", "secondary_metric", "secondary_operator")
            if any(not row[name].strip() for name in required):
                raise DatasetError(f"{case_id}: required request field is blank")
            if row["secondary_operator"] not in ("<=", ">="):
                raise DatasetError(f"{case_id}: unsupported secondary operator")
            requests.append(CampaignRequest(
                case_id=case_id,
                campaign_id=row["campaign_id"].strip(),
                question=row["question"],
                as_of=_date(row["as_of"], "as_of", case_id),  # validated as required above
                decision_deadline=_date(row["decision_deadline"], "decision_deadline", case_id, optional=True),
                budget_usd=_decimal(row["budget_usd"], "budget_usd", case_id),  # type: ignore[arg-type]
                objective=row["objective"].strip(),
                success_event=row["success_event"].strip(),
                outcome_value_usd=_decimal(row["outcome_value_usd"], "outcome_value_usd", case_id, optional=True),
                incentive_cost_usd=_decimal(row["incentive_cost_usd"], "incentive_cost_usd", case_id, optional=True),
                secondary_metric=row["secondary_metric"].strip(),
                secondary_operator=row["secondary_operator"].strip(),
                secondary_limit_pct=_decimal(row["secondary_limit_pct"], "secondary_limit_pct", case_id),  # type: ignore[arg-type]
            ))
    return tuple(requests)


def load_briefs(directory: Path) -> Mapping[str, CampaignBrief]:
    briefs: dict[str, CampaignBrief] = {}
    pattern = re.compile(r"^- \*\*Campaign ID\*\* `([^`]+)`\s*$", re.MULTILINE)
    for path in sorted(directory.glob("*.md")):
        markdown = path.read_text(encoding="utf-8")
        matches = pattern.findall(markdown)
        if len(matches) != 1:
            raise DatasetError(f"{path}: expected exactly one Campaign ID marker")
        campaign_id = matches[0]
        if campaign_id in briefs:
            raise DatasetError(f"duplicate campaign brief id {campaign_id}")
        briefs[campaign_id] = CampaignBrief(campaign_id, path, markdown)
    return MappingProxyType(briefs)


def load_sqlite_tables(dataset_dir: Path) -> Mapping[str, tuple[Mapping[str, object], ...]]:
    tables: dict[str, tuple[Mapping[str, object], ...]] = {}
    for filename, expected_table in DATABASE_TABLES.items():
        path = dataset_dir / filename
        if not path.is_file():
            raise DatasetError(f"missing database: {path}")
        connection = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if expected_table not in names:
                raise DatasetError(f"{path}: missing table {expected_table}")
            rows = connection.execute(f'SELECT * FROM "{expected_table}"').fetchall()
            tables[expected_table] = tuple(MappingProxyType(dict(row)) for row in rows)
        finally:
            connection.close()
    return MappingProxyType(tables)


def _source(table: str, row: Mapping[str, object]) -> SourceProvenance:
    source_id_column = {
        "delivery_report": "delivery_id",
        "outcome_reports": "report_id",
        "secondary_reports": "report_id",
        "ad_limits": "limit_id",
        "ab_tests": "comparison_id",
        "video_segment_metrics": "segment_report_id",
    }[table]
    source_id = str(row[source_id_column])
    if table == "ab_tests":
        source_id = f"{row['comparison_id']}/{row['arm_id']}/{row['delivery_id']}"
    return SourceProvenance(
        database=f"{table}.sqlite",
        table=table,
        source_id=source_id,
        original_row=MappingProxyType(dict(row)),
    )


def _field_date(row: Mapping[str, object], field: str, table: str, *, optional: bool = False) -> date | None:
    value = row[field]
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise DatasetError(f"{table}.{field}: expected ISO date, got {value!r}")
    return _date(value, field, _source(table, row).source_id, optional=optional)


def _field_int(row: Mapping[str, object], field: str, table: str, *, optional: bool = True) -> int | None:
    value = row[field]
    if value is None and optional:
        return None
    if isinstance(value, bool):
        raise DatasetError(f"{table}.{field}: boolean is not a valid count")
    try:
        parsed = int(value)  # SQLite may return either integers or integer strings.
    except (TypeError, ValueError, OverflowError) as exc:
        raise DatasetError(f"{table}.{field}: invalid integer {value!r}") from exc
    if str(parsed) != str(value).strip() and not isinstance(value, int):
        raise DatasetError(f"{table}.{field}: non-integral value {value!r}")
    if parsed < 0:
        raise DatasetError(f"{table}.{field}: count must not be negative")
    return parsed


def _field_money(row: Mapping[str, object], field: str, table: str, *, optional: bool = True) -> Decimal | None:
    value = row[field]
    if value is None and optional:
        return None
    try:
        parsed = Decimal(str(value))
    except InvalidOperation as exc:
        raise DatasetError(f"{table}.{field}: invalid amount {value!r}") from exc
    if not parsed.is_finite() or parsed < 0:
        raise DatasetError(f"{table}.{field}: amount must be finite and nonnegative")
    return parsed


def load_evidence_models(tables: Mapping[str, tuple[Mapping[str, object], ...]]) -> EvidenceCatalog:
    """Normalize database rows into typed evidence while retaining immutable source rows."""
    deliveries = tuple(Delivery(
        delivery_id=str(r["delivery_id"]), scope_id=str(r["scope_id"]),
        delivery_date=_field_date(r, "delivery_date", "delivery_report"),  # type: ignore[arg-type]
        impressions=_field_int(r, "impressions", "delivery_report"),
        clicks=_field_int(r, "clicks", "delivery_report"),
        interactions=_field_int(r, "interactions", "delivery_report"),
        video_starts=_field_int(r, "video_starts", "delivery_report"),
        spend_usd=_field_money(r, "spend_usd", "delivery_report"), ad_id=str(r["ad_id"]),
        provenance=_source("delivery_report", r),
    ) for r in tables["delivery_report"])
    outcome_reports = tuple(OutcomeReport(
        report_id=str(r["report_id"]), delivery_id=str(r["delivery_id"]),
        event=str(r["event"]), stage=str(r["stage"]),
        count=_field_int(r, "count", "outcome_reports"),
        reported_on=_field_date(r, "reported_on", "outcome_reports"),  # type: ignore[arg-type]
        settles_on=_field_date(r, "settles_on", "outcome_reports", optional=True),
        measurement_definition=(str(r["measurement_definition"]) if r["measurement_definition"] is not None else None),
        provenance=_source("outcome_reports", r),
    ) for r in tables["outcome_reports"])
    secondary_reports = tuple(SecondaryReport(
        report_id=str(r["report_id"]), delivery_id=str(r["delivery_id"]), metric=str(r["metric"]),
        numerator=_field_int(r, "numerator", "secondary_reports"),
        denominator=_field_int(r, "denominator", "secondary_reports"),
        window_days=_field_int(r, "window_days", "secondary_reports"),
        reported_on=_field_date(r, "reported_on", "secondary_reports"),  # type: ignore[arg-type]
        settles_on=_field_date(r, "settles_on", "secondary_reports", optional=True),
        provenance=_source("secondary_reports", r),
    ) for r in tables["secondary_reports"])
    ad_limits = tuple(AdLimit(
        limit_id=str(r["limit_id"]), scope_id=str(r["scope_id"]), ad_id=str(r["ad_id"]),
        max_spend_usd=_field_money(r, "max_spend_usd", "ad_limits"),
        remaining_capacity=_field_int(r, "remaining_capacity", "ad_limits"),
        effective_on=_field_date(r, "effective_on", "ad_limits"),  # type: ignore[arg-type]
        reported_on=_field_date(r, "reported_on", "ad_limits"),  # type: ignore[arg-type]
        reason=(str(r["reason"]) if r["reason"] is not None else None),
        provenance=_source("ad_limits", r),
    ) for r in tables["ad_limits"])
    ab_tests = tuple(ABTest(
        comparison_id=str(r["comparison_id"]), arm_id=str(r["arm_id"]), delivery_id=str(r["delivery_id"]),
        assignment_method=(str(r["assignment_method"]) if r["assignment_method"] is not None else None),
        changed_element=(str(r["changed_element"]) if r["changed_element"] is not None else None),
        held_fixed=(str(r["held_fixed"]) if r["held_fixed"] is not None else None),
        reported_on=_field_date(r, "reported_on", "ab_tests"),  # type: ignore[arg-type]
        provenance=_source("ab_tests", r),
    ) for r in tables["ab_tests"])
    video_metrics = tuple(VideoSegmentMetric(
        segment_report_id=str(r["segment_report_id"]), delivery_id=str(r["delivery_id"]),
        segment_start_ms=_field_int(r, "segment_start_ms", "video_segment_metrics", optional=False),  # type: ignore[arg-type]
        segment_end_ms=_field_int(r, "segment_end_ms", "video_segment_metrics", optional=False),  # type: ignore[arg-type]
        playbacks_at_start=_field_int(r, "playbacks_at_start", "video_segment_metrics"),
        playbacks_at_end=_field_int(r, "playbacks_at_end", "video_segment_metrics"),
        cta_clicks=_field_int(r, "cta_clicks", "video_segment_metrics"),
        reported_on=_field_date(r, "reported_on", "video_segment_metrics"),  # type: ignore[arg-type]
        provenance=_source("video_segment_metrics", r),
    ) for r in tables["video_segment_metrics"])
    for records, key, table in (
        (outcome_reports, "report_id", "outcome_reports"),
        (secondary_reports, "report_id", "secondary_reports"),
        (ad_limits, "limit_id", "ad_limits"),
        (video_metrics, "segment_report_id", "video_segment_metrics"),
    ):
        _unique_ids(({key: getattr(record, key)} for record in records), key, table)
    if len({(r.comparison_id, r.arm_id, r.delivery_id) for r in ab_tests}) != len(ab_tests):
        raise DatasetError("ab_tests: duplicate comparison/arm/delivery assignment")
    if len({r.delivery_id for r in deliveries}) != len(deliveries):
        raise DatasetError("delivery_report: duplicate delivery_id")
    return EvidenceCatalog(deliveries, outcome_reports, secondary_reports, ad_limits, ab_tests, video_metrics)


def _unique_ids(rows: Iterable[Mapping[str, object]], key: str, table: str) -> set[str]:
    identifiers = [str(row[key]) for row in rows]
    if len(identifiers) != len(set(identifiers)):
        raise DatasetError(f"{table}: duplicate {key}")
    return set(identifiers)


def validate_relationships(dataset: Dataset) -> None:
    tables = dataset.tables
    case_ids = {r.case_id for r in dataset.requests}
    campaign_ids = set(dataset.briefs)
    for request in (*dataset.requests, *dataset.sample_requests):
        if request.campaign_id not in campaign_ids:
            raise DatasetError(f"{request.case_id}: no brief for {request.campaign_id}")

    scope_rows = tables["case_scopes"]
    delivery_rows = tables["delivery_report"]
    ad_rows = tables["ads"]
    scope_ids = _unique_ids(scope_rows, "scope_id", "case_scopes")
    delivery_ids = _unique_ids(delivery_rows, "delivery_id", "delivery_report")
    ad_ids = _unique_ids(ad_rows, "ad_id", "ads")
    brief_campaigns = set(campaign_ids)

    request_ids = case_ids | {r.case_id for r in dataset.sample_requests}
    for row in scope_rows:
        # Shared/template scopes are intentionally not attached to a request.
        if row["case_id"] is None:
            continue
        if row["case_id"] not in request_ids:
            raise DatasetError(f"{row['scope_id']}: unknown case {row['case_id']}")
    for row in delivery_rows:
        if row["scope_id"] not in scope_ids or row["ad_id"] not in ad_ids:
            raise DatasetError(f"{row['delivery_id']}: unknown scope or ad")
    for row in ad_rows:
        if row["campaign_id"] not in brief_campaigns:
            raise DatasetError(f"{row['ad_id']}: unknown campaign {row['campaign_id']}")
    references = {
        "outcome_reports": ("delivery_id",),
        "secondary_reports": ("delivery_id",),
        "video_segment_metrics": ("delivery_id",),
        "ab_tests": ("delivery_id",),
        "ad_limits": ("scope_id", "ad_id"),
    }
    allowed = {"delivery_id": delivery_ids, "scope_id": scope_ids, "ad_id": ad_ids}
    for table, columns in references.items():
        for row in tables[table]:
            for column in columns:
                if row[column] not in allowed[column]:
                    raise DatasetError(f"{table}: {column} reference {row[column]!r} does not exist")


def validate_media_references(dataset: Dataset, dataset_dir: Path) -> None:
    root = dataset_dir.resolve()
    for row in dataset.tables["ads"]:
        raw_paths = row["media_path"]
        if raw_paths is None or not str(raw_paths).strip():
            continue
        # Some carousel ads store one relative asset path per line.
        for raw_path in str(raw_paths).splitlines():
            relative = Path(raw_path.strip())
            resolved = (root / relative).resolve()
            if relative.is_absolute() or not resolved.is_relative_to(root):
                raise DatasetError(f"{row['ad_id']}: media path escapes dataset: {raw_path!r}")
            if not resolved.is_file():
                raise DatasetError(f"{row['ad_id']}: missing media file {raw_path!r}")


def load_dataset(dataset_dir: Path) -> Dataset:
    dataset_dir = dataset_dir.resolve()
    requests = load_requests(dataset_dir / "marketing_requests.csv")
    sample_requests = load_requests(dataset_dir / "sample_marketing_requests.csv")
    briefs = load_briefs(dataset_dir / "campaign_briefs")
    tables = load_sqlite_tables(dataset_dir)
    evidence = load_evidence_models(tables)
    dataset = Dataset(requests, sample_requests, briefs, tables, evidence)
    validate_relationships(dataset)
    validate_media_references(dataset, dataset_dir)
    return dataset
