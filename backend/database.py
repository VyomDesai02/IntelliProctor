from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Database URL for SQLite. It creates 'proctoring.db' in the backend folder.
# Since uvicorn runs from the 'backend' folder, the DB file will reside there.
DATABASE_URL = "sqlite:///./proctoring.db"

# Create the SQLAlchemy engine.
# connect_args={"check_same_thread": False} is required for SQLite in multithreaded environments like FastAPI.
engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

# Create a session factory to generate database sessions for each request.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create a declarative base class that our models will inherit from.
Base = declarative_base()

# FastAPI Dependency helper to yield a database session.
# This yields a session to the route and closes it when the request is finished.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
