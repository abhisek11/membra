"""Built-in detectors and plugin discovery."""
from __future__ import annotations

import logging
from importlib.metadata import entry_points

from .base import Detector, Rule, ScanContext
from .classifier import ClassifierDetector
from .command import CommandDetector
from .exploit import ExploitDetector
from .injection import InjectionDetector
from .network import NetworkDetector
from .paths import PathDetector
from .pii import PIIDetector
from .poisoning import ToolPoisoningDetector
from .secrets import SecretDetector
from .unicode import HiddenTextDetector

BUILTIN = (
    InjectionDetector, HiddenTextDetector, ToolPoisoningDetector, SecretDetector,
    PIIDetector, CommandDetector, PathDetector, NetworkDetector, ExploitDetector,
)

__all__ = ["Detector", "Rule", "ScanContext", "ClassifierDetector", "default_detectors",
           *[c.__name__ for c in BUILTIN]]


def plugin_detectors() -> "list[Detector]":
    """Instantiate detectors advertised under the ``membra.detectors`` group."""
    found: "list[Detector]" = []
    for ep in entry_points(group="membra.detectors"):
        try:
            found.append(ep.load()())
        except Exception:  # a broken plugin must be visible, not fatal
            logging.getLogger("membra").exception("could not load detector plugin %r", ep.name)
    return found


def default_detectors(plugins: bool = True) -> "list[Detector]":
    detectors = [cls() for cls in BUILTIN]
    return detectors + (plugin_detectors() if plugins else [])
