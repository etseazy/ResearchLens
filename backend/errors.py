"""Explicit, user-facing error types. Each maps to an HTTP status in main.py."""


class ResearchLensError(Exception):
    status_code = 500


class NotFoundError(ResearchLensError):
    status_code = 404


class BadRequestError(ResearchLensError):
    status_code = 400


class PaperNotReadyError(ResearchLensError):
    status_code = 409


class ExtractionError(ResearchLensError):
    """PDF text extraction failed."""
    status_code = 422


class IndexingError(ResearchLensError):
    """Chunking, embedding or index update failed."""
    status_code = 500


class ModelUnavailableError(ResearchLensError):
    """Embedding model or cross-encoder could not be loaded."""
    status_code = 503


class LLMError(ResearchLensError):
    """LLM is not configured or the provider call failed."""
    status_code = 502


class SearchError(ResearchLensError):
    """Semantic Scholar request failed."""
    status_code = 502
