from uuid import UUID

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from app.schemas.types import NameStr, UtcDatetime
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
    started_at: UtcDatetime
    completed_at: UtcDatetime | None = None


class WorkoutSessionResponse(WorkoutSessionSummary):
    workout_exercises: list[WorkoutExerciseResponse]
