"""Project file tools for FL Studio."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastmcp import FastMCP

# pyflp 2.2.1 cannot read FL Studio 2024+ files; this pins the fix from PyFLP PR #208.
PYFLP = "pyflp @ git+https://github.com/thereisnotime/PyFLP@63b4eb484098c4550d32053fe847416c00d401ef"
READER = Path(__file__).parent.parent / "flp_reader.py"


def register_project_tools(mcp: FastMCP) -> None:
    """Register project file tools with the MCP server."""

    @mcp.tool()
    def fl_read_project(path: str) -> dict:
        """Read a saved FL Studio project (.flp): notes per channel in each pattern, and clips per playlist track.

        FL's live scripting cannot say which channel a pattern's notes belong to, or what is on
        each playlist track, but the saved file can. It reflects the last save, so save first.

        Args:
            path: A .flp file, or a project folder (its newest .flp, including Backup autosaves)
        """
        cmd = ["uv", "run", "--no-project", "--python", "3.11", "--with", PYFLP]
        cmd += ["python", "-I", str(READER), path]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if run.returncode:
            return {"error": run.stderr.strip().splitlines()[-1]}
        return json.loads(run.stdout)
