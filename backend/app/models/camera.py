"""Camera schemas (collection: `cameras`).

Source types:
* rtsp   - IP camera stream, e.g. rtsp://user:pass@10.0.0.5:554/stream1
* http   - MJPEG over HTTP, e.g. a phone running an "IP Webcam" app
* file   - an uploaded video, looped (the demo camera uses this)
* device - a webcam attached to the machine running the vision worker (index 0, 1...)
"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.common import PyObjectId


class SourceType(StrEnum):
    RTSP = "rtsp"
    HTTP = "http"
    FILE = "file"
    DEVICE = "device"


CameraState = Literal["starting", "online", "reconnecting", "offline", "disabled", "error"]


def _check_source(source_type: SourceType, uri: str) -> str:
    uri = uri.strip()
    if source_type == SourceType.RTSP and not uri.lower().startswith(("rtsp://", "rtsps://")):
        raise ValueError("RTSP address must start with rtsp://")
    if source_type == SourceType.HTTP and not uri.lower().startswith(("http://", "https://")):
        raise ValueError("Stream address must start with http:// or https://")
    if source_type == SourceType.DEVICE and not (uri.isdigit() and int(uri) < 16):
        raise ValueError("Webcam number must be 0 to 15 (0 is the first webcam)")
    if source_type == SourceType.FILE and (not uri.startswith("videos/") or ".." in uri):
        raise ValueError("Upload a video first")
    return uri


class CameraCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    location: str = Field("", max_length=120)
    source_type: SourceType
    source_uri: str = Field(min_length=1, max_length=500)
    fps_target: int = Field(5, ge=1, le=30, description="Frames analysed per second")
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be blank")
        return v

    @model_validator(mode="after")
    def _source(self) -> "CameraCreate":
        self.source_uri = _check_source(self.source_type, self.source_uri)
        return self


class CameraUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    location: str | None = Field(None, max_length=120)
    source_type: SourceType | None = None
    source_uri: str | None = Field(None, min_length=1, max_length=500)
    fps_target: int | None = Field(None, ge=1, le=30)
    enabled: bool | None = None


class CameraStatus(BaseModel):
    """Live status, written by the vision worker to Redis every second."""

    state: CameraState = "offline"
    fps: float = 0.0
    last_frame_at: datetime | None = None
    message: str | None = None
    model: str | None = None
    people: int = 0


class CameraOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    name: str
    location: str
    source_type: SourceType
    # Credentials inside RTSP URLs are masked before leaving the API.
    source_display: str
    fps_target: int
    enabled: bool
    is_demo: bool = False
    zone_count: int = 0
    status: CameraStatus = CameraStatus()
    created_at: datetime
    updated_at: datetime


class UploadOut(BaseModel):
    source_uri: str
    filename: str
    size_bytes: int
