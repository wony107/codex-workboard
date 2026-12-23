from .codex_client import ask
from .schemas import Document
from .privacy import mask


def draft(task):
    return ask("markdown", mask(task.model_dump(exclude={"links"})), Document)
