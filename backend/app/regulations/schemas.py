from pydantic import BaseModel, Field


class KBIngestUrlRequest(BaseModel):
    url: str = Field(max_length=2000)
    source: str = Field(min_length=1, max_length=200)
    regulation: str = "general"
    doc_type: str = "regulation"


class KBLoadPresetRequest(BaseModel):
    name: str


class RegWatchRequest(BaseModel):
    url: str = Field(max_length=2000)
    name: str = Field(min_length=1, max_length=200)
    regulation: str = "general"
