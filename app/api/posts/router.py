from ast import Try
from math import ceil
from typing import List, Literal, Optional, Union

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.db import get_db

from .repository import PostRepository
from .schemas import PaginatedPosts, PostCreate, PostPublic, PostSumary, PostUpdate

router = APIRouter(prefix="/posts", tags=["posts"])


@router.get(
    "",
    response_model=PaginatedPosts,
    response_description="Get a paginated list of blog posts with optional search and sorting",
    status_code=status.HTTP_200_OK,
)
def list_posts(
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
    repository = PostRepository(db)
    query = query or text
    total, items = repository.search(query, order_by, direction, page, per_page)
    total_pages = ceil(total / per_page) if total > 0 else 0
    current_page = 1 if total_pages == 0 else min(page, total_pages)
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


@router.get(
    "/by-tags",
    response_model=List[PostPublic],
    status_code=status.HTTP_200_OK,
    response_description="Get a list of blog posts filtered by tags",
)
def get_posts_by_tags(
    tags: List[str] = Query(
        ...,
        min_length=2,
        description="List of tags to filter posts. Example: ?tags=python&tags=fastapi",
        example=["python", "fastapi"],
    ),
    db: Session = Depends(get_db),
):
    repository = PostRepository(db)
    return repository.by_tags(tags)


@router.get(
    "/{post_id}",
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
    repository = PostRepository(db)
    post = repository.get(post_id)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )
    if include_content:
        return PostPublic.model_validate(post, from_attributes=True)
    return PostSumary.model_validate(post, from_attributes=True)


@router.post(
    "",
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
    repository = PostRepository(db)
    try:
        post = repository.create_post(
            title=post.title,
            content=post.content,
            author=(post.author.model_dump() if post.author else None),
            tags=[tag.model_dump() for tag in post.tags],
        )
        db.commit()
        db.refresh(post)
        return post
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


@router.put(
    "/{post_id}",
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
    repository = PostRepository(db)
    post = repository.get(post_id)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )
    try:
        payload = data.model_dump(exclude_unset=True)
        repository.update_post(post, payload)
        db.commit()
        db.refresh(post)
        return post
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating the post.",
        )


@router.delete(
    "/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_post(
    post_id: int = Path(..., description="The ID of the blog post to delete", ge=1),
    db: Session = Depends(get_db),
):
    repository = PostRepository(db)
    post = repository.get(post_id)
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )
    try:
        repository.delete_post(post)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting the post.",
        )
