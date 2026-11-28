from datetime import UTC, datetime
from uuid import UUID

from pydantic import AliasPath, BaseModel, ConfigDict, Field, field_validator

from app.schemas.types import NameStr
from app.schemas.workout_exercise import WorkoutExerciseResponse

MAX_WORKOUT_EXERCISES = 50


class WorkoutSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    routine_id: UUID | None = None
    routine_name: NameStr | None = Field(
        default=None, validation_alias=AliasPath("routine", "name")
    )
    started_at: datetime
    completed_at: datetime | None = None

    @field_validator("started_at", "completed_at")
    @classmethod
    def set_utc_timezone(cls, timestamp: datetime | None) -> datetime | None:
        if timestamp is not None and timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=UTC)
        return timestamp


class WorkoutSessionResponse(WorkoutSessionSummary):
    workout_exercises: list[WorkoutExerciseResponse]
