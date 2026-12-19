"""Exact, conservative prediction of a one-bit observation trace.

A model is returned only when uniquely identified by the training prefix and
when it predicts the held-out suffix exactly. This is bounded evidence, not a
claim of indefinite future behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


def _parity(value: int) -> int:
    return value.bit_count() & 1


def _solve_gf2(rows: list[tuple[int, int]], width: int) -> int | None:
    """Return the unique GF(2) solution, or None if inconsistent/ambiguous."""
    work = [[coefficients, rhs] for coefficients, rhs in rows]
    pivot_row = 0
    pivots: list[int] = []
    for column in range(width):
        selected = next(
            (r for r in range(pivot_row, len(work))
             if (work[r][0] >> column) & 1),
            None,
        )
        if selected is None:
            continue
        work[pivot_row], work[selected] = work[selected], work[pivot_row]
        pivot_coefficients, pivot_rhs = work[pivot_row]
        for r in range(len(work)):
            if r != pivot_row and ((work[r][0] >> column) & 1):
                work[r][0] ^= pivot_coefficients
                work[r][1] ^= pivot_rhs
        pivots.append(column)
        pivot_row += 1
        if pivot_row == len(work):
            break

    coefficient_mask = (1 << width) - 1
    if any((coefficients & coefficient_mask) == 0 and rhs
           for coefficients, rhs in work):
        return None
    if len(pivots) != width:
        return None

    solution = 0
    for r, column in enumerate(pivots):
        solution |= work[r][1] << column
    return solution


def _matrix_apply(rows: tuple[int, ...], vector: int) -> int:
    result = 0
    for index, row in enumerate(rows):
        result |= _parity(row & vector) << index
    return result


def _matrix_multiply(
    left: tuple[int, ...], right: tuple[int, ...]
) -> tuple[int, ...]:
    """Compose GF(2) matrices stored as packed row bitmasks."""
    output: list[int] = []
    for row in left:
        combined = 0
        while row:
            lowest = row & -row
            combined ^= right[lowest.bit_length() - 1]
            row ^= lowest
        output.append(combined)
    return tuple(output)


def _matrix_power(rows: tuple[int, ...], exponent: int) -> tuple[int, ...]:
    width = len(rows)
    result = tuple(1 << index for index in range(width))
    base = rows
    while exponent:
        if exponent & 1:
            result = _matrix_multiply(result, base)
        base = _matrix_multiply(base, base)
        exponent >>= 1
    return result


@dataclass(frozen=True)
class BitTraceModel:
    """A compact bit law with exact random-access evaluation."""

    kind: str
    seed: tuple[int, ...]
    training_count: int
    holdout_count: int
    heldout_exact: bool
    coefficients: tuple[int, ...] = ()

    @property
    def order(self) -> int:
        return len(self.coefficients)

    def evaluate(self, index: int) -> int:
        if type(index) is not int or index < 0:
            raise ValueError("index must be a non-negative integer")
        if self.kind == "constant":
            return self.seed[0]
        if self.kind == "periodic":
            return self.seed[index % len(self.seed)]
        if self.kind != "gf2_recurrence":
            raise ValueError(f"unsupported bit model: {self.kind}")
        order = self.order
        if index < order:
            return self.seed[index]
        coefficient_mask = sum(bit << offset
                               for offset, bit in enumerate(self.coefficients))
        transition = (coefficient_mask,) + tuple(
            1 << (offset - 1) for offset in range(1, order)
        )
        state = sum(self.seed[order - 1 - offset] << offset
                    for offset in range(order))
        jumped = _matrix_apply(
            _matrix_power(transition, index - (order - 1)), state
        )
        return jumped & 1


def _recurrence_rows(bits: tuple[int, ...], order: int
                     ) -> list[tuple[int, int]]:
    rows = []
    for index in range(order, len(bits)):
        coefficients = sum(bits[index - offset - 1] << offset
                           for offset in range(order))
        rows.append((coefficients, bits[index]))
    return rows


def infer_bit_trace(
    observations: Iterable[int],
    *,
    holdout: int = 4,
    max_order: int = 16,
    max_period: int = 16,
) -> BitTraceModel | None:
    """Infer constant, periodic, or uniquely identified GF(2) recurrence laws.

    Observations are chronological exact 0/1 values. Ambiguous recurrence
    systems are refused rather than arbitrarily selecting coefficients.
    """
    bits = tuple(observations)
    if not bits:
        raise ValueError("at least one bit observation is required")
    if any(type(bit) is not int or bit not in (0, 1) for bit in bits):
        raise ValueError("observations must contain only integer bits 0 or 1")
    if type(holdout) is not int or holdout < 1 or holdout >= len(bits):
        raise ValueError("holdout must be positive and smaller than trace length")
    if type(max_order) is not int or max_order < 1:
        raise ValueError("max_order must be positive")
    if type(max_period) is not int or max_period < 1:
        raise ValueError("max_period must be positive")

    split = len(bits) - holdout
    train, heldout_bits = bits[:split], bits[split:]

    def admit(kind: str, seed: tuple[int, ...],
              coefficients: tuple[int, ...] = ()) -> BitTraceModel | None:
        candidate = BitTraceModel(
            kind=kind, seed=seed, coefficients=coefficients,
            training_count=split, holdout_count=holdout, heldout_exact=True,
        )
        if all(candidate.evaluate(split + offset) == value
               for offset, value in enumerate(heldout_bits)):
            return candidate
        return None

    if len(set(train)) == 1:
        candidate = admit("constant", (train[0],))
        if candidate is not None:
            return candidate

    for period in range(2, min(max_period, len(train) // 2) + 1):
        seed = train[:period]
        if all(train[index] == seed[index % period]
               for index in range(len(train))):
            candidate = admit("periodic", seed)
            if candidate is not None:
                return candidate

    for order in range(1, min(max_order, len(train) - 1) + 1):
        solution = _solve_gf2(_recurrence_rows(train, order), order)
        if solution is None:
            continue
        coefficients = tuple((solution >> offset) & 1
                             for offset in range(order))
        candidate = admit("gf2_recurrence", train[:order], coefficients)
        if candidate is not None:
            return candidate
    return None
