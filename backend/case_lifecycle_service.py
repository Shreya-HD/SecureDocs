from fastapi import HTTPException


CASE_STATUS_TRANSITIONS = {
    "Open": {"Active", "Under Investigation", "Closed"},
    "Active": {"Under Investigation", "Closed"},
    "Under Investigation": {"Active", "Closed"},
    "Closed": {"Active", "Archived"},
    "Archived": set(),
}

ACTIVE_CASE_STATUSES = frozenset(
    {"Open", "Active", "Under Investigation"}
)


def require_case_accepts_evidence(case) -> None:
    if case.status not in ACTIVE_CASE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Evidence cannot be added while this case is "
                f"{case.status}."
            ),
        )
