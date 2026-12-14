"""Show the installed version after any automatic update."""

from pathlib import Path

from pkg.manifest import read_manifest
from pkg.update.__main__ import CYAN, RESET, automatic


root = Path.cwd()
status = "enabled" if automatic(root) else "disabled"
print(f"{CYAN}==>{RESET} TurtleBot setup v{read_manifest(root).version}")
print(f"{CYAN}==>{RESET} Auto-update: {status}")
