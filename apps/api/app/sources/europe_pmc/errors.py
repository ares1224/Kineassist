class EuropePmcError(Exception):
    """Erreur générique de communication avec l'API Europe PMC."""


class EuropePmcRateLimitError(EuropePmcError):
    pass
