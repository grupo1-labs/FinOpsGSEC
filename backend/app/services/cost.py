"""Cost calculations (BACKEND_CONTEXT §10.2-§10.4). Prices are per 1M tokens."""
from __future__ import annotations

from decimal import Decimal

_MILLION = 1_000_000


def model_cost(
    prompt_tokens: int,
    output_tokens: int,
    input_price_per_1m: float,
    output_price_per_1m: float,
) -> float:
    return (
        (prompt_tokens / _MILLION) * input_price_per_1m
        + (output_tokens / _MILLION) * output_price_per_1m
    )


def model_cost_exact(
    prompt_tokens: int,
    output_tokens: int,
    input_price_per_1m: float,
    output_price_per_1m: float,
) -> Decimal:
    """`model_cost` in Decimal, from the prices as written in the catalog: the budget check compares
    money exactly, so 0.1 + 0.2 fits a 0.3 budget."""
    return (
        Decimal(prompt_tokens) * Decimal(str(input_price_per_1m))
        + Decimal(output_tokens) * Decimal(str(output_price_per_1m))
    ) / _MILLION


def backend_cost(
    prompt_tokens: int,
    output_tokens: int,
    input_price_per_1m: float,
    output_price_per_1m: float,
) -> float:
    return model_cost(
        prompt_tokens, output_tokens, input_price_per_1m, output_price_per_1m
    )
