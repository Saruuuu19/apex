from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import Exercise, Routine, RoutineExercise, Set, User
from app.schemas.routine import RoutineCreate, RoutineResponse, RoutineUpdate

router = APIRouter(prefix="/routines", tags=["Routines"])
load_plan = selectinload(Routine.routine_exercises).selectinload(RoutineExercise.sets)


def get_owned_routine(
    routine_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Routine:
    routine = db.get(
        Routine,
        routine_id,
        options=[load_plan],
        with_for_update=True,
    )
    if routine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found."
        )
    if routine.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the routine owner can modify it.",
        )
    return routine


@router.post("/", response_model=RoutineResponse, status_code=status.HTTP_201_CREATED)
def create_routine(
    routine: RoutineCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RoutineResponse:
    exercise_ids = {exercise.exercise_id for exercise in routine.routine_exercises}
    found_ids = set(
        db.scalars(select(Exercise.id).where(Exercise.id.in_(exercise_ids)))
    )
    if exercise_ids != found_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="One or more exercises do not exist.",
        )

    created = Routine(
        user_id=current_user.id,
        name=routine.name,
        routine_exercises=[
            RoutineExercise(
                exercise_id=exercise.exercise_id,
                order=exercise.order,
                sets=[
                    Set(**planned_set.model_dump())
                    for planned_set in sorted(
                        exercise.sets, key=lambda item: item.order
                    )
                ],
            )
            for exercise in sorted(
                routine.routine_exercises, key=lambda item: item.order
            )
        ],
    )
    db.add(created)
    db.flush()
    response = RoutineResponse.model_validate(created)
    db.commit()
    return response


@router.get("/user/{user_id}", response_model=list[RoutineResponse])
def get_user_routines(
    user_id: UUID,
    db: Annotated[Session, Depends(get_db)],
):
    statement = (
        select(Routine)
        .where(Routine.user_id == user_id)
        .options(load_plan)
        .order_by(Routine.id)
    )
    return db.scalars(statement).all()


@router.get("/{routine_id}", response_model=RoutineResponse)
def get_routine(
    routine_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> Routine:
    routine = db.get(
        Routine,
        routine_id,
        options=[load_plan],
    )
    if routine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found."
        )
    return routine


@router.patch("/{routine_id}", response_model=RoutineResponse)
def patch_routine(
    routine: RoutineUpdate,
    owned_routine: Annotated[Routine, Depends(get_owned_routine)],
    db: Annotated[Session, Depends(get_db)],
) -> RoutineResponse:
    if "name" in routine:
        owned_routine.name = routine["name"]
    response = RoutineResponse.model_validate(owned_routine)
    db.commit()
    return response


@router.delete("/{routine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_routine(
    routine: Annotated[Routine, Depends(get_owned_routine)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    db.delete(routine)
    db.commit()
