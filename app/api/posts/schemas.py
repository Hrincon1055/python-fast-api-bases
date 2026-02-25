from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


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
