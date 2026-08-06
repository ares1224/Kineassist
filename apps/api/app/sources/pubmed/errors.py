class PubMedError(Exception):
    """Erreur générique de communication avec l'API NCBI E-utilities."""


class PubMedRateLimitError(PubMedError):
    pass


class PubMedNotFoundError(PubMedError):
    pass
