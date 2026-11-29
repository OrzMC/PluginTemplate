#!/usr/bin/env python3
"""Run the shared isolated smoke harness against the latest stable Folia 26.3 build."""

import os
from pathlib import Path
import runpy

os.environ["PLUGIN_TEMPLATE_SERVER_PROJECT"] = "folia"
runpy.run_path(str(Path(__file__).with_name("smoke-paper.py")), run_name="__main__")
