"""Case handling: the pipeline works on lowercase, the caller sees the input's casing."""
from __future__ import annotations


def is_capitalized(word: str) -> bool:
    return bool(word) and word[0].isupper()


def restore(form: str, like: str) -> str:
    """Give ``form`` the capitalisation pattern of ``like``."""
    if not form:
        return form
    if like.isupper() and len(like) > 1:
        return form.upper()
    if is_capitalized(like):
        return form[0].upper() + form[1:]
    return form
