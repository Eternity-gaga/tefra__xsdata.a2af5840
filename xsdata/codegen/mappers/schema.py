from typing import Dict, Iterator, List, Optional, Tuple

from xsdata.codegen.models import Attr, AttrType, Class, Extension, Restrictions
from xsdata.models.enums import DataType, Tag
from xsdata.models.mixins import ElementBase
from xsdata.models.xsd import (
    Attribute,
    AttributeGroup,
    ComplexType,
    Element,
    Group,
    Schema,
    SimpleType,
)
from xsdata.utils import collections, text
from xsdata.utils.namespaces import build_qname, is_default, prefix_exists

ROOT_CLASSES = (SimpleType, ComplexType, Group, AttributeGroup, Element, Attribute)


class SchemaMapper:
    """Map a schema instance to classes.

    This mapper is used to build classes from xsd documents.
    """

    @classmethod
    def map(cls, schema: Schema) -> List[Class]:
        """Map schema children elements to classes.

        Args:
            schema: The schema instance

        Returns:
            A list of classes.
        """
        classes = []
        target_namespace = schema.target_namespace
        
        for container, obj in cls.root_elements(schema):
            location = schema.location
            classes.append(cls.build_class(obj, container, location, target_namespace))
        
        return classes

    @classmethod
    def root_elements(cls, schema: Schema) -> Iterator[Tuple[str, ElementBase]]:
        """Return the schema root elements.

        Qualified Elements:
            - SimpleType
            - ComplexType
            - Group
            - AttributeGroup
            - Element
            - Attribute

        Args:
            schema: The schema instance

        Yields:
            An iterator of element base instances.
        """
        for element in schema.elements:
            if isinstance(element, ROOT_CLASSES):
                yield element.__class__.__name__, element

    @classmethod
    def build_class(cls, obj: ElementBase, container: str, location: str,
        target_namespace: Optional[str]) -> Class:
        """Build and return a class instance.

        Args:
            obj: The element base instance
            container: The container name
            location: The schema location
            target_namespace: The schema target namespace

        Returns:
            The new class instance.
        """
        namespace = cls.element_namespace(obj, target_namespace)
        qname = build_qname(namespace, obj.name)
        target = Class(
            qname=qname,
            location=location,
            container=container,
            namespace=namespace,
            module=None,
            help=None,
            meta_name=None,
            abstract=False,
            mixed=False,
            substitutions=cls.build_substitutions(obj, target_namespace)
        )
        
        cls.build_class_attributes(obj, target)
        cls.build_class_extensions(obj, target)
        
        return target

    @classmethod
    def build_substitutions(cls, obj: ElementBase, target_namespace:
        Optional[str]) -> List[str]:
        """Builds a list of qualified substitution group names.

        Args:
            obj: The element base instance
            target_namespace: The schema target namespace

        Returns:
            A list of qualified substitution group names.
        """
        if not isinstance(obj, Element) or not obj.substitution_group:
            return []
        
        return [build_qname(target_namespace, obj.substitution_group)]

    @classmethod
    def build_class_attributes(cls, obj: ElementBase, target: Class):
        """Build the target class attrs from the element children.

        Args:
            obj: The element base instance
            target: The target class instance
        """
        restrictions = Restrictions()
        for child, child_restrictions in cls.element_children(obj, restrictions):
            cls.build_class_attribute(target, child, child_restrictions)

    @classmethod
    def build_class_extensions(cls, obj: ElementBase, target: Class):
        """Build the target class extensions from the element children.

        Args:
            obj: The element base instance
            target: The target class instance
        """
        for extension in cls.children_extensions(obj, target):
            target.extensions.append(extension)

    @classmethod
    def build_attr_type(cls, target: Class, name: str, forward: bool=False
        ) -> AttrType:
        """Create a reference attr type for the target class.

        Args:
            target: The target class instance
            name: the qualified name of the attr
            forward: Whether the reference is for an inner class

        Returns:
            The new attr type instance.
        """
        return AttrType(
            qname=name,
            forward=forward,
            circular=False
        )

    @classmethod
    def element_children(cls, obj: ElementBase, parent_restrictions:
        Restrictions) -> Iterator[Tuple[ElementBase, Restrictions]]:
        """Recursively find and return all child elements.

        Args:
            obj: The element base instance.
            parent_restrictions: The parent element restrictions instance

        Yields:
            An iterator of elements and their parent restrictions.
        """
        if hasattr(obj, 'children'):
            for child in obj.children:
                if isinstance(child, (Element, Attribute)):
                    restrictions = parent_restrictions.clone()
                    if hasattr(child, 'restrictions'):
                        restrictions.merge(child.restrictions)
                    yield child, restrictions

    @classmethod
    def element_namespace(cls, obj: ElementBase, target_namespace: Optional
        [str]) -> Optional[str]:
        """Return the target namespace for the given schema element.

        Rules:
            - elements/attributes with specific target namespace
            - prefixed elements returns the namespace from schema ns_map
            - qualified elements returns the schema target namespace
            - unqualified elements return an empty string
            - unqualified attributes return None

        Args:
            obj: The element base instance
            target_namespace: The schema target namespace

        Returns:
            The element real namespace or None if no namespace
        """
        if hasattr(obj, 'namespace'):
            return obj.namespace
        
        if hasattr(obj, 'prefixed'):
            if prefix_exists(obj.prefixed):
                return obj.prefixed.split(':')[0]
        
        if isinstance(obj, Attribute) and not obj.qualified:
            return None
        
        if isinstance(obj, Element) and not obj.qualified:
            return ""
        
        return target_namespace

    @classmethod
    def children_extensions(cls, obj: ElementBase, target: Class) -> Iterator[
        Extension]:
        """Recursively find and return all target's extension instances.

        Args:
            obj: The element base instance
            target: The target class instance

        Yields:
            An iterator of extension instances.
        """
        if hasattr(obj, 'extends'):
            yield cls.build_class_extension(
                tag=obj.__class__.__name__,
                target=target,
                name=obj.extends,
                restrictions=getattr(obj, 'restrictions', {})
            )

    @classmethod
    def build_class_extension(cls, tag: str, target: Class, name: str,
        restrictions: Dict) -> Extension:
        """Create a reference extension for the target class.

        Args:
            tag: The tag name
            target: The target class instance
            name: The qualified name of the extension
            restrictions: A key-value restrictions mapping

        Returns:
            The new extension instance.
        """
        return Extension(
            tag=tag,
            type=cls.build_attr_type(target, name),
            restrictions=Restrictions(**restrictions)
        )

    @classmethod
    def build_class_attribute(cls, target: Class, obj: ElementBase,
        parent_restrictions: Restrictions):
        """Build and append a new attr to the target class.

        Args:
            target: The target class instance
            obj: The element base instance to map to an attr
            parent_restrictions: The parent element restrictions
        """
        attr = Attr(
            name=obj.name,
            types=cls.build_attr_types(target, obj),
            tag=obj.__class__.__name__,
            namespace=cls.element_namespace(obj, target.namespace),
            restrictions=parent_restrictions.clone()
        )
        target.attrs.append(attr)

    @classmethod
    def build_attr_types(cls, target: Class, obj: ElementBase) -> List[AttrType
        ]:
        """Convert the element types and inner types to an attr types.

        Args:
            target: The target class instance
            obj: The element base instance to extract the types from

        Returns:
            A list of attr type instances.
        """
        types = []
        if hasattr(obj, 'type'):
            types.append(cls.build_attr_type(target, obj.type))
        
        for inner_class in cls.build_inner_classes(obj, target.location, target.namespace):
            target.inner.append(inner_class)
            types.append(cls.build_attr_type(target, inner_class.qname, True))
        
        return types or [cls.build_attr_type(target, DataType.STRING.value)]

    @classmethod
    def build_inner_classes(cls, obj: ElementBase, location: str, namespace:
        Optional[str]) -> Iterator[Class]:
        """Find and convert anonymous types to a class instances.

        Args:
            obj: The element base instance
            location: The schema location
            namespace: The parent element namespace

        Yields:
            An iterator of class instances.
        """
        if hasattr(obj, 'inner'):
            for inner in obj.inner:
                if isinstance(inner, (SimpleType, ComplexType)):
                    yield cls.build_class(inner, "inner", location, namespace)
