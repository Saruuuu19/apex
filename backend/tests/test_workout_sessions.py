from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.models import Exercise, Set, WorkoutExercise, WorkoutSession
from app.models.enums import Equipment, ExerciseType, MuscleGroup

WORKOUTS = "/workout-sessions"


@pytest.fixture
def exercise_ids(session_factory):
    with session_factory() as db:
        exercises = [
            Exercise(
                name=name,
                exercise_type=ExerciseType.STRENGTH,
                primary_muscle=MuscleGroup.CHEST,
                equipment=Equipment.NONE,
            )
            for name in ("Push-up", "Incline push-up")
        ]
        db.add_all(exercises)
        db.commit()
        return [str(exercise.id) for exercise in exercises]


def start_workout(client):
    response = client.post(f"{WORKOUTS}/")
    assert response.status_code == 201
    return response.json()


def add_exercise(client, workout_url, exercise_id, *, order=1, sets=()):
    response = client.post(
        f"{workout_url}/exercises",
        json={"exercise_id": exercise_id, "order": order, "sets": list(sets)},
    )
    assert response.status_code == 201
    return response.json()


def test_blank_workout_can_be_resumed_completed_and_deleted(
    authenticated_client,
    registered_user,
    exercise_ids,
    postgres_connection,
    session_factory,
):
    client = authenticated_client
    postgres_connection.exec_driver_sql("SET LOCAL TIME ZONE 'America/Los_Angeles'")
    active_url = f"{WORKOUTS}/active"
    active = client.get(active_url)
    assert active.status_code == 200
    assert active.headers["Cache-Control"] == "no-store"
    assert active.json() is None
    before_start = datetime.now(UTC)
    workout = start_workout(client)
    started_at = datetime.fromisoformat(workout["started_at"])
    assert started_at.tzinfo == UTC
    assert before_start <= started_at <= datetime.now(UTC)
    workout_url = f"{WORKOUTS}/{workout['id']}"
    assert workout["user_id"] == registered_user["id"]
    assert workout["routine_id"] is None
    assert workout["workout_exercises"] == []
    assert client.get(active_url).json() == workout
    conflict = client.post(f"{WORKOUTS}/")
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["session_id"] == workout["id"]
    assert client.post(f"{workout_url}/complete").status_code == 409

    with TestClient(client.app, base_url="https://testserver") as reopened:
        reopened.cookies.update(client.cookies)
        assert reopened.get(active_url).json() == workout

    exercise = add_exercise(client, workout_url, exercise_ids[0])
    exercise_url = f"{workout_url}/exercises/{exercise['id']}"
    assert client.post(f"{workout_url}/complete").status_code == 409
    added = client.post(f"{exercise_url}/sets", json={"order": 1})
    assert added.status_code == 201
    workout_set = added.json()
    set_url = f"{exercise_url}/sets/{workout_set['id']}"
    assert workout_set["completed"] is False
    assert client.post(f"{workout_url}/complete").status_code == 409
    assert client.patch(set_url, json={"completed": True}).status_code == 422
    assert client.get(active_url).json()["workout_exercises"][0]["sets"] == [
        workout_set
    ]
    assert (
        client.patch(
            set_url, json={"reps": 10, "weight": 0, "completed": True}
        ).status_code
        == 200
    )

    before_completion = datetime.now(UTC)
    result = client.post(f"{workout_url}/complete")
    assert result.status_code == 200
    completed = result.json()
    completed_at = datetime.fromisoformat(completed["completed_at"])
    assert completed_at.tzinfo == UTC
    assert before_completion <= completed_at <= datetime.now(UTC)
    assert client.post(f"{workout_url}/complete").json() == completed
    assert client.get(workout_url).json() == completed
    assert client.get(active_url).json() is None
    assert client.patch(set_url, json={"reps": 11}).status_code == 409
    assert client.delete(exercise_url).status_code == 409

    new_workout = start_workout(client)
    history = client.get(f"{WORKOUTS}/").json()
    assert [item["id"] for item in history] == [new_workout["id"], workout["id"]]
    assert "workout_exercises" not in history[1]
    assert client.delete(workout_url).status_code == 204
    assert client.get(workout_url).status_code == 404
    assert client.get(active_url).json() == new_workout

    with session_factory() as db:
        assert db.get(WorkoutExercise, UUID(exercise["id"])) is None
        assert db.get(Set, UUID(workout_set["id"])) is None


def test_start_from_routine_copies_every_set_without_changing_the_plan(
    authenticated_client, exercise_ids
):
    client = authenticated_client
    plan = {
        "name": "Push day",
        "routine_exercises": [
            {
                "exercise_id": exercise_ids[0],
                "order": 1,
                "sets": [
                    {"order": order, "reps": 10, "weight": "25", "rpe": "8"}
                    for order in range(0, 62, 2)
                ],
            }
        ],
    }
    response = client.post("/routines/", json=plan)
    assert response.status_code == 201
    routine_id = response.json()["id"]
    routine_url = f"/routines/{routine_id}"
    routine = client.get(routine_url).json()
    start_url = f"{WORKOUTS}/from-routine/{routine_id}"
    response = client.post(start_url)
    assert response.status_code == 201
    workout = response.json()
    assert workout["routine_name"] == routine["name"]
    assert workout["routine_id"] == routine["id"]
    assert client.get(f"{WORKOUTS}/active").json() == workout
    exercise = workout["workout_exercises"][0]
    assert exercise["exercise_id"] == exercise_ids[0]
    assert [item["order"] for item in exercise["sets"]] == list(range(0, 62, 2))
    assert not any(workout_set["completed"] for workout_set in exercise["sets"])
    workout_set = exercise["sets"][0]
    assert workout_set["id"] != routine["routine_exercises"][0]["sets"][0]["id"]
    assert workout_set["reps"] == 10
    assert Decimal(workout_set["weight"]) == 25
    assert Decimal(workout_set["rpe"]) == 8
    conflict = client.post(start_url)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["session_id"] == workout["id"]

    set_url = f"{WORKOUTS}/{workout['id']}/exercises/{exercise['id']}/sets/{workout_set['id']}"
    response = client.patch(
        set_url, json={"reps": 8, "weight": "22.5", "completed": True}
    )
    assert response.status_code == 200
    assert response.json()["reps"] == 8
    assert response.json()["completed"] is True
    assert client.get(routine_url).json() == routine
    assert client.delete(f"{WORKOUTS}/{workout['id']}").status_code == 204
    assert client.get(f"{WORKOUTS}/active").json() is None


def test_workout_edits_validate_catalog_values_and_nested_ownership(
    authenticated_client, exercise_ids
):
    client = authenticated_client
    workout = start_workout(client)
    workout_url = f"{WORKOUTS}/{workout['id']}"
    exercises_url = f"{workout_url}/exercises"
    unknown_id = str(uuid4())
    assert (
        client.post(
            exercises_url, json={"exercise_id": unknown_id, "order": 1}
        ).status_code
        == 422
    )

    exercise = add_exercise(
        client,
        workout_url,
        exercise_ids[0],
        sets=[{"order": 1, "reps": 10, "weight": 25}],
    )
    exercise_url = f"{exercises_url}/{exercise['id']}"
    set_id = exercise["sets"][0]["id"]
    set_url = f"{exercise_url}/sets/{set_id}"
    assert (
        client.post(
            exercises_url, json={"exercise_id": exercise_ids[1], "order": 1}
        ).status_code
        == 409
    )
    assert client.post(f"{exercise_url}/sets", json={"order": 1}).status_code == 409
    for changes in ({"weight": -1}, {"reps": 0}, {"rpe": 11}):
        assert client.patch(set_url, json=changes).status_code == 422
    assert (
        client.patch(exercise_url, json={"exercise_id": unknown_id}).status_code == 422
    )
    replaced = client.patch(exercise_url, json={"exercise_id": exercise_ids[1]})
    assert replaced.status_code == 200
    assert replaced.json()["exercise_id"] == exercise_ids[1]
    assert replaced.json()["sets"][0]["reps"] is None
    assert replaced.json()["sets"][0]["weight"] is None
    assert client.patch(set_url, json={"reps": 8, "completed": True}).status_code == 200
    assert (
        client.patch(exercise_url, json={"exercise_id": exercise_ids[0]}).status_code
        == 409
    )
    other_exercise = add_exercise(client, workout_url, exercise_ids[0], order=2)
    wrong_set_url = f"{exercises_url}/{other_exercise['id']}/sets/{set_id}"
    assert client.delete(wrong_set_url).status_code == 404

    assert client.delete(set_url).status_code == 204
    assert client.patch(set_url, json={"reps": 8}).status_code == 404
    assert client.delete(exercise_url).status_code == 204
    assert (
        client.patch(exercise_url, json={"exercise_id": exercise_ids[0]}).status_code
        == 404
    )


def test_workouts_are_private_and_each_user_can_have_an_active_session(
    authenticated_client, exercise_ids
):
    owner = authenticated_client
    workout = start_workout(owner)
    workout_url = f"{WORKOUTS}/{workout['id']}"
    exercise = add_exercise(owner, workout_url, exercise_ids[0], sets=[{"order": 1}])
    exercise_url = f"{workout_url}/exercises/{exercise['id']}"
    set_url = f"{exercise_url}/sets/{exercise['sets'][0]['id']}"

    with TestClient(owner.app, base_url="https://testserver") as visitor:
        assert visitor.get(f"{WORKOUTS}/active").status_code == 401
        assert visitor.get(workout_url).status_code == 401
        credentials = {
            "username": "other",
            "email": "other@example.com",
            "password": "another test password",
        }
        assert visitor.post("/auth/register", json=credentials).status_code == 201
        assert (
            visitor.post(
                "/auth/login",
                json={
                    "identifier": credentials["username"],
                    "password": credentials["password"],
                },
            ).status_code
            == 200
        )
        assert visitor.get(f"{WORKOUTS}/active").json() is None
        assert visitor.get(f"{WORKOUTS}/").json() == []
        assert visitor.get(workout_url).status_code == 404
        assert visitor.post(f"{workout_url}/complete").status_code == 404
        assert visitor.delete(workout_url).status_code == 404
        assert visitor.patch(set_url, json={"reps": 10}).status_code == 404
        assert visitor.delete(exercise_url).status_code == 404
        assert start_workout(visitor)["id"] != workout["id"]


def test_database_rejects_a_second_active_workout(
    authenticated_client, registered_user, session_factory
):
    start_workout(authenticated_client)
    with session_factory() as db, pytest.raises(IntegrityError):
        db.add(WorkoutSession(user_id=UUID(registered_user["id"])))
        db.flush()


def test_completion_revalidates_saved_sets(
    authenticated_client, exercise_ids, session_factory
):
    client = authenticated_client
    workout = start_workout(client)
    workout_url = f"{WORKOUTS}/{workout['id']}"
    exercise = add_exercise(
        client, workout_url, exercise_ids[0], sets=[{"order": 1, "reps": 8}]
    )
    set_id = exercise["sets"][0]["id"]
    with session_factory() as db:
        saved_set = db.get(Set, UUID(set_id))
        saved_set.reps = -1
        saved_set.completed = True
        db.commit()

    response = client.post(f"{workout_url}/complete")
    assert response.status_code == 409
    assert set_id in response.json()["detail"]
    assert client.get(f"{WORKOUTS}/active").json()["id"] == workout["id"]
