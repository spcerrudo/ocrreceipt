"""Named errors make agent failures easier to explain in a walkthrough."""


class ReceiptAgentError(Exception):
    """Base class for all application-specific errors."""


class OCRExtractionError(ReceiptAgentError):
    """Raised when the receipt image cannot be read well enough to reason over."""


class ProviderError(ReceiptAgentError):
    """Raised when the configured LLM provider cannot produce a usable decision."""


class SheetsError(ReceiptAgentError):
    """Raised when the payment log cannot be read or written."""

