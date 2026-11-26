from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import Exercise
from app.models.enums import Equipment, MuscleGroup
from app.models.user import User
from app.schemas.exercise import ExerciseResponse

router = APIRouter(prefix="/exercises", tags=["Exercises"])


@router.get("/", response_model=list[ExerciseResponse], status_code=status.HTTP_200_OK)
def get_all_exercises(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    muscle_group: MuscleGroup | None = None,
    equipment: Equipment | None = None,
):
    statement = select(Exercise)
    if muscle_group is not None:
        statement = statement.where(Exercise.primary_muscle == muscle_group)
    if equipment is not None:
        statement = statement.where(Exercise.equipment == equipment)

    return db.scalars(statement).all()
