"""Camera Pydantic schemas for API request/response."""

from datetime import datetime
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Page, PaginationMeta


class CameraSourceBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    provider: str = Field(..., min_length=1, max_length=100)
    base_url: Optional[str] = Field(None, max_length=500)
    config: Optional[dict] = None
    is_enabled: bool = True


class CameraSourceCreate(CameraSourceBase):
    pass


class CameraSourceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    base_url: Optional[str] = Field(None, max_length=500)
    config: Optional[dict] = None
    is_enabled: Optional[bool] = None


class CameraSourceRead(CameraSourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_enabled: bool
    last_sync_at: Optional[datetime] = None
    sync_status: Optional[str] = None
    error_count: int
    last_error: Optional[str] = None
    last_success_at: Optional[datetime] = None
    consecutive_failures: int
    last_checked_at: Optional[datetime] = None


class CameraBase(BaseModel):
    source_id: int = Field(..., gt=0)
    provider_camera_id: str = Field(..., min_length=1, max_length=255)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    source_url: Optional[str] = Field(None, max_length=500)
    metadata_url: Optional[str] = Field(None, max_length=500)
    content_type: str = Field(..., min_length=1, max_length=50)
    camera_type: str = Field(..., min_length=1, max_length=50)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_name: Optional[str] = Field(None, max_length=255)
    country_code: Optional[str] = Field(None, min_length=2, max_length=3)
    region: Optional[str] = Field(None, max_length=100)
    status: str = Field(default="unverified", max_length=50)
    verification_status: Optional[str] = Field(None, max_length=50)
    is_enabled: bool = True
    metadata: Optional[dict] = None


class CameraCreate(CameraBase):
    pass


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    source_url: Optional[str] = Field(None, max_length=500)
    metadata_url: Optional[str] = Field(None, max_length=500)
    content_type: Optional[str] = Field(None, min_length=1, max_length=50)
    camera_type: Optional[str] = Field(None, min_length=1, max_length=50)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_name: Optional[str] = Field(None, max_length=255)
    country_code: Optional[str] = Field(None, min_length=2, max_length=3)
    region: Optional[str] = Field(None, max_length=100)
    status: Optional[str] = Field(None, max_length=50)
    verification_status: Optional[str] = Field(None, max_length=50)
    is_enabled: Optional[bool] = None
    metadata: Optional[dict] = None


class CameraRead(CameraBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stream_url: Optional[str] = None  # Batch 43: HLS URL from metadata, when the camera streams video
    last_checked_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None