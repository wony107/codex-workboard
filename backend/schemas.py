from pydantic import BaseModel, Field, field_validator
from typing import Literal
from datetime import date as Date
import re

UUID = r"^[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}$"


class Task(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    project: str = ""
    state: int = Field(ge=0, le=4)
    info: str = ""
    notes: list[str]
    next: str = ""
    links: list[tuple[str, str]] = []
    date: str = ""
    done: bool
    result: str = ""

    @field_validator("links")
    @classmethod
    def valid_links(cls, links):
        if any(not re.fullmatch(UUID, uid) for uid, _ in links):
            raise ValueError("잘못된 대화 ID")
        return links

    @field_validator("date")
    @classmethod
    def valid_date(cls, value):
        if value:
            Date.fromisoformat(value)
        return value


class Board(BaseModel):
    version: str
    tasks: list[Task]


class Settings(BaseModel):
    model: str = "gpt-6.3-astra"
    effort: str = "medium"


class Query(BaseModel):
    threads: list[str] = Field(max_length=50)
    resume: bool = False
    fingerprint: str = ""
    days: Literal[0, 1, 7, 30] = 0


class Approval(BaseModel):
    token: str
    selected: list[int]


class Proposal(BaseModel):
    task: int
    source: int
    quote: str
    title: str
    project: str
    summary: str
    next: str
    status: Literal["진행 중", "예정", "대기", "선택", "완료", "유지"]


class Suggestions(BaseModel):
    changes: list[Proposal]


DraftDays = Literal[-1, 0, 1, 7, 30]


class DraftPreview(Task):
    days: DraftDays = 0


class DraftRequest(BaseModel):
    task: Task
    fingerprint: str
    days: DraftDays = 0


class Document(BaseModel):
    background: str
    cause: str
    process: str
    result: str
    follow_up: str
