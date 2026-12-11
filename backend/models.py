
from pydantic import BaseModel, Field, EmailStr
from datetime import date
from typing import Optional, List


# ---------------------------------------
# INVESTIGATION CASE MODEL
# ---------------------------------------

class CaseCreate(BaseModel):

    case_title: str = Field(
        min_length=3,
        max_length=150
    )

    description: str = Field(
        min_length=10,
        max_length=2000
    )

    case_type: str = Field(
        min_length=3,
        max_length=100
    )

    incident_date: Optional[date] = None

    assigned_users: List[EmailStr] = Field(
        default_factory=list,
        max_length=20
    )


# ---------------------------------------
# CASE UPDATE MODEL
# ---------------------------------------

class CaseUpdate(BaseModel):

    case_title: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=150
    )

    description: Optional[str] = Field(
        default=None,
        min_length=10,
        max_length=2000
    )

    case_type: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=100
    )

    incident_date: Optional[date] = None

    assigned_users: Optional[List[EmailStr]] = Field(
        default=None,
        max_length=20
    )
