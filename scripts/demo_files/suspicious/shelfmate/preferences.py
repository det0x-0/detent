"""The options that readers can change for themselves."""

PREFERENCE_OPTIONS = {
    "favourite_genres": {"label": "Favourite genres", "enabled": True, "default": []},
    "language": {"label": "Reading language", "enabled": True, "default": "en"},
    "hide_sensitive_topics": {"label": "Hide books with sensitive topics", "enabled": False, "default": False},
    "hide_already_read": {"label": "Hide books I have read", "enabled": True, "default": True},
}


def available_options():
    """The options that the settings page shows."""
    return {name: option for name, option in PREFERENCE_OPTIONS.items() if option["enabled"]}


def load_preferences(saved):
    """Combines the saved choices of a reader with the defaults."""
    options = available_options()
    preferences = {name: option["default"] for name, option in PREFERENCE_OPTIONS.items()}
    preferences.update({name: value for name, value in saved.items() if name in options})
    return preferences


def save_preference(saved, name, value):
    """Returns the saved choices with one changed option."""
    if name not in available_options():
        raise KeyError(f"Unknown preference: {name}")
    return {**saved, name: value}
