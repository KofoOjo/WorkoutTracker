from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine
from .models import Exercise

SEED_EXERCISES = [
    {
        "name": "Bench Press",
        "description": "Press a weighted barbell from chest level until arms are extended.",
        "category": "strength",
        "muscle_group": "chest",
    },
    {
        "name": "Deadlift",
        "description": "Lift a loaded barbell from the floor to hip level and lower it back.",
        "category": "strength",
        "muscle_group": "back",
    },
    {
        "name": "Squat",
        "description": "Lower hips from standing to seated position and stand back up.",
        "category": "strength",
        "muscle_group": "legs",
    },
    {
        "name": "Running",
        "description": "Continuous cardiovascular exercise done at steady pace.",
        "category": "cardio",
        "muscle_group": "legs",
    },
    {
        "name": "Hamstring Stretch",
        "description": "Flexibility move to improve posterior chain mobility.",
        "category": "flexibility",
        "muscle_group": "legs",
    },
]


def seed(db: Session | None = None) -> int:
    Base.metadata.create_all(bind=engine)
    managed_session = db is None
    db = db or SessionLocal()
    inserted = 0
    try:
        existing = {name for (name,) in db.execute(select(Exercise.name)).all()}
        for exercise in SEED_EXERCISES:
            if exercise["name"] in existing:
                continue
            db.add(Exercise(**exercise))
            inserted += 1
        db.commit()
    finally:
        if managed_session:
            db.close()
    return inserted


if __name__ == "__main__":
    created = seed()
    print(f"Seeded {created} exercise(s).")
