from fastapi import FastAPI

from app.routers import auth, exercise, routine, workout_session

app = FastAPI(title="Apex API")
app.include_router(auth.router)
app.include_router(exercise.router)
app.include_router(routine.router)
app.include_router(workout_session.router)
