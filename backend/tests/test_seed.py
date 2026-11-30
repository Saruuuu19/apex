import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError

from app.models import Exercise
from app.models.enums import Equipment, ExerciseType, MuscleGroup
from app.schemas.exercise import ExerciseResponse
from app.schemas.sets import WorkoutSetResponse
from app.seed import EXERCISE_CATALOG, seed_exercises


@pytest.fixture
def seeded_catalog(session_factory):
    with session_factory.begin() as db:
        seed_exercises(db)


def test_seed_exercises_inserts_catalog_and_preserves_ids(session_factory):
    identity_query = select(Exercise.name, Exercise.id).order_by(Exercise.name)
    with session_factory.begin() as db:
        assert db.scalars(select(Exercise)).first() is None
        seed_exercises(db)

    with session_factory.begin() as db:
        exercises = db.scalars(select(Exercise)).all()
        assert len(exercises) == len(EXERCISE_CATALOG)
        assert {exercise.name for exercise in exercises} == EXERCISE_CATALOG.keys()
        for exercise in exercises:
            primary, equipment, secondary = EXERCISE_CATALOG[exercise.name]
            assert exercise.exercise_type is ExerciseType.STRENGTH
            assert exercise.primary_muscle is primary
            assert exercise.equipment is equipment
            assert exercise.secondary_muscles == (
                [muscle.value for muscle in secondary] or None
            )
            if secondary:
                assert all(type(muscle) is str for muscle in exercise.secondary_muscles)
            assert exercise.media_url is None
        first_rows = db.execute(identity_query).all()
        seed_exercises(db)

    with session_factory() as db:
        assert db.execute(identity_query).all() == first_rows


def test_seed_exercises_updates_all_exact_matches_and_inserts_missing(session_factory):
    media_url = "https://example.com/face-pull"
    with session_factory.begin() as db:
        exercises = [
            Exercise(
                name=name,
                exercise_type=ExerciseType.CARDIO,
                primary_muscle=MuscleGroup.QUADS,
                equipment=Equipment.NONE,
                secondary_muscles=["CALVES"],
                media_url=media_url,
            )
            for name in ("Face Pull", "Face Pull", "face pull")
        ]
        db.add_all(exercises)
        db.flush()
        first_id, second_id, unrelated_id = (exercise.id for exercise in exercises)

    with session_factory.begin() as db:
        seed_exercises(db)

    with session_factory() as db:
        exercises = db.scalars(select(Exercise)).all()
        assert len(exercises) == len(EXERCISE_CATALOG) + 2
        assert {exercise.name for exercise in exercises} == EXERCISE_CATALOG.keys() | {
            "face pull"
        }
        matches = [exercise for exercise in exercises if exercise.name == "Face Pull"]
        assert {exercise.id for exercise in matches} == {first_id, second_id}
        primary, equipment, secondary = EXERCISE_CATALOG["Face Pull"]
        for exercise in matches:
            assert exercise.exercise_type is ExerciseType.STRENGTH
            assert exercise.primary_muscle is primary
            assert exercise.equipment is equipment
            assert exercise.secondary_muscles == list(secondary)
            assert exercise.media_url == media_url

        unrelated = db.get(Exercise, unrelated_id)
        assert unrelated.name == "face pull"
        assert unrelated.exercise_type is ExerciseType.CARDIO
        assert unrelated.primary_muscle is MuscleGroup.QUADS
        assert unrelated.equipment is Equipment.NONE
        assert unrelated.secondary_muscles == ["CALVES"]
        assert unrelated.media_url == media_url


def test_seed_exercises_keeps_old_row_when_catalog_entry_is_renamed(
    session_factory, seeded_catalog, monkeypatch
):
    old_name = "Face Pull"
    new_name = "Face Pull (renamed)"
    old_row_query = select(Exercise.__table__).where(Exercise.name == old_name)
    with session_factory() as db:
        old_row = db.execute(old_row_query).one()

    monkeypatch.setitem(EXERCISE_CATALOG, new_name, EXERCISE_CATALOG[old_name])
    monkeypatch.delitem(EXERCISE_CATALOG, old_name)
    with session_factory.begin() as db:
        seed_exercises(db)

    with session_factory() as db:
        assert db.execute(old_row_query).one() == old_row
        new_id = db.scalars(select(Exercise.id).where(Exercise.name == new_name)).one()
        assert new_id != old_row.id


def test_seed_exercises_leaves_commit_and_rollback_to_caller(session_factory):
    names_query = select(Exercise.name)
    with session_factory() as db:
        seed_exercises(db)
        assert set(db.scalars(names_query)) == EXERCISE_CATALOG.keys()
        db.rollback()

    with session_factory.begin() as db:
        assert db.scalars(names_query).all() == []
        seed_exercises(db)

    with session_factory() as db:
        assert set(db.scalars(names_query)) == EXERCISE_CATALOG.keys()


def test_seed_exercises_can_be_rolled_back_after_insert_failure(
    session_factory, seeded_catalog, monkeypatch
):
    rows_query = select(Exercise.__table__).order_by(Exercise.id)
    with session_factory() as db:
        original_rows = db.execute(rows_query).all()

    monkeypatch.setitem(
        EXERCISE_CATALOG, "Valid new exercise", EXERCISE_CATALOG["Face Pull"]
    )
    monkeypatch.setitem(
        EXERCISE_CATALOG, "Invalid new exercise", (MuscleGroup.CHEST, None, ())
    )
    with session_factory() as db:
        exercise = db.scalars(
            select(Exercise).where(Exercise.name == "Face Pull")
        ).one()
        exercise.media_url = "https://example.com/uncommitted"
        with pytest.raises(IntegrityError, match="equipment"):
            seed_exercises(db)
        db.rollback()

    with session_factory() as db:
        assert db.execute(rows_query).all() == original_rows


def test_seeded_catalog_is_serialized_and_filtered(
    authenticated_client, session_factory, seeded_catalog
):
    with session_factory() as db:
        expected = {
            exercise.name: ExerciseResponse.model_validate(exercise).model_dump(
                mode="json"
            )
            for exercise in db.scalars(select(Exercise))
        }

    response = authenticated_client.get("/exercises/")
    assert response.status_code == 200
    exercises = response.json()
    assert len(exercises) == len(EXERCISE_CATALOG)
    assert {exercise["name"]: exercise for exercise in exercises} == expected
    for exercise in exercises:
        assert exercise["secondary_muscles"] == list(
            EXERCISE_CATALOG[exercise["name"]][2]
        )

    for params, names in (
        (
            {"equipment": "CABLE"},
            {
                name
                for name, (_, equipment, _) in EXERCISE_CATALOG.items()
                if equipment is Equipment.CABLE
            },
        ),
        (
            {"muscle_group": "CHEST"},
            {
                name
                for name, (primary, _, _) in EXERCISE_CATALOG.items()
                if primary is MuscleGroup.CHEST
            },
        ),
    ):
        response = authenticated_client.get("/exercises/", params=params)
        assert response.status_code == 200
        assert len(response.json()) == len(names)
        assert {exercise["name"] for exercise in response.json()} == names


def test_routine_can_start_workout_with_seeded_exercises_after_reseed(
    authenticated_client, session_factory, seeded_catalog
):
    client = authenticated_client
    with session_factory() as db:
        exercise_ids = [
            str(exercise_id)
            for exercise_id in db.scalars(
                select(Exercise.id)
                .where(Exercise.name.in_(("Face Pull", "Barbell Bench Press")))
                .order_by(Exercise.name)
            )
        ]
    assert len(exercise_ids) == 2

    response = client.post(
        "/routines/",
        json={
            "name": "Seeded routine",
            "routine_exercises": [
                {
                    "exercise_id": exercise_id,
                    "order": order,
                    "sets": [{"order": 1, "reps": 10}],
                }
                for order, exercise_id in enumerate(exercise_ids, start=1)
            ],
        },
    )
    assert response.status_code == 201
    routine = response.json()
    routine_id = routine["id"]

    with session_factory.begin() as db:
        seed_exercises(db)

    response = client.get(f"/routines/{routine_id}")
    assert response.status_code == 200
    assert response.json() == routine
    response = client.post(f"/workout-sessions/from-routine/{routine_id}")
    assert response.status_code == 201
    workout = response.json()
    exercises = workout["workout_exercises"]
    assert [exercise["exercise_id"] for exercise in exercises] == exercise_ids
    exercise = exercises[0]
    workout_set = exercise["sets"][0]
    assert workout_set["reps"] == 10
    assert workout_set["completed"] is False
    workout_url = f"/workout-sessions/{workout['id']}"
    response = client.patch(
        f"{workout_url}/exercises/{exercise['id']}/sets/{workout_set['id']}",
        json={"reps": 8, "weight": "22.5", "completed": True},
    )
    assert response.status_code == 200
    saved_set = WorkoutSetResponse.model_validate(response.json())
    assert str(saved_set.id) == workout_set["id"]
    assert saved_set.reps == 8
    assert saved_set.weight == Decimal("22.5")
    assert saved_set.completed is True
    response = client.get(workout_url)
    assert response.status_code == 200
    persisted_set = response.json()["workout_exercises"][0]["sets"][0]
    assert WorkoutSetResponse.model_validate(persisted_set) == saved_set


def test_catalog_names_are_clean_and_unique():
    names = EXERCISE_CATALOG.keys()
    assert len({name.casefold() for name in names}) == len(names)
    for name in names:
        assert 1 <= len(name) <= 100, repr(name)
        assert name == " ".join(name.split()), repr(name)


def test_catalog_equipment_and_muscles_are_consistent():
    for name, (primary, equipment, secondary) in EXERCISE_CATALOG.items():
        assert isinstance(primary, MuscleGroup), name
        assert isinstance(equipment, Equipment), name
        assert all(isinstance(muscle, MuscleGroup) for muscle in secondary), name

        prefix = name.split(" ", 1)[0].upper()
        if prefix in {"DUMBBELL", "BARBELL", "CABLE", "MACHINE"}:
            assert equipment is Equipment[prefix], name

        assert len(secondary) <= 3, name
        assert len(set(secondary)) == len(secondary), name
        assert primary not in secondary, name


def test_exercise_enums_fit_migrated_columns(tmp_path):
    url = URL.create("sqlite", database=str(tmp_path / "apex.db"))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "DATABASE_URL": str(url)},
        check=True,
    )

    engine = create_engine(url)
    with engine.connect() as db:
        columns = {
            column["name"]: column["type"]
            for column in inspect(db).get_columns("exercises")
        }
    engine.dispose()

    for name in ("primary_muscle", "equipment"):
        labels = Exercise.__table__.c[name].type.enums
        assert max(map(len, labels)) <= columns[name].length, (
            f"Migration required for exercises.{name}"
        )
