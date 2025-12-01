from xsdata.codegen.mixins import HandlerInterface
from xsdata.codegen.models import Attr, Class, get_restriction_sequence
from xsdata.utils import collections


class ResetAttributeSequences(HandlerInterface):
    """Inspect a class for non-repeatable choices and unset the sequence number."""
    __slots__ = ()

    def process(self, target: Class):
        """Process entrypoint for classes.

        Reset Cases:
            - A sequence only contains one attr
            - The sequence includes attrs with max_occurs==1

        Args:
            target: The target class instance
        """
        groups = collections.group_by(target.attrs, key=lambda x: x.sequence)
        for sequence, attrs in groups.items():
            if sequence is None:
                continue

            if len(attrs) == 1:
                attrs[0].sequence = None
            elif any(not self.is_repeatable_sequence(attr) for attr in attrs):
                for attr in attrs:
                    attr.sequence = None

    @classmethod
    def is_repeatable_sequence(cls, attr: Attr) -> bool:
        """Determine if the given attr is repeatable.

        Repeatable means max_occurs > 1

        Args:
            attr: The attr instance

        Returns:
            The bool result
        """
        restriction = get_restriction_sequence(attr.restrictions)
        return restriction is not None and restriction.max_occurs is not None and restriction.max_occurs > 1
