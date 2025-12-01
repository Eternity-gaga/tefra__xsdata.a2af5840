import math
from typing import Any
from xml.etree.ElementTree import QName


def update(obj: Any, **kwargs: Any):
    """Update an object from keyword arguments with dotted keys."""

    def attrsetter(obj: Any, attr: str, value: Any):
        names = attr.split(".")
        last = names.pop()
        for name in names:
            obj = getattr(obj, name)

        setattr(obj, last, value)

    for key, value in kwargs.items():
        attrsetter(obj, key, value)


def literal_value(value: Any) ->str:
    """Return the value for code generation."""
    """TODO: Implement this function"""
    if value is None:
        return "None"
    elif isinstance(value, bool):
        return "True" if value else "False"
    elif isinstance(value, (int, float)):
        return str(value)
    elif isinstance(value, str):
        escaped = value.replace('"', '\\"').replace("'", "\\'")
        return f'"{escaped}"'
    elif isinstance(value, QName):
        return f'QName("{value.text}")'
    else:
        return str(value)
