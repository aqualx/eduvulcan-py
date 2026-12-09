"""Custom exceptions for eduvulcan-api."""


class EduVulcanError(Exception):
    """Base exception for all eduvulcan errors."""


class SessionNotBootstrappedError(EduVulcanError):
    """Raised when an operation requires a bootstrapped session that does not exist."""

    def __init__(self) -> None:
        super().__init__(
            "No registered session found. Call bootstrap() with the payload from https://eduvulcan.pl/api/ap first."
        )


class ReauthRequiredError(EduVulcanError):
    """Raised when the AccessToken/session is invalid or expired and user must re-bootstrap."""


class VulcanApiError(EduVulcanError):
    """Raised when the Vulcan mobile API returns a non-zero status code."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.api_message = message
        super().__init__(f"Vulcan API error {code}: {message}")


class EndpointNotSupportedError(EduVulcanError):
    """Raised when a specific tenant backend returns 404 for an optional endpoint (e.g. lucky-number)."""

    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint
        super().__init__(f"Endpoint '{endpoint}' is not supported by this tenant backend (HTTP 404).")


class InvalidResponseError(EduVulcanError):
    """Raised when an API response has an unexpected JSON structure."""
