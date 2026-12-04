import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from routers import analyze

app = FastAPI()

# Tell FastAPI to accept requests from your frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the saved violation snapshots as static files
os.makedirs("snapshots", exist_ok=True)
app.mount("/snapshots", StaticFiles(directory="snapshots"), name="snapshots")

app.include_router(analyze.router, prefix="/api")

@app.get("/")
def root():
    return {"message": "IntelliProctor API is running!"}