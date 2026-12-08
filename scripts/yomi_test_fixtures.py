"""Stable Sudachi input for annotation behavior tests."""

from functools import cache
from importlib.metadata import version
from unittest.mock import patch

from sudachipy import Config, Dictionary, SplitMode

from yomi_lexicon import GENERATED
from yomi_segmentation import prepare_annotation
from yomi_sudachi_core import annotation_system_dictionary


@cache
def fixed_sudachi_dictionary():
    for package, expected in (("SudachiPy", "0.6.11"), ("SudachiDict-core", "20260428")):
        installed = version(package)
        if installed != expected:
            raise RuntimeError(f"Sudachi behavior tests require {package}=={expected}; installed {installed}")
    system = annotation_system_dictionary(GENERATED)
    return Dictionary(dict=str(system), config=Config(user=[]))


def prepare_fixed_annotation(text):
    """Run annotation rules with no entries or joins learned through review."""
    tokenizer = fixed_sudachi_dictionary().create()
    with (patch("yomi_segmentation.approved_boundary_joins", return_value=()),
          patch("yomi_boundary_joins.dictionary_join_index", return_value={})):
        return prepare_annotation(text, lambda source: tokenizer.tokenize(source, SplitMode.B))
