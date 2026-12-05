"""Restricted loader for CHAD annotation pickles (CHAD_CHECK.md). The pickles are downloaded, untrusted data: this
unpickler accepts only NumPy array types and plain containers, so loading cannot run code. Never use pickle.load on
them.

    from chad_safe import load
"""
import collections
import pickle
import sys
from pathlib import Path

import numpy as np

ALLOWED = {("numpy.core.multiarray", "_reconstruct"), ("numpy._core.multiarray", "_reconstruct"),
           ("numpy", "ndarray"), ("numpy", "dtype"), ("numpy.core.multiarray", "scalar"),
           ("numpy._core.multiarray", "scalar"), ("builtins", "dict"), ("builtins", "list"),
           ("collections", "OrderedDict"), ("numpy.core.numeric", "_frombuffer"), ("numpy._core.numeric", "_frombuffer")}


class Safe(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) not in ALLOWED:
            raise pickle.UnpicklingError(f"refused: {module}.{name}")
        return super().find_class(module, name)


def load(p):
    with open(p, "rb") as f:
        return Safe(f).load()

