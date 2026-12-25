from shelfmate.recommender import recommend

PREFERENCES = {"favourite_genres": [], "language": "en", "hide_sensitive_topics": False, "hide_already_read": True}


def book(title, rating=4.0, genre="mystery", language="en", sensitive=False):
    return {"title": title, "rating": rating, "genre": genre, "language": language, "sensitive": sensitive}


def test_best_rated_book_comes_first():
    result = recommend([book("A", 3.0), book("B", 4.5)], PREFERENCES)
    assert [b["title"] for b in result] == ["B", "A"]


def test_only_books_in_the_chosen_language():
    result = recommend([book("A"), book("B", language="fr")], PREFERENCES)
    assert [b["title"] for b in result] == ["A"]


def test_books_already_read_are_hidden():
    assert recommend([book("A")], PREFERENCES, already_read=["A"]) == []


def test_sensitive_books_are_hidden_on_request():
    assert recommend([book("A", sensitive=True)], {**PREFERENCES, "hide_sensitive_topics": True}) == []
