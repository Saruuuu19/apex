import pytest

from app.models import Exercise
from app.models.enums import Equipment, ExerciseType, MuscleGroup


@pytest.fixture
def exercise_catalog(session_factory):
    with session_factory() as db:
        db.add_all(
            [
                Exercise(
                    name="Dumbbell press",
                    exercise_type=ExerciseType.STRENGTH,
                    primary_muscle=MuscleGroup.CHEST,
                    secondary_muscles=[MuscleGroup.TRICEPS],
                    equipment=Equipment.DUMBBELL,
                ),
                Exercise(
                    name="Push-up",
                    exercise_type=ExerciseType.STRENGTH,
                    primary_muscle=MuscleGroup.CHEST,
                    equipment=Equipment.NONE,
                ),
                Exercise(
                    name="Dumbbell row",
                    exercise_type=ExerciseType.STRENGTH,
                    primary_muscle=MuscleGroup.LATS,
                    equipment=Equipment.DUMBBELL,
                ),
                Exercise(
                    name="Cable lateral raise",
                    exercise_type=ExerciseType.STRENGTH,
                    primary_muscle=MuscleGroup.SIDE_DELTS,
                    equipment=Equipment.CABLE,
                ),
            ]
        )
        db.commit()


def test_list_exercises_returns_catalog(authenticated_client, exercise_catalog):
    response = authenticated_client.get("/exercises/")

    assert response.status_code == 200
    exercises = {exercise["name"]: exercise for exercise in response.json()}
    assert exercises.keys() == {
        "Dumbbell press",
        "Push-up",
        "Dumbbell row",
        "Cable lateral raise",
    }
    assert exercises["Dumbbell press"]["primary_muscle"] == "CHEST"
    assert exercises["Dumbbell press"]["secondary_muscles"] == ["TRICEPS"]
    assert exercises["Push-up"]["secondary_muscles"] == []
    assert exercises["Cable lateral raise"]["equipment"] == "CABLE"


@pytest.mark.parametrize(
    ("params", "names"),
    [
        ({"muscle_group": "CHEST"}, {"Dumbbell press", "Push-up"}),
        ({"equipment": "DUMBBELL"}, {"Dumbbell press", "Dumbbell row"}),
        ({"equipment": "CABLE"}, {"Cable lateral raise"}),
        ({"equipment": "NONE"}, {"Push-up"}),
        ({"muscle_group": "CHEST", "equipment": "DUMBBELL"}, {"Dumbbell press"}),
        ({"muscle_group": "TRICEPS"}, set()),
    ],
    ids=[
        "muscle",
        "dumbbell",
        "cable",
        "no-equipment",
        "combined",
        "no-primary-muscle-match",
    ],
)
def test_list_exercises_filters_catalog(
    authenticated_client, exercise_catalog, params, names
):
    response = authenticated_client.get("/exercises/", params=params)

    assert response.status_code == 200
    assert {exercise["name"] for exercise in response.json()} == names


@pytest.mark.parametrize(
    ("field", "value"), [("muscle_group", "chest"), ("equipment", "invalid")]
)
def test_list_exercises_rejects_invalid_filters(authenticated_client, field, value):
    response = authenticated_client.get("/exercises/", params={field: value})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", field]


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_authenticated_users_cannot_write_to_catalog(authenticated_client, method):
    response = authenticated_client.request(method, "/exercises/")

    assert response.status_code == 405
