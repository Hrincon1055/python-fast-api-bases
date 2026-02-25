# from dotenv import load_dotenv
from fastapi import FastAPI

from app.api.posts.router import router as posts_router
from app.core.db import Base, engine

# load_dotenv()


def create_app() -> FastAPI:
    app = FastAPI(title="Blog API", version="1.0.0")
    Base.metadata.create_all(bind=engine)
    app.include_router(posts_router)
    return app


app = create_app()
