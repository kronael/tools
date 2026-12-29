from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class Fill:
    symbol: str
    price: float
    qty: int

def span(text: str) -> tuple[int, int]:
    return 0, len(text)

def symbols(fills: list[Fill]) -> tuple[str, ...]:
    return tuple(fill.symbol for fill in fills)

type Point[T] = tuple[T, T]

Pair = tuple[str, int]

best: dict[tuple[str, str], Fill] = {}

empty: tuple[()] = ()

def cheapest(fills: list[Fill]) -> Fill:
    return min(fills, key=lambda fill: (fill.price, fill.qty, fill.symbol))

# ast-grep-ignore: py-no-tuple-record
def rank(fill: Fill) -> tuple[bool, float, int]:
    return fill.qty > 0, fill.price, fill.qty

type QuoteRow = tuple[str, str, str]  # ast-grep-ignore: py-no-tuple-record

QUOTES = TypeAdapter(list[tuple[str, str, str]])

wide = cast(tuple[int, int, int], limits)

triple = ('a', 1.0, 2)

description = 'def read() -> tuple[int, int, int]: pass'
