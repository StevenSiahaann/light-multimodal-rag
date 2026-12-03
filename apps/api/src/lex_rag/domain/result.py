"""Functional Result<T, E> container for explicit domain error handling."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Result[T, E]:
    _value: T | None = None
    _error: E | None = None
    is_ok: bool = True

    @classmethod
    def ok(cls, value: T) -> Result[T, E]:
        return cls(_value=value, _error=None, is_ok=True)

    @classmethod
    def fail(cls, error: E) -> Result[T, E]:
        return cls(_value=None, _error=error, is_ok=False)

    @property
    def is_err(self) -> bool:
        return not self.is_ok

    @property
    def value(self) -> T:
        if not self.is_ok:
            raise RuntimeError(f"Attempted to unwrap value from failed Result: {self._error}")
        return self._value  # type: ignore[return-value]

    @property
    def error(self) -> E:
        if self.is_ok or self._error is None:
            raise RuntimeError("Attempted to unwrap error from successful Result")
        return self._error
