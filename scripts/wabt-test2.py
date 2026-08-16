#!/usr/bin/env python3
"""Try the Wabt wrapper API and inspect what binaries it ships."""
import inspect
import os
import sys

from wabt.wabt import Wabt

print([m for m in dir(Wabt) if not m.startswith("_")])
src = inspect.getsource(Wabt)
print(src[:1500])

pkg_dir = os.path.dirname(Wabt.__module__ and os.path.abspath(inspect.getfile(Wabt)))
print("pkg dir:", pkg_dir)
for root, dirs, files in os.walk(pkg_dir):
    for f in files:
        print(" ", os.path.join(root, f))
