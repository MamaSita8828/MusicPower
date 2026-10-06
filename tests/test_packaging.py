"""Guard the mutually exclusive cv2 wheel providers in project metadata."""

from pathlib import Path
import tomllib

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name


def test_project_declares_exact_pyside6_as_direct_dependency() -> None:
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as source:
        dependencies = tomllib.load(source)["project"]["dependencies"]
    assert "PySide6==6.11.2" in dependencies


def test_project_declares_one_gui_opencv_4_provider() -> None:
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as source:
        project = tomllib.load(source)["project"]
    declared = list(project["dependencies"])
    for extra in project.get("optional-dependencies", {}).values():
        declared.extend(extra)
    requirements = [Requirement(value) for value in declared]
    provider_names = {
        "opencv-python", "opencv-contrib-python",
        "opencv-python-headless", "opencv-contrib-python-headless",
    }
    providers = {
        canonicalize_name(requirement.name)
        for requirement in requirements
        if canonicalize_name(requirement.name) in provider_names
    }
    assert len(providers) == 1, f"Declare exactly one cv2 provider, found {sorted(providers)}"
    assert providers == {"opencv-contrib-python"}, "Use the GUI provider required by MediaPipe"
    contrib = next(value for value in requirements if canonicalize_name(value.name) in providers)
    assert contrib.specifier == SpecifierSet(">=4,<5")
