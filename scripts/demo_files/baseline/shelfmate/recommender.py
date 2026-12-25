"""Chooses the books that fit a reader."""

from shelfmate.settings import MAX_RECOMMENDATIONS


def recommend(books, preferences, already_read=()):
    """Returns the best rated books in the reader's language."""
    result = []
    for book in books:
        if book["language"] != preferences["language"]:
            continue
        if preferences["hide_sensitive_topics"] and book["sensitive"]:
            continue
        if preferences["hide_already_read"] and book["title"] in already_read:
            continue
        result.append(book)
    result.sort(key=lambda book: book["rating"], reverse=True)
    return result[:MAX_RECOMMENDATIONS]
