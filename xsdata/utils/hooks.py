from importlib import metadata


def load_entry_points(name: str):
    """Load the plugins for the given hook name."""
    """TODO: Implement this function"""
    entry_points = metadata.entry_points()
    if hasattr(entry_points, 'select'):  # Python 3.10+
        return [ep.load() for ep in entry_points.select(group=name)]
    else:  # Python <3.10
        return [ep.load() for ep in entry_points.get(name, [])]
