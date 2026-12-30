"""Errors shared by model providers and editorial workers."""


class AIProviderUnavailableError(RuntimeError):
    """The provider cannot handle further requests in this batch."""
