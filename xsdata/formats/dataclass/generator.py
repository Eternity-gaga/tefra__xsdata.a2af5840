import importlib
import pkgutil
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterator, List, Optional

from jinja2 import Environment, FileSystemLoader

from xsdata.codegen.exceptions import CodegenError
from xsdata.codegen.models import Class, Import
from xsdata.codegen.resolver import DependenciesResolver
from xsdata.formats.dataclass.filters import Filters
from xsdata.formats.mixins import AbstractGenerator, GeneratorResult
from xsdata.logger import logger
from xsdata.models.config import GeneratorConfig


class DataclassGenerator(AbstractGenerator):
    """Python dataclasses code generator.

    Args:
        config: The generator config instance

    Attributes:
        env: The jinja2 environment instance
        filters: The template filters instance
    """
    __slots__ = 'env', 'filters', 'ruff_config'
    package_template = 'package.jinja2'
    module_template = 'module.jinja2'
    enum_template = 'enum.jinja2'
    service_template = 'service.jinja2'
    class_template = 'class.jinja2'

    def __init__(self, config: GeneratorConfig):
        """Initialize the generator with configuration."""
        self.env = Environment(
            loader=FileSystemLoader(self.get_template_paths()),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )
        self.filters = self.init_filters(config)
        self.env.filters.update(self.filters.get_filters())
        self.ruff_config = config.output.ruff

    @classmethod
    def get_template_paths(cls) -> List[str]:
        """Return a list of template paths to feed the jinja2 loader."""
        paths = []
        package = sys.modules[cls.__module__].__package__
        if package:
            module = importlib.import_module(package)
            paths.append(str(Path(module.__file__).parent))
        return paths

    def render(self, classes: List[Class]) -> Iterator[GeneratorResult]:
        """Render the given classes to python packages and modules."""
        resolver = DependenciesResolver(classes)
        packages = resolver.group_by_package()

        for module, group in packages.items():
            package_path = Path(module.replace(".", "/"))
            filename = package_path / "__init__.py"
            yield GeneratorResult(
                filename=filename,
                title=module,
                source=self.render_package(group, module, filename),
            )

            for cls in group:
                filename = package_path / f"{self.module_name(cls.name)}.py"
                yield GeneratorResult(
                    filename=filename,
                    title=f"{module}.{cls.name}",
                    source=self.render_module(resolver, [cls], filename),
                )

    def validate_imports(self):
        """Recursively import all generated packages."""
        package = sys.modules[self.__class__.__module__].__package__
        if package:
            module = importlib.import_module(package)
            for _, name, _ in pkgutil.walk_packages([str(Path(module.__file__).parent)]):
                importlib.import_module(f"{package}.{name}")

    def render_package(self, classes: List[Class], module: str, filename: Path) -> str:
        """Render the package for the given classes."""
        imports = set()
        for cls in classes:
            imports.add(f"from .{self.module_name(cls.name)} import {cls.name}")

        source = self.env.get_template(self.package_template).render(
            imports=sorted(imports),
            module=module,
            classes=classes,
        )
        return self.ruff_code(source, filename)

    def render_module(self, resolver: DependenciesResolver, classes: List[Class], filename: Path) -> str:
        """Render the module for the given classes."""
        imports = resolver.resolve_imports(classes[0])
        source = self.env.get_template(self.module_template).render(
            imports=imports,
            classes=self.render_classes(classes, None),
        )
        return self.ruff_code(source, filename)

    def render_classes(self, classes: List[Class], module_namespace: Optional[str]) -> str:
        """Render the classes source code in a module."""
        output = []
        for cls in classes:
            if cls.is_enumeration:
                template = self.enum_template
            elif cls.is_service:
                template = self.service_template
            else:
                template = self.class_template

            output.append(self.env.get_template(template).render(
                obj=cls,
                module_namespace=module_namespace,
            ))

        return "\n\n".join(output)

    def module_name(self, name: str) -> str:
        """Convert the given module name to safe snake case."""
        name = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
        return name.lower()

    def package_name(self, name: str) -> str:
        """Convert the given package name to safe snake case."""
        return self.module_name(name)

    @classmethod
    def ensure_packages(cls, package: Path) -> Iterator[GeneratorResult]:
        """Ensure __init__.py files exists recursively in the package."""
        for path in package.rglob("*/"):
            if path.is_dir() and not (path / "__init__.py").exists():
                init_file = path / "__init__.py"
                yield GeneratorResult(
                    filename=init_file,
                    title=str(init_file),
                    source="",
                )

    @classmethod
    def init_filters(cls, config: GeneratorConfig) -> Filters:
        """Initialize the filters instance by the generator configuration."""
        return Filters(config)

    def ruff_code(self, src_code: str, file_path: Path) -> str:
        """Run ruff format on the src code."""
        if not self.ruff_config.enabled:
            return src_code

        try:
            result = subprocess.run(
                ["ruff", "format", "--stdin-filename", str(file_path)],
                input=src_code.encode(),
                capture_output=True,
                check=True,
            )
            return result.stdout.decode()
        except subprocess.CalledProcessError as e:
            logger.warning(f"Failed to format code: {e.stderr.decode()}")
            return src_code
        except FileNotFoundError:
            logger.warning("ruff not found, skipping code formatting")
            return src_code

    @classmethod
    def code_excerpt(cls, details: str, src_code: str) -> str:
        """Extract source code excerpt from the error details message."""
        lines = src_code.splitlines()
        match = re.search(r"line (\d+)", details)
        if match:
            line_no = int(match.group(1))
            start = max(0, line_no - 3)
            end = min(len(lines), line_no + 2)
            return "\n".join(lines[start:end])
        return src_code
