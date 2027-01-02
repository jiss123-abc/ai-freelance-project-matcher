import pandas as pd

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
REPORT_FILENAMES = {
    "skill-demand": "skill_demand.csv",
    "missing-skills": "missing_skills.csv",
    "applications-per-project": "applications_per_project.csv",
    "acceptance-rate": "acceptance_rate.csv",
    "match-score-acceptance": "match_score_acceptance.csv",
}


def sanitize_csv_value(value):
    if not isinstance(value, str) or not value:
        return value
    if value[0] in FORMULA_PREFIXES:
        return "'" + value
    stripped = value.lstrip(" \t\r\n")
    if stripped and stripped[0] in FORMULA_PREFIXES:
        return "'" + value
    return value


def sanitize_dataframe_for_csv(frame):
    sanitized = frame.copy()
    for column in sanitized.columns:
        sanitized[column] = sanitized[column].map(sanitize_csv_value)
    return sanitized


def dataframe_to_csv(frame):
    sanitized = sanitize_dataframe_for_csv(frame)
    return sanitized.to_csv(index=False, lineterminator="\n")


def acceptance_report_dataframe(summary):
    rate = summary["acceptance_rate"]
    return pd.DataFrame(
        [
            {
                "accepted": summary["accepted"],
                "rejected": summary["rejected"],
                "pending": summary["pending"],
                "decided": summary["decided"],
                "acceptance_rate": "" if rate is None else rate,
            }
        ],
        columns=[
            "accepted",
            "rejected",
            "pending",
            "decided",
            "acceptance_rate",
        ],
    )


def report_dataframe(report, analytics):
    if report == "skill-demand":
        return analytics["skill_demand"].copy()
    if report == "missing-skills":
        return analytics["missing_skills"].copy()
    if report == "applications-per-project":
        return analytics["applications_per_project"].copy()
    if report == "acceptance-rate":
        return acceptance_report_dataframe(analytics["acceptance"])
    if report == "match-score-acceptance":
        return analytics["match_score_by_status"].copy()
    raise KeyError(report)
