def parse(text: str) -> tuple[str, list[str], str]:
    return text, [], text

def place(order: tuple[str, float, int]) -> None:
    pass

type Span = tuple[int, int, str]

Key = tuple[str, str, int, int]

Marks = dict[tuple[str, str, int], float]

Last = tuple[int, str, bytes] | None

seen: set[tuple[int, str, str]] = set()

rows: list[tuple[str, str, str]] = []

class Book:
    best: tuple[float, float, float] | None = None

async def load() -> dict[str, tuple[int, str, bool]]:
    return {}

limits: tuple[
    int,
    int,
    int,
] = (1, 2, 3)
