import pytest

from shelfmate.preferences import load_preferences, save_preference


def test_defaults_are_used_for_a_new_reader():
    assert load_preferences({})["language"] == "en"


def test_saved_choice_wins_over_default():
    saved = save_preference({}, "language", "de")
    assert load_preferences(saved)["language"] == "de"


def test_unknown_option_is_refused():
    with pytest.raises(KeyError):
        save_preference({}, "font_size", 12)
