import os
from datetime import datetime
from math import ceil
from typing import List, Literal, Optional, Union

from dotenv import load_dotenv
from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    joinedload,
    mapped_column,
    relationship,
    selectinload,
    sessionmaker,
)

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./blog.db")
print(f"Connecting to database at {DATABASE_URL}")

engine_kwargs = {}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, echo=True, future=True, **engine_kwargs)
SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=engine, class_=Session
)


class Base(DeclarativeBase):
    pass


class AuthorORM(Base):
    __tablename__ = "authors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True, index=True
    )
    posts: Mapped[List["PostORM"]] = relationship(back_populates="author")


class TagORM(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    posts: Mapped[List["PostORM"]] = relationship(
        secondary="post_tags", back_populates="tags", lazy="selectin"
    )


post_tags = Table(
    "post_tags",
    Base.metadata,
    Column("post_id", ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class PostORM(Base):
    __tablename__ = "posts"
    __table_args__ = (UniqueConstraint("title", name="uq_post_title"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    author_id: Mapped[Optional[int]] = mapped_column(ForeignKey("authors.id"))
    author: Mapped[Optional[AuthorORM]] = relationship(back_populates="posts")
    tags: Mapped[List["TagORM"]] = relationship(
        secondary=post_tags,
        back_populates="posts",
        lazy="selectin",
        passive_deletes=True,
    )


Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app = FastAPI(title="My API", version="1.0.0")

# BLOG_POST = [
#     {
#         "id": 1,
#         "title": "First Post",
#         "content": "This is the first blog post.",
#         "tags": [{"name": "python"}, {"name": "fastapi"}],
#     },
#     {
#         "id": 2,
#         "title": "Second Post",
#         "content": "This is the second blog post.",
#         "tags": [{"name": "python"}, {"name": "web"}],
#     },
#     {
#         "id": 3,
#         "title": "Third Post",
#         "content": "This is the third blog post.",
#         "tags": [{"name": "fastapi"}, {"name": "api"}],
#     },
# ]


class Tag(BaseModel):
    name: str = Field(  # noqa: F811
        ...,
        min_length=2,
        max_length=50,
        description="Name of the tag",
        example="python",
    )
    model_config = ConfigDict(from_attributes=True)


class Author(BaseModel):
    name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Name of the author",
        example="John Doe",
    )
    email: EmailStr = Field(
        ..., description="Email of the author", example="john.doe@example.com"
    )
    model_config = ConfigDict(from_attributes=True)


class PostBase(BaseModel):
    title: str
    content: str
    tags: Optional[List[Tag]] = Field(default_factory=list)
    author: Optional[Author] = None
    model_config = ConfigDict(from_attributes=True)


class PostCreate(BaseModel):
    title: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Title of the blog post, (min 3, max 100 characters)",
        example="My First Blog Post",
    )
    content: Optional[str] = Field(
        default="Contenido no disponible",
        min_length=10,
        description="Content of the blog post, (min 10 characters)",
        example="This is a new blog post.",
    )
    tags: List[Tag] = Field(default_factory=list)
    author: Optional[Author] = None

    @field_validator("title")
    @classmethod
    def not_allowed_title(cls, value: str) -> str:
        for forbidden_word in ["forbidden", "invalid", "banned"]:
            if forbidden_word in value.lower():
                raise ValueError("The title contains a forbidden word.")
        return value


class PostUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=100)
    content: Optional[str] = None


class PostPublic(PostBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class PostSumary(BaseModel):
    id: int
    title: str

    model_config = ConfigDict(from_attributes=True)


class PaginatedPosts(BaseModel):
    page: int
    per_page: int
    total: int
    total_pages: int
    has_prev: bool
    has_next: bool
    oreder_by: Literal["id", "title"]
    direction: Literal["asc", "desc"]
    search: Optional[str] = None
    items: List[PostPublic]


@app.get(
    "/posts",
    response_model=PaginatedPosts,
    response_description="List all blog posts",
    status_code=status.HTTP_200_OK,
)
def get_posts(
    text: Optional[str] = Query(
        default=None,
        deprecated=True,
        description="Search query for blog posts (deprecated, use 'search' instead)",
    ),
    query: Optional[str] = Query(
        default=None,
        description="Search query for blog posts",
        alias="search",
        min_length=3,
        max_length=50,
        # pattern=r"^[a-zA-Z0-9 ]+$",
    ),
    per_page: int = Query(
        10, ge=1, le=50, description="Maximum number of posts to return (1 - 50)"
    ),
    page: int = Query(
        1,
        ge=1,
        description="Page number to retrieve (starting from 1)",
    ),
    order_by: Literal["id", "title"] = Query("id", description="Order by field"),
    direction: Literal["asc", "desc"] = Query("asc", description="Order direction"),
    db: Session = Depends(get_db),
):
    results = select(PostORM)
    query = query or text
    if query:
        results = results.where(PostORM.title.ilike(f"%{query}%"))

    total = db.scalar(select(func.count()).select_from(results.subquery())) or 0

    total_pages = ceil(total / per_page) if total > 0 else 0

    current_page = 1 if total_pages == 0 else min(page, total_pages)

    if order_by == "id":
        order_col = PostORM.id
    else:
        order_col = PostORM.title

    results = results.order_by(
        order_col.asc() if direction == "asc" else order_col.desc()
    )
    # results = sorted(
    #     results,
    #     key=lambda post: post[order_by],
    #     reverse=(direction == "desc"),
    # )
    if total_pages == 0:
        items: List[PostORM] = []
    else:
        start = (current_page - 1) * per_page
        items = db.execute(results.limit(per_page).offset(start)).scalars().all()

    has_prev = current_page > 1
    has_next = current_page < total_pages if total_pages > 0 else False

    return PaginatedPosts(
        page=current_page,
        per_page=per_page,
        total=total,
        total_pages=total_pages,
        has_prev=has_prev,
        has_next=has_next,
        oreder_by=order_by,
        direction=direction,
        search=query,
        items=items,
    )


@app.get(
    "/posts/{post_id}",
    response_model=Union[PostPublic, PostSumary],
    response_description="Get a blog post by its ID",
    status_code=status.HTTP_200_OK,
)
def get_post(
    post_id: int = Path(
        ge=1,
        title="The ID of the blog post to retrieve",
        description="The ID of the blog post to retrieve",
        example=1,
    ),
    include_content: bool = Query(default=True, description="Include post content"),
    db: Session = Depends(get_db),
):
    # for post in BLOG_POST:
    #     if post["id"] == post_id:
    #         if not include_content:
    #             return {"data": {"id": post["id"], "title": post["title"]}}
    #         return post
    post_find = select(PostORM).where(PostORM.id == post_id)
    post = db.execute(post_find).scalar_one_or_none()
    # post = db.get(PostORM, post_id) // forma para obtener por PK
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if include_content:
        return PostPublic.model_validate(post, from_attributes=True)
    return PostSumary.model_validate(post, from_attributes=True)


@app.post(
    "/posts",
    response_model=PostPublic,
    response_description="Create a new blog post (OK)",
    status_code=status.HTTP_201_CREATED,
)
def create_post(
    post: PostCreate = Body(
        ...,
        description="The blog post to create",
        example={
            "title": "New Post",
            "content": "This is a new blog post.",
            "tags": [{"name": "fastapi"}, {"name": "python"}],
            "author": {"name": "Jane Smith", "email": "jane.smith@example.com"},
        },
    ),
    db: Session = Depends(get_db),
):
    author_obj = None
    if post.author:
        author_obj = db.execute(
            select(AuthorORM).where(AuthorORM.email == post.author.email)
        ).scalar_one_or_none()
        if not author_obj:
            author_obj = AuthorORM(name=post.author.name, email=post.author.email)
            db.add(author_obj)
            db.flush()
    new_post = PostORM(title=post.title, content=post.content, author=author_obj)

    for tag in post.tags:
        tag_obj = db.execute(
            select(TagORM).where(TagORM.name.ilike(tag.name))
        ).scalar_one_or_none()
        if not tag_obj:
            tag_obj = TagORM(name=tag.name)
            db.add(tag_obj)
            db.flush()
        new_post.tags.append(tag_obj)

    try:
        db.add(new_post)
        db.commit()
        db.refresh(new_post)
        return new_post
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A post with this title already exists.",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating the post.",
        )
    # new_id = (BLOG_POST[-1]["id"] + 1) if BLOG_POST else 1
    # new_post = {
    #     "id": new_id,
    #     "title": post.title,
    #     "content": post.content,
    #     "tags": [tag.model_dump() for tag in post.tags],
    #     "author": post.author.model_dump() if post.author else None,
    # }
    # BLOG_POST.append(new_post)
    # return new_post


@app.put(
    "/posts/{post_id}",
    response_model=PostPublic,
    response_description="Update a blog post (OK)",
    response_model_exclude_none=True,
    status_code=status.HTTP_200_OK,
)
def update_post(
    post_id: int = Path(..., description="The ID of the blog post to update", ge=1),
    data: PostUpdate = Body(
        ...,
        description="The updated blog post data",
        example={"title": "Updated Title", "content": "Updated content."},
    ),
    db: Session = Depends(get_db),
):
    # for post in BLOG_POST:
    #     if post["id"] == post_id:
    #         payload = data.model_dump(exclude_unset=True)
    #         if "title" in payload:
    #             post["title"] = payload["title"]
    #         if "content" in payload:
    #             post["content"] = payload["content"]
    #         return post
    post = db.get(PostORM, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    payload = data.model_dump(exclude_unset=True)

    for key, value in payload.items():
        setattr(post, key, value)

    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@app.delete(
    "/posts/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_post(
    post_id: int = Path(..., description="The ID of the blog post to delete", ge=1),
    db: Session = Depends(get_db),
):
    post = db.get(PostORM, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    db.delete(post)
    db.commit()
    return

    # for index, post in enumerate(BLOG_POST):
    #     if post["id"] == post_id:
    #         BLOG_POST.pop(index)
    #         return


@app.get("/posts/by-tags", response_model=List[PostPublic], status_code=200)
def get_posts_by_tags(
    tags: List[str] = Query(
        ...,
        min_length=2,
        description="List of tags to filter posts. Example: ?tags=python&tags=fastapi",
        example=["python", "fastapi"],
    ),
    db: Session = Depends(get_db),
):
    normalized_tag_names = [tag.strip().lower() for tag in tags if tag.strip()]
    if not normalized_tag_names:
        return []
    posts_list = (
        select(PostORM)
        .options(selectinload(PostORM.tags), joinedload(PostORM.author))
        .where(PostORM.tags.any(func.lower(TagORM.name).in_(normalized_tag_names)))
        .order_by(PostORM.id.asc())
    )
    posts = db.execute(posts_list).scalars().all()

    return posts
    return posts
