from datetime import UTC, datetime
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import (
    Exercise,
    Routine,
    RoutineExercise,
    Set,
    User,
    WorkoutExercise,
    WorkoutSession,
)
from app.schemas.sets import (
    CompletedWorkoutSet,
    WorkoutSetCreate,
    WorkoutSetResponse,
    WorkoutSetUpdate,
)
from app.schemas.workout_exercise import (
    WorkoutExerciseCreate,
    WorkoutExerciseResponse,
    WorkoutExerciseUpdate,
)
from app.schemas.workout_session import (
    MAX_WORKOUT_EXERCISES,
    WorkoutSessionResponse,
    WorkoutSessionSummary,
)

router = APIRouter(prefix="/workout-sessions", tags=["Workout Sessions"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
load_routine = joinedload(WorkoutSession.routine)
load_exercises = joinedload(WorkoutSession.workout_exercises).joinedload(
    WorkoutExercise.sets
)


def get_owned_workout(
    session_id: UUID, current_user: CurrentUser, db: DbSession
) -> WorkoutSession:
    workout = (
        db.scalars(
            select(WorkoutSession)
            .where(
                WorkoutSession.id == session_id,
                WorkoutSession.user_id == current_user.id,
            )
            .options(load_routine, load_exercises)
        )
        .unique()
        .one_or_none()
    )
    if workout is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workout session not found.")
    return workout


def lock_owned_workout(
    session_id: UUID, current_user: CurrentUser, db: DbSession
) -> WorkoutSession:
    # A no-op write serializes completion and edits even on SQLite.
    db.execute(
        update(WorkoutSession)
        .where(
            WorkoutSession.id == session_id, WorkoutSession.user_id == current_user.id
        )
        .values(completed_at=WorkoutSession.completed_at)
    )
    return get_owned_workout(session_id, current_user, db)


def get_open_workout(
    workout: Annotated[WorkoutSession, Depends(lock_owned_workout)],
) -> WorkoutSession:
    if workout.completed_at is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Workout session is already completed."
        )
    return workout


def get_session_exercise(
    workout_exercise_id: UUID,
    workout: Annotated[WorkoutSession, Depends(get_open_workout)],
) -> WorkoutExercise:
    for exercise in workout.workout_exercises:
        if exercise.id == workout_exercise_id:
            return exercise
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Workout exercise not found.")


def get_exercise_set(
    set_id: UUID,
    exercise: Annotated[WorkoutExercise, Depends(get_session_exercise)],
) -> Set:
    for workout_set in exercise.sets:
        if workout_set.id == set_id:
            return workout_set
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Workout set not found.")


def create_workout(db: Session, workout: WorkoutSession) -> WorkoutSessionResponse:
    user_id = workout.user_id
    db.add(workout)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        sqlite_active_conflict = (
            getattr(exc.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_UNIQUE
            and str(exc.orig) == "UNIQUE constraint failed: workout_sessions.user_id"
        )
        postgres_active_conflict = (
            getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            == "uq_workout_sessions_active_user"
        )
        if not (sqlite_active_conflict or postgres_active_conflict):
            raise
        active_id = db.scalar(
            select(WorkoutSession.id).where(
                WorkoutSession.user_id == user_id, WorkoutSession.completed_at.is_(None)
            )
        )
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {
                "message": "A workout session is already in progress.",
                "session_id": str(active_id) if active_id is not None else None,
            },
        ) from exc

    response = WorkoutSessionResponse.model_validate(workout)
    db.commit()
    return response


def validate_completed_set(workout_set: Set, status_code: int) -> None:
    try:
        CompletedWorkoutSet.model_validate(workout_set, from_attributes=True)
    except ValidationError as exc:
        raise HTTPException(
            status_code,
            f"Set {workout_set.id} requires positive reps, non-negative weight, "
            "and RPE between 0 and 10 when provided.",
        ) from exc


def require_catalog_exercise(db: Session, exercise_id: UUID) -> None:
    if db.get(Exercise, exercise_id) is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Exercise does not exist."
        )


def copy_routine_exercise(exercise: RoutineExercise) -> WorkoutExercise:
    sets = sorted(exercise.sets, key=lambda item: (item.order, item.id))
    has_duplicate_order = len({planned_set.order for planned_set in sets}) != len(sets)
    return WorkoutExercise(
        exercise_id=exercise.exercise_id,
        position=exercise.order,
        sets=[
            Set(
                order=position if has_duplicate_order else planned_set.order,
                set_type=planned_set.set_type,
                reps=planned_set.reps,
                weight=planned_set.weight,
                rpe=planned_set.rpe,
            )
            for position, planned_set in enumerate(sets, 1)
        ],
    )


@router.post(
    "/", response_model=WorkoutSessionResponse, status_code=status.HTTP_201_CREATED
)
def start_workout_session(
    current_user: CurrentUser, db: DbSession
) -> WorkoutSessionResponse:
    return create_workout(db, WorkoutSession(user_id=current_user.id))


@router.post(
    "/from-routine/{routine_id}",
    response_model=WorkoutSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_workout_session_from_routine(
    routine_id: UUID, current_user: CurrentUser, db: DbSession
) -> WorkoutSessionResponse:
    routine = (
        db.scalars(
            select(Routine)
            .where(Routine.id == routine_id, Routine.user_id == current_user.id)
            .options(
                joinedload(Routine.routine_exercises).joinedload(RoutineExercise.sets)
            )
        )
        .unique()
        .one_or_none()
    )
    if routine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Routine not found.")

    workout = WorkoutSession(
        user_id=current_user.id,
        routine=routine,
        workout_exercises=[
            copy_routine_exercise(exercise) for exercise in routine.routine_exercises
        ],
    )
    return create_workout(db, workout)


@router.get("/", response_model=list[WorkoutSessionSummary])
def list_workout_sessions(current_user: CurrentUser, db: DbSession):
    return db.scalars(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == current_user.id)
        .options(load_routine)
        .order_by(WorkoutSession.started_at.desc(), WorkoutSession.id.desc())
    ).all()


@router.get("/active", response_model=WorkoutSessionResponse | None)
def get_active_workout_session(
    current_user: CurrentUser, db: DbSession, response: Response
) -> WorkoutSession | None:
    response.headers["Cache-Control"] = "no-store"
    return (
        db.scalars(
            select(WorkoutSession)
            .where(
                WorkoutSession.user_id == current_user.id,
                WorkoutSession.completed_at.is_(None),
            )
            .options(load_routine, load_exercises)
        )
        .unique()
        .one_or_none()
    )


@router.get("/{session_id}", response_model=WorkoutSessionResponse)
def get_workout_session(
    workout: Annotated[WorkoutSession, Depends(get_owned_workout)],
) -> WorkoutSession:
    return workout


@router.post("/{session_id}/complete", response_model=WorkoutSessionResponse)
def complete_workout_session(
    workout: Annotated[WorkoutSession, Depends(lock_owned_workout)], db: DbSession
) -> WorkoutSessionResponse:
    if workout.completed_at is None:
        if not workout.workout_exercises or any(
            not exercise.sets for exercise in workout.workout_exercises
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A workout needs at least one exercise and one set per exercise.",
            )
        for exercise in workout.workout_exercises:
            for workout_set in exercise.sets:
                if not workout_set.completed:
                    raise HTTPException(
                        status.HTTP_409_CONFLICT, f"Set {workout_set.id} is incomplete."
                    )
                validate_completed_set(workout_set, status.HTTP_409_CONFLICT)
        workout.completed_at = datetime.now(UTC).replace(tzinfo=None)

    response = WorkoutSessionResponse.model_validate(workout)
    db.commit()
    return response


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workout_session(
    workout: Annotated[WorkoutSession, Depends(lock_owned_workout)], db: DbSession
) -> None:
    db.delete(workout)
    db.commit()


@router.post(
    "/{session_id}/exercises",
    response_model=WorkoutExerciseResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_workout_exercise(
    exercise: WorkoutExerciseCreate,
    workout: Annotated[WorkoutSession, Depends(get_open_workout)],
    db: DbSession,
) -> WorkoutExerciseResponse:
    require_catalog_exercise(db, exercise.exercise_id)
    if len(workout.workout_exercises) >= MAX_WORKOUT_EXERCISES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Workout exercise limit reached.")
    if any(item.position == exercise.order for item in workout.workout_exercises):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Exercise order is already in use."
        )

    created = WorkoutExercise(
        exercise_id=exercise.exercise_id,
        position=exercise.order,
        sets=[
            Set(**workout_set.model_dump())
            for workout_set in sorted(exercise.sets, key=lambda item: item.order)
        ],
    )
    workout.workout_exercises.append(created)
    db.flush()
    response = WorkoutExerciseResponse.model_validate(created)
    db.commit()
    return response


@router.patch(
    "/{session_id}/exercises/{workout_exercise_id}",
    response_model=WorkoutExerciseResponse,
)
def update_workout_exercise(
    replacement: WorkoutExerciseUpdate,
    exercise: Annotated[WorkoutExercise, Depends(get_session_exercise)],
    db: DbSession,
) -> WorkoutExerciseResponse:
    if replacement.exercise_id != exercise.exercise_id:
        require_catalog_exercise(db, replacement.exercise_id)
        if any(workout_set.completed for workout_set in exercise.sets):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "An exercise with completed sets cannot be replaced.",
            )
        exercise.exercise_id = replacement.exercise_id
        for workout_set in exercise.sets:
            workout_set.reps = None
            workout_set.weight = None
            workout_set.rpe = None

    response = WorkoutExerciseResponse.model_validate(exercise)
    db.commit()
    return response


@router.delete(
    "/{session_id}/exercises/{workout_exercise_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_workout_exercise(
    exercise: Annotated[WorkoutExercise, Depends(get_session_exercise)], db: DbSession
) -> None:
    db.delete(exercise)
    db.commit()


@router.post(
    "/{session_id}/exercises/{workout_exercise_id}/sets",
    response_model=WorkoutSetResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_set(
    workout_set: WorkoutSetCreate,
    exercise: Annotated[WorkoutExercise, Depends(get_session_exercise)],
    db: DbSession,
) -> WorkoutSetResponse:
    if any(item.order == workout_set.order for item in exercise.sets):
        raise HTTPException(status.HTTP_409_CONFLICT, "Set order is already in use.")
    created = Set(**workout_set.model_dump())
    exercise.sets.append(created)
    db.flush()
    response = WorkoutSetResponse.model_validate(created)
    db.commit()
    return response


@router.patch(
    "/{session_id}/exercises/{workout_exercise_id}/sets/{set_id}",
    response_model=WorkoutSetResponse,
)
def update_set(
    changes: WorkoutSetUpdate,
    workout_set: Annotated[Set, Depends(get_exercise_set)],
    db: DbSession,
) -> WorkoutSetResponse:
    for field, value in changes.items():
        setattr(workout_set, field, value)
    if workout_set.completed:
        validate_completed_set(workout_set, status.HTTP_422_UNPROCESSABLE_CONTENT)
    response = WorkoutSetResponse.model_validate(workout_set)
    db.commit()
    return response


@router.delete(
    "/{session_id}/exercises/{workout_exercise_id}/sets/{set_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_set(
    workout_set: Annotated[Set, Depends(get_exercise_set)], db: DbSession
) -> None:
    db.delete(workout_set)
    db.commit()
