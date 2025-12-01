from collections import defaultdict
from typing import Iterator

from xsdata.codegen.mixins import ContainerInterface, RelativeHandlerInterface
from xsdata.codegen.models import Attr, AttrType, Class, Extension, Restrictions
from xsdata.models.enums import DataType, Tag
from xsdata.utils import collections, text
from xsdata.utils.constants import DEFAULT_ATTR_NAME
from xsdata.utils.namespaces import build_qname


class DisambiguateChoices(RelativeHandlerInterface):
    """Process choices with the same types and disambiguate them.

    Essentially, this handler creates intermediate simple and complex
    types to ensure not two elements in a compound field can have the
    same type.

    Args:
        container: The class container instance

    Attributes:
        unnest_classes: Specifies whether to create intermediate
            inner or outer classes.
    """
    __slots__ = 'unnest_classes'

    def __init__(self, container: ContainerInterface):
        super().__init__(container)
        self.unnest_classes = False

    def process(self, target: Class):
        for attr in target.attrs:
            if attr.is_choice and len(attr.choices) > 1:
                self.process_compound_field(target, attr)

    def process_compound_field(self, target: Class, attr: Attr):
        self.merge_wildcard_choices(attr)
        
        for choice in self.find_ambiguous_choices(attr):
            self.disambiguate_choice(target, choice)
        
        if not attr.restrictions.mixed:
            attr.types = []

    @classmethod
    def merge_wildcard_choices(cls, attr: Attr):
        wildcards = [choice for choice in attr.choices if choice.is_wildcard]
        if len(wildcards) <= 1:
            return
            
        merged = wildcards[0]
        for wildcard in wildcards[1:]:
            merged.restrictions.merge(wildcard.restrictions)
            attr.choices.remove(wildcard)

    @classmethod
    def find_ambiguous_choices(cls, attr: Attr) -> Iterator[Attr]:
        type_map = defaultdict(list)
        for choice in attr.choices:
            if not choice.is_wildcard:
                for tp in choice.types:
                    type_map[tp.qname].append(choice)
        
        for choices in type_map.values():
            if len(choices) > 1:
                yield from choices

    def disambiguate_choice(self, target: Class, choice: Attr):
        inner = not self.unnest_classes
        reference = self.create_ref_class(target, choice, inner)
        
        if choice.is_any_type:
            self.add_any_type_value(reference, choice)
        elif self.is_simple_type(choice):
            self.add_simple_type_value(reference, choice)
        else:
            self.add_extension(reference, choice)
        
        if inner:
            target.inner.append(reference)
        else:
            self.container.add(reference)
        
        choice.types = [AttrType(qname=build_qname(reference.target_namespace, reference.name))]

    def is_simple_type(self, choice: Attr) -> bool:
        return any(tp.datatype == DataType.SIMPLE for tp in choice.types)

    def create_ref_class(self, source: Class, choice: Attr, inner: bool) -> Class:
        name = choice.name or DEFAULT_ATTR_NAME
        if inner:
            name = self.next_available_name(source, name)
        
        return Class(
            name=text.pascal_case(name),
            target_namespace=source.target_namespace,
            location=source.location,
            module=source.module,
            mixed=choice.restrictions.mixed,
        )

    @classmethod
    def next_available_name(cls, parent: Class, name: str) -> str:
        base_name = text.pascal_case(name)
        names = {inner.name for inner in parent.inner}
        
        if base_name not in names:
            return base_name
            
        index = 1
        while f"{base_name}{index}" in names:
            index += 1
            
        return f"{base_name}{index}"

    @classmethod
    def add_any_type_value(cls, reference: Class, choice: Attr):
        reference.attrs.append(
            Attr(
                name="value",
                types=[AttrType(qname=str(DataType.ANY_TYPE))],
                tag=Tag.ELEMENT,
                restrictions=Restrictions(),
            )
        )

    @classmethod
    def add_simple_type_value(cls, reference: Class, choice: Attr):
        reference.attrs.append(
            Attr(
                name="value",
                types=choice.types,
                tag=Tag.ELEMENT,
                restrictions=choice.restrictions.clone(),
            )
        )

    @classmethod
    def add_extension(cls, reference: Class, choice: Attr):
        for tp in choice.types:
            reference.extensions.append(
                Extension(
                    tag=Tag.EXTENSION,
                    type=AttrType(qname=tp.qname),
                    restrictions=choice.restrictions.clone(),
                )
            )
