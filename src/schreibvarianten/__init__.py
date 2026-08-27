"""Historical German spelling variants for the long 19th century (1780-1920).

Two ways to use it, and which one you want depends on what you hold.

Generation, for a search box someone else runs::

    >>> from schreibvarianten import variants
    >>> variants("Tuer")  # doctest: +SKIP
    ['Thuer', 'Tuer']

Conflation, for matching against a list you have::

    >>> from schreibvarianten import TitleIndex
    >>> index = TitleIndex([("Das Schloss der Lust", "an author")])  # doctest: +SKIP
    >>> index.find("Das Schloss der Lust")  # doctest: +SKIP
"""
from .conflate import key, key_tokens
from .core import (
    DEFAULT_PERIOD,
    Generator,
    Variant,
    explain,
    title_variants,
    variants,
)
from .patterns import LEVELS, Token, query_tokens
from .retrieval import Match, TitleIndex, modernize
from .rules import RULES

__all__ = [
    "variants",
    "title_variants",
    "explain",
    "Generator",
    "Variant",
    "TitleIndex",
    "Match",
    "modernize",
    "query_tokens",
    "Token",
    "LEVELS",
    "key",
    "key_tokens",
    "RULES",
    "DEFAULT_PERIOD",
]
__version__ = "0.3.0"
