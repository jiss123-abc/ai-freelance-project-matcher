import pandas as pd

ACCEPTED = "accepted"
REJECTED = "rejected"
PENDING = "pending"
STATUS_ORDER = (ACCEPTED, REJECTED, PENDING)

SKILL_DEMAND_COLUMNS = [
    "skill_id",
    "skill_name",
    "skill_type",
    "project_count",
    "open_project_count",
]
MISSING_SKILLS_COLUMNS = [
    "skill_id",
    "skill_name",
    "missing_application_count",
]
APPLICATIONS_PER_PROJECT_COLUMNS = [
    "project_id",
    "project_title",
    "project_status",
    "application_count",
]
MATCH_SCORE_COLUMNS = [
    "status",
    "application_count",
    "scored_application_count",
    "average_match_score",
]


def _normalized_status(values):
    return (
        values.fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )


def calculate_skill_demand(skills, project_skills):
    if skills.empty:
        return pd.DataFrame(columns=SKILL_DEMAND_COLUMNS)

    if project_skills.empty:
        project_counts = pd.DataFrame(
            columns=["skill_id", "project_count"]
        )
        open_counts = pd.DataFrame(
            columns=["skill_id", "open_project_count"]
        )
    else:
        project_counts = (
            project_skills.groupby("skill_id")
            .size()
            .reset_index(name="project_count")
        )
        open_project_skills = project_skills[
            _normalized_status(project_skills["project_status"]) == "open"
        ]
        if open_project_skills.empty:
            open_counts = pd.DataFrame(
                columns=["skill_id", "open_project_count"]
            )
        else:
            open_counts = (
                open_project_skills.groupby("skill_id")
                .size()
                .reset_index(name="open_project_count")
            )

    result = skills[
        ["skill_id", "skill_name", "skill_type"]
    ].merge(
        project_counts,
        on="skill_id",
        how="left",
    ).merge(
        open_counts,
        on="skill_id",
        how="left",
    )
    result["project_count"] = (
        result["project_count"].fillna(0).astype(int)
    )
    result["open_project_count"] = (
        result["open_project_count"].fillna(0).astype(int)
    )
    result = result.sort_values(
        ["project_count", "skill_name"],
        ascending=[False, True],
        kind="mergesort",
    )
    return result[SKILL_DEMAND_COLUMNS].reset_index(drop=True)


def calculate_missing_skills(
    applications,
    project_skills,
    freelancer_skills,
):
    if applications.empty or project_skills.empty:
        return pd.DataFrame(columns=MISSING_SKILLS_COLUMNS)

    application_skills = applications[
        ["application_id", "profile_id", "project_id"]
    ].merge(
        project_skills[
            ["project_id", "skill_id", "skill_name"]
        ].drop_duplicates(),
        on="project_id",
        how="inner",
    )
    if application_skills.empty:
        return pd.DataFrame(columns=MISSING_SKILLS_COLUMNS)

    owned = freelancer_skills[
        ["profile_id", "skill_id"]
    ].drop_duplicates().assign(_has_skill=True)
    merged = application_skills.merge(
        owned,
        on=["profile_id", "skill_id"],
        how="left",
    )
    missing = merged[merged["_has_skill"].isna()]
    if missing.empty:
        return pd.DataFrame(columns=MISSING_SKILLS_COLUMNS)

    result = (
        missing.groupby(["skill_id", "skill_name"])
        .size()
        .reset_index(name="missing_application_count")
        .sort_values(
            ["missing_application_count", "skill_name"],
            ascending=[False, True],
            kind="mergesort",
        )
    )
    return result[MISSING_SKILLS_COLUMNS].reset_index(drop=True)


def calculate_applications_per_project(projects, applications):
    if projects.empty:
        return pd.DataFrame(
            columns=APPLICATIONS_PER_PROJECT_COLUMNS
        )

    if applications.empty:
        counts = pd.DataFrame(
            columns=["project_id", "application_count"]
        )
    else:
        counts = (
            applications.groupby("project_id")
            .size()
            .reset_index(name="application_count")
        )

    result = projects[
        ["project_id", "title", "status"]
    ].rename(
        columns={
            "title": "project_title",
            "status": "project_status",
        }
    ).merge(
        counts,
        on="project_id",
        how="left",
    )
    result["application_count"] = (
        result["application_count"].fillna(0).astype(int)
    )
    result = result.sort_values(
        ["application_count", "project_title"],
        ascending=[False, True],
        kind="mergesort",
    )
    return result[
        APPLICATIONS_PER_PROJECT_COLUMNS
    ].reset_index(drop=True)


def calculate_acceptance_summary(applications):
    if applications.empty:
        return {
            "accepted": 0,
            "rejected": 0,
            "pending": 0,
            "decided": 0,
            "acceptance_rate": None,
        }

    statuses = _normalized_status(applications["status"])
    accepted = int((statuses == ACCEPTED).sum())
    rejected = int((statuses == REJECTED).sum())
    pending = int((statuses == PENDING).sum())
    decided = accepted + rejected
    rate = accepted / decided if decided else None
    return {
        "accepted": accepted,
        "rejected": rejected,
        "pending": pending,
        "decided": decided,
        "acceptance_rate": rate,
    }


def calculate_match_score_by_status(applications):
    if applications.empty:
        return pd.DataFrame(columns=MATCH_SCORE_COLUMNS)

    working = pd.DataFrame(
        {
            "status": _normalized_status(applications["status"]),
            "application_id": applications["application_id"],
            "match_score": pd.to_numeric(
                applications["match_score"], errors="coerce"
            ),
        }
    )
    working = working[working["status"].isin(STATUS_ORDER)]
    if working.empty:
        return pd.DataFrame(columns=MATCH_SCORE_COLUMNS)

    all_counts = (
        working.groupby("status")
        .size()
        .rename("application_count")
    )
    scored = working.dropna(subset=["match_score"])
    if scored.empty:
        return pd.DataFrame(columns=MATCH_SCORE_COLUMNS)

    scored_stats = scored.groupby("status").agg(
        scored_application_count=("application_id", "count"),
        average_match_score=("match_score", "mean"),
    )
    result = pd.concat([all_counts, scored_stats], axis=1).dropna(
        subset=["scored_application_count"]
    )
    statuses = [status for status in STATUS_ORDER if status in result.index]
    result = result.loc[statuses].reset_index()
    result["application_count"] = result[
        "application_count"
    ].astype(int)
    result["scored_application_count"] = result[
        "scored_application_count"
    ].astype(int)
    result["average_match_score"] = result[
        "average_match_score"
    ].round(2)
    return result[MATCH_SCORE_COLUMNS].reset_index(drop=True)
