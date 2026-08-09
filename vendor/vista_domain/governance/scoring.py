"""Deterministic score calculation from structured findings."""
from __future__ import annotations
from datetime import datetime, timezone
from models.data_quality_score import DataQualityScore
from models.validation_result import ValidationRun, ValidationSeverity

def calculate_score(run: ValidationRun, settings: dict[str, float|str]) -> DataQualityScore:
    score=100.0; explanation=["Starting score: 100.00"]
    critical_ids=set(str(x) for x in settings.get("critical_rule_ids", "").split(",") if x)
    critical=0
    for result in run.results:
        factor=1.0
        if result.affected_rows and settings.get("row_count", 0): factor += float(settings["affected_row_weight"])*min(result.affected_rows/int(settings["row_count"]),1)
        penalty=0.0
        if result.severity is ValidationSeverity.WARNING: penalty=float(settings["warning_base_penalty"])*factor
        if result.severity is ValidationSeverity.ERROR:
            penalty=float(settings["error_base_penalty"])*factor
            if result.rule_id in critical_ids or result.validator=="header": critical+=1; penalty=max(penalty,float(settings["critical_error_penalty"])); explanation.append(f"Critical finding: {result.rule_id}")
        if penalty: score-=penalty; explanation.append(f"{result.rule_id}: -{penalty:.2f}")
    if critical: score=min(score,float(settings["minimum_score_after_critical_error"])); explanation.append("Critical-error score cap applied.")
    score=max(0,min(100,score));
    band="Excellent" if score>=float(settings["excellent_score_threshold"]) else "Good" if score>=float(settings["good_score_threshold"]) else "Needs Review" if score>=float(settings["review_score_threshold"]) else "Poor" if score>=float(settings["poor_score_threshold"]) else "Critical"
    explanation.extend((f"Final score: {score:.2f}",f"Quality band: {band}"))
    return DataQualityScore(score,band,run.total_checks,run.passed_count,run.warning_count,run.error_count,critical,datetime.now(timezone.utc),tuple(explanation),str(settings["score_version"]))
