"""RFC 7807 problem+json errors (§9.1)."""

from typing import Any

PROBLEM_CONTENT_TYPE = "application/problem+json"

_TITLES = {
    400: "Validation Error",
    401: "Not Authenticated",
    403: "Forbidden",
    404: "Not Found",
    409: "Conflict",
    500: "Internal Server Error",
    501: "Not Implemented",
}


class ProblemError(Exception):
    """Raise anywhere in a handler; the resolver turns it into problem+json."""

    def __init__(
        self,
        status: int,
        detail: str | None = None,
        title: str | None = None,
        **extensions: Any,
    ) -> None:
        self.status = status
        self.title = title or _TITLES.get(status, "Error")
        self.detail = detail
        self.extensions = extensions
        super().__init__(self.title if detail is None else f"{self.title}: {detail}")

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {"type": "about:blank", "title": self.title, "status": self.status}
        if self.detail is not None:
            body["detail"] = self.detail
        body.update(self.extensions)
        return body
