import sys
from typing import Any, Optional

from xsdata.codegen.models import Attr, AttrType, Class
from xsdata.formats.converter import converter
from xsdata.models.enums import DataType, QNames, Tag
from xsdata.utils import collections
from xsdata.utils.namespaces import split_qname

_UNSET = object()


class RawDocumentMapper:
    """Mixin class for raw json/xml documents."""

    @classmethod
    def build_attr(cls, target: Class, qname: str, attr_type: AttrType,
        parent_namespace: Optional[str]=None, tag: str=Tag.ELEMENT,
        sequence: int=0, value: Any=_UNSET):
        """Build an attr for the given class instance.

        Args:
            target: The target class instance
            qname: The attr qualified name
            attr_type: The attr type instance
            parent_namespace: The parent namespace
            tag: The attr tag
            sequence: The attr sequence number
            value: The attr sample value
        """
        namespace, name = split_qname(qname)
        namespace = cls.select_namespace(namespace, parent_namespace, tag)
        
        attr = Attr(
            name=name,
            tag=tag,
            namespace=namespace,
            types=[attr_type],
            sequence=sequence
        )
        
        if value is not _UNSET:
            attr.default = str(value)
        
        cls.add_attribute(target, attr)

    @classmethod
    def build_attr_type(cls, qname: str, value: Any) -> AttrType:
        """Build an attribute type for the given attribute name and value.

        Args:
            qname: The attr qualified name
            value: The attr value

        Returns:
           The new attr type instance.
        """
        if qname in QNames:
            return AttrType(qname=str(QNames[qname]), native=True)
        
        if isinstance(value, bool):
            return AttrType(qname=str(DataType.BOOLEAN.value), native=True)
        
        if isinstance(value, int):
            return AttrType(qname=str(DataType.INTEGER.value), native=True)
        
        if isinstance(value, float):
            return AttrType(qname=str(DataType.FLOAT.value), native=True)
        
        return AttrType(qname=str(DataType.STRING.value), native=True)

    @classmethod
    def select_namespace(cls, namespace: Optional[str], parent_namespace: 
        Optional[str], tag: str=Tag.ELEMENT) -> Optional[str]:
        """Select the namespace based on the tag and namespace.

        Args:
            namespace: The current namespace
            parent_namespace: The parent namespace
            tag: The tag name

        Returns:
            Optional[str]: The selected namespace.
        """
        if tag == Tag.ATTRIBUTE:
            return None
        
        return namespace or parent_namespace

    @classmethod
    def add_attribute(cls, target: Class, attr: Attr):
        """Add an attr to the target class instance.

        Args:
            target: The target class instance
            attr (Attr): The attribute to be added.
        """
        if not collections.find(target.attrs, lambda x: x.name == attr.name):
            target.attrs.append(attr)
