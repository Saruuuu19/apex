from fastapi import FastAPI

from app.routers import auth, exercise

app = FastAPI(title="Apex API")
app.include_router(auth.router)
app.include_router(exercise.router)
