from sqlalchemy import false, select, text, update
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Exercise
from app.models.enums import Equipment, ExerciseType, MuscleGroup

EXERCISE_CATALOG: dict[str, tuple[MuscleGroup, Equipment, tuple[MuscleGroup, ...]]] = {
    "Barbell Bench Press": (
        MuscleGroup.CHEST,
        Equipment.BARBELL,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),
    "Dumbbell Bench Press": (
        MuscleGroup.CHEST,
        Equipment.DUMBBELL,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),
    "Chest Press": (
        MuscleGroup.CHEST,
        Equipment.MACHINE,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),
    "Barbell Incline Bench Press": (
        MuscleGroup.CHEST,
        Equipment.BARBELL,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),
    "Dumbbell Incline Bench Press": (
        MuscleGroup.CHEST,
        Equipment.DUMBBELL,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),
    "Incline Chest Press": (
        MuscleGroup.CHEST,
        Equipment.MACHINE,
        (MuscleGroup.FRONT_DELTS, MuscleGroup.TRICEPS),
    ),

    "Dumbbell Bicep Curl": (
        MuscleGroup.BICEPS,
        Equipment.DUMBBELL,
        (MuscleGroup.FOREARMS,),
    ),
    "Machine Bicep Curl": (
        MuscleGroup.BICEPS,
        Equipment.MACHINE,
        (MuscleGroup.FOREARMS,),
    ),
    "Barbell Preacher Curl": (MuscleGroup.BICEPS, Equipment.BARBELL, ()),
    "Dumbbell Preacher Curl": (
        MuscleGroup.BICEPS,
        Equipment.DUMBBELL,
        (MuscleGroup.FOREARMS,),
    ),
    "Hammer Curl": (MuscleGroup.BICEPS, Equipment.DUMBBELL, (MuscleGroup.FOREARMS,)),
    "Reverse Curl": (MuscleGroup.FOREARMS, Equipment.CABLE, (MuscleGroup.BICEPS,)),

    "Calf Extension": (MuscleGroup.CALVES, Equipment.MACHINE, ()),
    "Seated Calf Raise": (MuscleGroup.CALVES, Equipment.MACHINE, ()),
    "Standing Calf Raise": (MuscleGroup.CALVES, Equipment.MACHINE, ()),

    "Chest Fly": (MuscleGroup.CHEST, Equipment.MACHINE, (MuscleGroup.FRONT_DELTS,)),
    "Pec Deck Fly": (MuscleGroup.CHEST, Equipment.MACHINE, (MuscleGroup.FRONT_DELTS,)),

    "Romanian Deadlift": (
        MuscleGroup.GLUTES,
        Equipment.DUMBBELL,
        (MuscleGroup.HAMSTRINGS, MuscleGroup.LOWER_BACK),
    ),
    "Barbell Straight Leg Deadlift": (
        MuscleGroup.HAMSTRINGS,
        Equipment.BARBELL,
        (MuscleGroup.LOWER_BACK,),
    ),
    "Machine Straight Leg Deadlift": (
        MuscleGroup.HAMSTRINGS,
        Equipment.MACHINE,
        (MuscleGroup.GLUTES, MuscleGroup.LOWER_BACK),
    ),

    "Barbell Hip Thrust": (
        MuscleGroup.GLUTES,
        Equipment.BARBELL,
        (MuscleGroup.HAMSTRINGS, MuscleGroup.QUADS),
    ),
    "Machine Hip Thrust": (
        MuscleGroup.GLUTES,
        Equipment.MACHINE,
        (MuscleGroup.HAMSTRINGS, MuscleGroup.QUADS),
    ),
    "Smith Hip Thrust": (
        MuscleGroup.GLUTES,
        Equipment.MACHINE,
        (MuscleGroup.HAMSTRINGS, MuscleGroup.QUADS),
    ),

    "Cable Lateral Raise": (MuscleGroup.SIDE_DELTS, Equipment.CABLE, ()),
    "Single Arm Lateral Raise": (MuscleGroup.SIDE_DELTS, Equipment.CABLE, ()),
    "Dumbbell Lateral Raise": (MuscleGroup.SIDE_DELTS, Equipment.DUMBBELL, ()),

    "Seated Leg Curl": (
        MuscleGroup.HAMSTRINGS,
        Equipment.MACHINE,
        (MuscleGroup.CALVES,),
    ),
    "Lying Leg Curl": (
        MuscleGroup.HAMSTRINGS,
        Equipment.MACHINE,
        (MuscleGroup.CALVES,),
    ),

    "Leg Press": (
        MuscleGroup.QUADS,
        Equipment.MACHINE,
        (MuscleGroup.GLUTES, MuscleGroup.ADDUCTORS),
    ),
    "Leg Press Horizontal": (
        MuscleGroup.QUADS,
        Equipment.MACHINE,
        (MuscleGroup.GLUTES, MuscleGroup.HAMSTRINGS),
    ),

    "Rear Delt Reverse Fly": (MuscleGroup.REAR_DELTS, Equipment.MACHINE, ()),
    "Reverse Fly Single Arm": (MuscleGroup.REAR_DELTS, Equipment.CABLE, ()),

    "Chest Supported Row": (
        MuscleGroup.UPPER_BACK,
        Equipment.MACHINE,
        (MuscleGroup.LATS, MuscleGroup.BICEPS, MuscleGroup.REAR_DELTS),
    ),
    "Seated Row - V Grip": (
        MuscleGroup.UPPER_BACK,
        Equipment.CABLE,
        (MuscleGroup.LATS, MuscleGroup.BICEPS, MuscleGroup.REAR_DELTS),
    ),

    "Shoulder Press": (
        MuscleGroup.FRONT_DELTS,
        Equipment.DUMBBELL,
        (MuscleGroup.SIDE_DELTS, MuscleGroup.TRICEPS),
    ),
    "Seated Shoulder Press": (
        MuscleGroup.FRONT_DELTS,
        Equipment.MACHINE,
        (MuscleGroup.TRICEPS, MuscleGroup.SIDE_DELTS),
    ),
    "Plate-Loaded Shoulder Press": (
        MuscleGroup.FRONT_DELTS,
        Equipment.MACHINE,
        (MuscleGroup.SIDE_DELTS, MuscleGroup.TRICEPS),
    ),

    "Barbell Squat": (
        MuscleGroup.QUADS,
        Equipment.BARBELL,
        (MuscleGroup.GLUTES, MuscleGroup.ADDUCTORS),
    ),
    "Hack Squat": (MuscleGroup.QUADS, Equipment.MACHINE, (MuscleGroup.GLUTES,)),

    "Tricep Extension": (MuscleGroup.TRICEPS, Equipment.CABLE, ()),
    "Single Arm Tricep Extension": (MuscleGroup.TRICEPS, Equipment.CABLE, ()),
    "Overhead Triceps Extension": (MuscleGroup.TRICEPS, Equipment.CABLE, ()),

    "Machine Crunch": (MuscleGroup.ABS, Equipment.MACHINE, ()),
    "Cable Crunch": (MuscleGroup.ABS, Equipment.CABLE, ()),

    "Machine Hip Abduction": (
        MuscleGroup.ABDUCTORS,
        Equipment.MACHINE,
        (MuscleGroup.GLUTES,),
    ),
    "Cable Hip Abduction": (
        MuscleGroup.ABDUCTORS,
        Equipment.CABLE,
        (MuscleGroup.GLUTES,),
    ),

    "Machine Hip Adduction": (MuscleGroup.ADDUCTORS, Equipment.MACHINE, ()),
    "Cable Hip Adduction": (MuscleGroup.ABDUCTORS, Equipment.CABLE, ()),

    # Exercises without variants in the catalog.

    "Dead Bug": (MuscleGroup.ABS, Equipment.NONE, ()),
    "Face Pull": (MuscleGroup.REAR_DELTS, Equipment.CABLE, (MuscleGroup.UPPER_BACK,)),
    "JM Press": (
        MuscleGroup.TRICEPS,
        Equipment.BARBELL,
        (MuscleGroup.CHEST, MuscleGroup.FRONT_DELTS),
    ),
    "Lat Pulldown": (
        MuscleGroup.LATS,
        Equipment.CABLE,
        (MuscleGroup.BICEPS, MuscleGroup.UPPER_BACK),
    ),
    "Leg Extension": (MuscleGroup.QUADS, Equipment.MACHINE, ()),
    "Seated Dip": (MuscleGroup.TRICEPS, Equipment.MACHINE, (MuscleGroup.CHEST,)),
}


def seed_exercises(session: Session) -> None:
    """Upsert the exercise catalog in the caller's transaction."""
    # Names are not unique in the database, so serialize the lookup and inserts.
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("LOCK TABLE exercises IN SHARE ROW EXCLUSIVE MODE"))
    else:
        session.execute(
            update(Exercise)
            .where(false())
            .values(name=Exercise.name)
            .execution_options(synchronize_session=False)
        )
    session.flush()

    missing = EXERCISE_CATALOG.copy()
    for exercise in session.scalars(
        select(Exercise).where(Exercise.name.in_(EXERCISE_CATALOG))
    ):
        primary_muscle, equipment, secondary_muscles = EXERCISE_CATALOG[exercise.name]
        exercise.primary_muscle = primary_muscle
        exercise.equipment = equipment
        exercise.secondary_muscles = list(secondary_muscles) or None
        exercise.exercise_type = ExerciseType.STRENGTH
        missing.pop(exercise.name, None)

    for name, (primary_muscle, equipment, secondary_muscles) in missing.items():
        session.add(
            Exercise(
                name=name,
                exercise_type=ExerciseType.STRENGTH,
                primary_muscle=primary_muscle,
                secondary_muscles=list(secondary_muscles) or None,
                equipment=equipment,
                media_url=None,
            )
        )
    session.flush()


if __name__ == "__main__":
    with SessionLocal.begin() as session:
        seed_exercises(session)
