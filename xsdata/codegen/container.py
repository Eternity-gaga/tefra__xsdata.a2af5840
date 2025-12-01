from typing import Callable, Dict, Iterator, List, Optional

from xsdata.codegen.handlers import (
    AddAttributeSubstitutions,
    CalculateAttributePaths,
    CreateCompoundFields,
    CreateWrapperFields,
    DesignateClassPackages,
    DetectCircularReferences,
    DisambiguateChoices,
    FilterClasses,
    FlattenAttributeGroups,
    FlattenClassExtensions,
    MergeAttributes,
    ProcessAttributeTypes,
    ProcessMixedContentClass,
    RenameDuplicateAttributes,
    RenameDuplicateClasses,
    ResetAttributeSequenceNumbers,
    ResetAttributeSequences,
    SanitizeAttributesDefaultValue,
    SanitizeEnumerationClass,
    UnnestInnerClasses,
    UpdateAttributesEffectiveChoice,
    VacuumInnerClasses,
    ValidateAttributesOverrides,
    ValidateReferences,
)
from xsdata.codegen.mixins import ContainerInterface
from xsdata.codegen.models import Class, Status
from xsdata.codegen.stopwatch import stopwatch
from xsdata.codegen.utils import ClassUtils
from xsdata.codegen.validator import ClassValidator
from xsdata.models.config import GeneratorConfig
from xsdata.utils import collections
from xsdata.utils.constants import return_true


class Steps:
    """Process steps."""

    UNGROUP = 10
    FLATTEN = 20
    SANITIZE = 30
    RESOLVE = 40
    CLEANUP = 50
    FINALIZE = 60


class ClassContainer(ContainerInterface):
    """A class list wrapper with an easy access api.

    Args:
        config: The generator configuration instance

    Attributes:
        processors: A step-processors mapping
        data: The class qname map
        step: The current process step
    """
    __slots__ = 'processors', 'step', 'data'

    def __init__(self, config: GeneratorConfig):
        """Initialize the container and all the class processors.

        The order of the steps and the processors is the secret
        recipe of the xsdata code generator.

        Args:
            config: The generator configuration instance
        """
        self.processors = {
            Steps.UNGROUP: [
                UnnestInnerClasses(),
                FlattenAttributeGroups(),
                CreateWrapperFields(),
                CreateCompoundFields(),
            ],
            Steps.FLATTEN: [
                FlattenClassExtensions(),
                VacuumInnerClasses(),
                ValidateReferences(),
                ValidateAttributesOverrides(),
            ],
            Steps.SANITIZE: [
                SanitizeAttributesDefaultValue(),
                SanitizeEnumerationClass(),
                ProcessAttributeTypes(),
                ProcessMixedContentClass(),
                RenameDuplicateAttributes(),
                ResetAttributeSequences(),
                ResetAttributeSequenceNumbers(),
                UpdateAttributesEffectiveChoice(),
                DisambiguateChoices(),
            ],
            Steps.RESOLVE: [
                AddAttributeSubstitutions(),
                CalculateAttributePaths(),
                MergeAttributes(),
                RenameDuplicateClasses(),
                DetectCircularReferences(),
            ],
            Steps.CLEANUP: [
                ClassValidator(),
            ],
            Steps.FINALIZE: [
                DesignateClassPackages(),
                FilterClasses(config),
            ],
        }
        self.step = 0
        self.data = collections.defaultdict(list)

    def __iter__(self) -> Iterator[Class]:
        """Yield an iterator for the class map values."""
        for classes in self.data.values():
            yield from classes

    def find(self, qname: str, condition: Callable = return_true) -> Optional[Class]:
        """Find class that matches the given qualified name and condition callable.

        Classes are allowed to have the same qualified name, e.g. xsd:Element
        extending xsd:ComplexType with the same name, you can provide and additional
        callback to filter the classes like the tag.

        Args:
            qname: The qualified name of the class
            condition: A user callable to filter further

        Returns:
            A class instance or None if no match found.
        """
        for item in self.data.get(qname, []):
            if condition(item):
                return item
        return None

    def find_inner(self, source: Class, qname: str) -> Class:
        """Search by qualified name for a specific inner class or fail.

        Args:
            source: The source class to search for the inner class
            qname: The qualified name of the inner class to look up

        Returns:
            The inner class instance

        Raises:
            CodeGenerationError: If the inner class is not found.
        """
        for inner in source.inner:
            if inner.qname == qname:
                return inner
            try:
                return self.find_inner(inner, qname)
            except ValueError:
                continue
        raise ValueError(f"Inner class not found: {qname}")

    def first(self, qname: str) -> Class:
        """Return the first class that matches the qualified name.

        Args:
            qname: The qualified name of the class

        Returns:
            The first matching class

        Raises:
            KeyError: If no class matches the qualified name
        """
        if qname not in self.data or not self.data[qname]:
            raise KeyError(f"Class not found: {qname}")
        return self.data[qname][0]

    def process(self):
        """Run the processor and filter steps."""
        for step in sorted(self.processors):
            self.process_classes(step)
        self.designate_classes()
        self.filter_classes()

    def validate_classes(self):
        """Merge redefined classes."""
        ClassUtils.merge_redefined_classes(self)

    def process_classes(self, step: int):
        """Run the given step processors for all classes.

        Args:
            step: The step reference number
        """
        self.step = step
        for processor in self.processors.get(step, []):
            with stopwatch(processor.__class__.__name__):
                processor.process(self)

    def process_class(self, target: Class, step: int):
        """Run the step processors for the given class.

        Process recursively any inner classes as well.

        Args:
            target: The target class to process
            step: The step reference number
        """
        for processor in self.processors.get(step, []):
            processor.process_class(self, target)

        for inner in target.inner:
            self.process_class(inner, step)

    def designate_classes(self):
        """Designate the final class names, packages and modules."""
        DesignateClassPackages().process(self)

    def filter_classes(self):
        """Filter the classes to be generated."""
        for classes in self.data.values():
            for item in classes:
                if item.status == Status.RAW:
                    item.status = Status.FLATTENED

    def remove_groups(self):
        """Remove xs:groups and xs:attributeGroups from the container."""
        for classes in list(self.data.values()):
            for item in list(classes):
                if item.is_group:
                    self.remove(item)

    def add(self, item: Class):
        """Add class item to the container.

        Args:
            item: The class instance to add
        """
        self.data[item.qname].append(item)

    def remove(self, *items: Class):
        """Safely remove classes from the container.

        Args:
            items: The classes to remove
        """
        for item in items:
            if item.qname in self.data:
                try:
                    self.data[item.qname].remove(item)
                except ValueError:
                    pass

    def reset(self, item: Class, qname: str):
        """Update the given class qualified name.

        Args:
            item: The target class instance to update
            qname: The new qualified name of the class
        """
        self.remove(item)
        item.qname = qname
        self.add(item)

    def set(self, items: List[Class]):
        """Set the list of classes to the container.

        Args:
            items: The list of classes
        """
        self.data.clear()
        self.extend(items)

    def extend(self, items: List[Class]):
        """Add a list of classes to the container.

        Args:
            items: The list of class instances to add
        """
        for item in items:
            self.add(item)
