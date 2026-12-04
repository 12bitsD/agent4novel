from __future__ import annotations

from typing import Any, Literal


class KnownError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        attempt_id: str | None = None,
        input_budget: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.attempt_id = attempt_id
        self.input_budget = input_budget


class StoreContractError(Exception):
    def __init__(self, code: Literal["invalid-store-input", "invalid-stored-data"]) -> None:
        super().__init__("stored data violates its contract" if code == "invalid-stored-data" else "store input violates its contract")
        self.code = code


class UnsupportedDatabaseError(Exception):
    def __init__(self) -> None:
        super().__init__("unsupported database schema")
        self.diagnostic_code = "unsupported-schema"
        self.retryable = False


class SqliteInitializationError(Exception):
    def __init__(self, stage: str, sqlite_code: str | None, attempts: int, retryable: bool) -> None:
        super().__init__("database could not be opened")
        self.stage = stage
        self.sqlite_code = sqlite_code
        self.attempts = attempts
        self.retryable = retryable
        self.diagnostic_code = "initialization-error"


class ContractValidationError(Exception):
    def __init__(self, issues: list[dict[str, Any]], *, content_error: bool = True) -> None:
        super().__init__("contract validation failed")
        self.issues = issues
        self.content_error = content_error
