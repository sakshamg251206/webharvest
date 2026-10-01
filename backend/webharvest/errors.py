"""Domain errors that the API layer turns into JSON responses."""

from __future__ import annotations


class WebHarvestError(Exception):
    """Base class for errors that are safe to show to the user."""

    status_code = 400
    code = "error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidURLError(WebHarvestError):
    status_code = 422
    code = "invalid_url"


class BlockedURLError(WebHarvestError):
    status_code = 403
    code = "blocked_url"


class FetchError(WebHarvestError):
    status_code = 502
    code = "fetch_failed"


class UpstreamStatusError(FetchError):
    code = "upstream_status"

    def __init__(self, status: int) -> None:
        super().__init__(f"The website responded with HTTP {status}.")
        self.upstream_status = status


class FetchTimeoutError(FetchError):
    status_code = 504
    code = "timeout"


class UnsupportedContentError(WebHarvestError):
    status_code = 422
    code = "unsupported_content"


class ResponseTooLargeError(WebHarvestError):
    status_code = 413
    code = "too_large"


class InvalidRequestError(WebHarvestError):
    status_code = 422
    code = "invalid_request"
