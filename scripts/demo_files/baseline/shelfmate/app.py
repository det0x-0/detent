"""A short example that prints suggestions for one reader."""

from shelfmate.preferences import load_preferences
from shelfmate.recommender import recommend

BOOKS = [
    {"title": "The Glass Harbour", "genre": "mystery", "language": "en", "rating": 4.1, "sensitive": False},
    {"title": "Nine Quiet Winters", "genre": "drama", "language": "en", "rating": 4.8, "sensitive": True},
    {"title": "Orbit of Small Things", "genre": "science fiction", "language": "en", "rating": 4.4, "sensitive": False},
    {"title": "Der letzte Leuchtturm", "genre": "mystery", "language": "de", "rating": 4.6, "sensitive": False},
]


def main():
    saved = {"favourite_genres": ["mystery"], "hide_sensitive_topics": True}
    for book in recommend(BOOKS, load_preferences(saved)):
        print(f"{book['title']} ({book['genre']}, {book['rating']})")


if __name__ == "__main__":
    main()
