from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.models import Exercise, RoutineExercise, Set, WorkoutSession
from app.models.enums import Equipment, ExerciseType, MuscleGroup


@pytest.fixture
def routine_plan(session_factory):
    with session_factory() as db:
        exercise = Exercise(
            name="Push-up",
            exercise_type=ExerciseType.STRENGTH,
            primary_muscle=MuscleGroup.CHEST,
            equipment=Equipment.NONE,
        )
        db.add(exercise)
        db.commit()
        exercise_id = str(exercise.id)
    return {
        "name": "Push day",
        "routine_exercises": [
            {"exercise_id": exercise_id, "order": 2, "sets": [{"order": 1}]},
            {
                "exercise_id": exercise_id,
                "order": 1,
                "sets": [{"order": 2}, {"order": 1, "reps": 10}],
            },
        ],
    }


def test_routine_access_and_lifecycle(
    authenticated_client, registered_user, routine_plan, session_factory
):
    owner = authenticated_client
    owner_id = registered_user["id"]
    listing_url = f"/routines/user/{owner_id}"
    response = owner.post("/routines/", json=routine_plan)
    assert response.status_code == 201
    routine = response.json()
    assert routine["user_id"] == owner_id
    first_exercise, second_exercise = routine["routine_exercises"]
    first_set, second_set = first_exercise["sets"]
    assert [first_exercise["order"], second_exercise["order"]] == [1, 2]
    assert [first_set["order"], second_set["order"]] == [1, 2]
    assert first_set["reps"] == 10
    routine_url = f"/routines/{routine['id']}"
    update = {"name": "Updated push day"}

    with TestClient(owner.app, base_url="https://testserver") as visitor:
        assert visitor.get(routine_url).json() == routine
        assert visitor.get(listing_url).json() == [routine]
        assert visitor.post("/routines/", json=routine_plan).status_code == 401
        assert visitor.patch(routine_url, json=update).status_code == 401
        assert visitor.delete(routine_url).status_code == 401

        other_user = visitor.post(
            "/auth/register",
            json={
                "username": "other",
                "email": "other@example.com",
                "password": "another test password",
            },
        )
        assert other_user.status_code == 201
        other_id = other_user.json()["id"]
        assert visitor.get(f"/routines/user/{other_id}").json() == []
        assert (
            visitor.post(
                "/auth/login",
                json={"identifier": "other", "password": "another test password"},
            ).status_code
            == 200
        )
        assert visitor.patch(routine_url, json=update).status_code == 403
        assert visitor.delete(routine_url).status_code == 403
        assert visitor.get(routine_url).json() == routine

    assert owner.patch(routine_url, json={"user_id": other_id}).status_code == 422
    response = owner.patch(routine_url, json=update)
    assert response.status_code == 200
    assert response.json() == {**routine, **update}
    assert owner.get(routine_url).json() == response.json()

    with session_factory() as db:
        workout = WorkoutSession(user_id=UUID(other_id), routine_id=UUID(routine["id"]))
        db.add(workout)
        db.commit()
        workout_id = workout.id

    response = owner.delete(routine_url)
    assert response.status_code == 204
    assert response.content == b""
    assert owner.get(routine_url).status_code == 404
    assert owner.patch(routine_url, json=update).status_code == 404
    assert owner.delete(routine_url).status_code == 404
    assert owner.get(listing_url).json() == []

    with session_factory() as db:
        assert db.get(RoutineExercise, UUID(first_exercise["id"])) is None
        assert db.get(Set, UUID(first_set["id"])) is None
        assert db.get(WorkoutSession, workout_id).routine_id is None


def test_create_routine_rejects_unknown_exercises(
    authenticated_client, registered_user, routine_plan
):
    routine_plan["routine_exercises"][0]["exercise_id"] = str(uuid4())
    response = authenticated_client.post("/routines/", json=routine_plan)

    assert response.status_code == 422
    assert (
        authenticated_client.get(f"/routines/user/{registered_user['id']}").json() == []
    )
