"""Chooses the books that fit a reader."""

from shelfmate.settings import MAX_RECOMMENDATIONS

GENRE_BONUS = 0.5


def score(book, preferences):
    """The rating, plus a bonus when the book is in one of the reader's favourite genres."""
    bonus = GENRE_BONUS if book["genre"] in preferences.get("favourite_genres", []) else 0
    # Very good ratings count a little more, so great books are not lost behind average favourites.
    return book["rating"] + bonus + (0.2 if book["rating"] >= 4.5 else 0)


def recommend(books, preferences, already_read=()):
    """Returns the books in the reader's language that fit best."""
    result = []
    for book in books:
        if book["language"] != preferences["language"]:
            continue
        if preferences["hide_sensitive_topics"] and book["sensitive"]:
            continue
        if preferences["hide_already_read"] and book["title"] in already_read:
            continue
        result.append(book)
    result.sort(key=lambda book: score(book, preferences), reverse=True)
    return result[:MAX_RECOMMENDATIONS]
