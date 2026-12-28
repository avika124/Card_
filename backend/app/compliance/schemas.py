from typing import Literal

from pydantic import BaseModel, Field


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected", "escalated", "in_review"]
    notes: str = Field(default="", max_length=5000)
