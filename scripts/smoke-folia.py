#!/usr/bin/env python3
"""Run the shared isolated smoke harness against the latest stable Folia 26.3 build."""

from pathlib import Path
import runpy

namespace = runpy.run_path(str(Path(__file__).with_name("smoke-paper.py")), run_name="smoke_folia")
namespace["PROJECT"] = "folia"
namespace["DEFAULT_BUILD"] = None
namespace["DEFAULT_SHA256"] = None
namespace["main"]()
