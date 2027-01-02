import pandas as pd

from .calculations import (
    calculate_acceptance_summary,
    calculate_applications_per_project,
    calculate_match_score_by_status,
    calculate_missing_skills,
    calculate_skill_demand,
)
from .database import load_analytics_inputs
from .exports import (
    REPORT_FILENAMES,
    dataframe_to_csv,
    report_dataframe,
)

__all__ = [
    "REPORT_FILENAMES",
    "calculate_acceptance_summary",
    "calculate_applications_per_project",
    "calculate_match_score_by_status",
    "calculate_missing_skills",
    "calculate_skill_demand",
    "dataframe_to_csv",
    "frame_records",
    "get_analytics",
    "report_dataframe",
]


def get_analytics():
    data = load_analytics_inputs()
    return {
        "skill_demand": calculate_skill_demand(
            data["skills"], data["project_skills"]
        ),
        "missing_skills": calculate_missing_skills(
            data["applications"],
            data["project_skills"],
            data["freelancer_skills"],
        ),
        "applications_per_project": (
            calculate_applications_per_project(
                data["projects"], data["applications"]
            )
        ),
        "acceptance": calculate_acceptance_summary(
            data["applications"]
        ),
        "match_score_by_status": calculate_match_score_by_status(
            data["applications"]
        ),
    }


def frame_records(frame):
    records = []
    for row in frame.to_dict(orient="records"):
        clean_row = {}
        for key, value in row.items():
            if value is None:
                clean_row[key] = None
                continue
            try:
                if pd.isna(value):
                    clean_row[key] = None
                    continue
            except (TypeError, ValueError):
                pass
            if hasattr(value, "item"):
                value = value.item()
            clean_row[key] = value
        records.append(clean_row)
    return records
