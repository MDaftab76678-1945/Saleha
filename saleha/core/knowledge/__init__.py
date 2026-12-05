"""Language knowledge: verified core semantics per programming language."""

from saleha.core.knowledge.language_core import (
    DATA_PATH,
    KnowledgeError,
    LanguageCore,
    Release,
    brief_for_goal,
    checked_on,
    detect_repo_languages,
    get_language,
    language_for_path,
    load_languages,
    stale_languages,
    training_pairs,
)

__all__ = [
    "DATA_PATH",
    "KnowledgeError",
    "LanguageCore",
    "Release",
    "brief_for_goal",
    "checked_on",
    "detect_repo_languages",
    "get_language",
    "language_for_path",
    "load_languages",
    "stale_languages",
    "training_pairs",
]
