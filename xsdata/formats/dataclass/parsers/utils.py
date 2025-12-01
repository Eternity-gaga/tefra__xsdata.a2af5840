import math
from collections import UserList
from typing import Any, Callable, Dict, Iterable, Optional, Sequence, Type

from xsdata.exceptions import ParserError
from xsdata.formats.converter import QNameConverter, converter
from xsdata.formats.dataclass.models.elements import XmlMeta, XmlVar
from xsdata.models.enums import QNames
from xsdata.utils import collections, constants, text
from xsdata.utils.namespaces import build_qname


class PendingCollection(UserList):
    """An iterable implementation of parsed values.

    The values are parsed individually in the end we
    need to convert it to a tuple or a list based on
    the mutability setting of the data class.

    Args:
        initlist: An initial list of values or None
        factory: A callable factory for the values
            when the node parse has finished.

    """

    def __init__(self, initlist: Optional[Iterable], factory: Optional[Callable]):
        super().__init__(initlist)
        self.factory = factory or list

    def evaluate(self) -> Iterable[Any]:
        """Evaluate the values factory and return the result.

        Returns:
            A list or tuple or set of values
        """
        return self.factory(self.data)


class ParserUtils:
    """Random parser util functions."""

    @classmethod
    def xsi_type(cls, attrs: Dict, ns_map: Dict) -> Optional[str]:
        """Parse the xsi:type attribute value if present.

        Args:
            attrs: The element attributes
            ns_map: The element namespace prefix-URI map

        Returns:
            The xsi:type attribute value or None
        """
        xsi_type = attrs.get(QNames.XSI_TYPE)
        if xsi_type is not None:
            return cls.parse_any_attribute(xsi_type, ns_map)
        return None

    @classmethod
    def xsi_nil(cls, attrs: Dict) -> Optional[bool]:
        """Return whether xsi:nil attribute value.

        Args:
            attrs: The element attributes

        Returns:
            The bool value or None if it doesn't exist.
        """
        xsi_nil = attrs.get(QNames.XSI_NIL)
        if xsi_nil is not None:
            return xsi_nil.lower() == "true"
        return None

    @classmethod
    def parse_value(cls, value: Any, types: Sequence[Type], default: Optional[Any] = None,
                   ns_map: Optional[Dict] = None, tokens_factory: Optional[Callable] = None,
                   format: Optional[str] = None) -> Any:
        """Convert a value to a python primitive type.

        Args:
            value: A primitive value or a list of primitive values
            types: An iterable of types to try to convert the value
            default: The default value/factory if the given is None
            ns_map: The element namespace prefix-URI map
            tokens_factory: A callable factory for the converted values
                if the element is derived from xs:NMTOKENS
            format: The format argument for base64/hex values or dates.

        Returns:
            The converted value or values.
        """
        if value is None:
            return default() if callable(default) else default

        if tokens_factory is not None and isinstance(value, str):
            tokens = [converter.deserialize(x.strip(), types, ns_map, format) for x in value.split()]
            return tokens_factory(tokens)

        if isinstance(value, (list, tuple)):
            return [converter.deserialize(x, types, ns_map, format) for x in value]

        return converter.deserialize(value, types, ns_map, format)

    @classmethod
    def normalize_content(cls, value: Optional[str]) -> Optional[str]:
        """Normalize element text or tail content.

        If content is just whitespace return None, otherwise preserve
        the original content.

        Args:
            value: The element content

        Returns:
            The normalized content
        """
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value

    @classmethod
    def parse_any_attributes(cls, attrs: Dict[str, str], ns_map: Dict[Optional[str], str]) -> Dict[str, str]:
        """Parse attributes with qname support.

        Example:
            {"foo": "bar", "xsi:type": "my:type"} ->
            {"foo": "bar", "xsi:type" "{http://someuri.com}type"}

        Args:
            attrs: The element attributes
            ns_map: The element namespace prefix-URI map

        Returns:
            The parsed attributes with expanded namespace prefixes
        """
        result = {}
        for key, value in attrs.items():
            if ":" in value:
                result[key] = cls.parse_any_attribute(value, ns_map)
            else:
                result[key] = value
        return result

    @classmethod
    def parse_any_attribute(cls, value: str, ns_map: Dict) -> str:
        """Expand the value with the full namespace if it has a prefix.

        Args:
            value: The attr value
            ns_map: The element namespace prefix-URI map

        Returns:
            The expanded value.
        """
        if ":" in value:
            return build_qname(ns_map, value)
        return value

    @classmethod
    def validate_fixed_value(cls, meta: XmlMeta, var: XmlVar, value: Any):
        """Validate if the parsed value matches the fixed value.

        Special cases
            - float nans are never equal in python
            - strings with whitespaces, need trimming

        """
        if var.fixed is None:
            return

        fixed = var.fixed
        if isinstance(value, float) and math.isnan(value) and isinstance(fixed, float) and math.isnan(fixed):
            return

        if isinstance(value, str) and isinstance(fixed, str):
            if value.strip() == fixed.strip():
                return
        elif value == fixed:
            return

        raise ParserError(f"Value '{value}' doesn't match fixed value '{fixed}'")
