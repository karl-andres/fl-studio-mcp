"""Pattern and playlist track tools for FL Studio."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastmcp import FastMCP


def register_arrangement_tools(mcp: FastMCP) -> None:
    """Register pattern and playlist track tools with the MCP server."""
    from fl_studio_mcp.utils.connection import get_connection

    def call(action: str, **params) -> dict:
        result = get_connection().send_command(action, params)
        return result if result.get("success") else {"error": result.get("error", "Unknown error")}

    @mcp.tool()
    def fl_get_patterns() -> dict:
        """List all patterns with their name and color (hex)."""
        return call("patterns.getAll")

    @mcp.tool()
    def fl_set_pattern(pattern: int, name: str, red: int, green: int, blue: int) -> dict:
        """Set the name and color of a pattern.

        Args:
            pattern: Pattern number (1-based)
            name: New name for the pattern
            red: Red component (0-255)
            green: Green component (0-255)
            blue: Blue component (0-255)
        """
        return call("patterns.set", index=pattern, name=name, r=red, g=green, b=blue)

    @mcp.tool()
    def fl_get_active_pattern() -> dict:
        """Get the currently active pattern: its number, name, color (hex) and the pattern count."""
        return call("patterns.getActive")

    @mcp.tool()
    def fl_select_pattern(pattern: int) -> dict:
        """Activate an existing pattern, so notes and step sequencing edit it.

        Args:
            pattern: Pattern number (1-based)
        """
        return call("patterns.select", index=pattern)

    @mcp.tool()
    def fl_create_pattern(
        name: str | None = None,
        red: int | None = None,
        green: int | None = None,
        blue: int | None = None,
        pattern: int | None = None,
    ) -> dict:
        """Create a new pattern and make it active.

        By default the new pattern goes into the first free slot after the
        patterns the project already uses.

        Args:
            name: Optional name for the new pattern
            red: Red component (0-255) of the pattern color
            green: Green component (0-255) of the pattern color
            blue: Blue component (0-255) of the pattern color
            pattern: Optional explicit pattern number to create (1-based)
        """
        params: dict = {}
        if pattern is not None:
            params["index"] = pattern
        if name is not None:
            params["name"] = name
        if red is not None and green is not None and blue is not None:
            params.update(r=red, g=green, b=blue)
        return call("patterns.create", **params)

    @mcp.tool()
    def fl_clone_pattern(pattern: int | None = None, name: str | None = None) -> dict:
        """Clone a pattern and make the clone active (FL Studio 24 / API v25 or newer).

        Args:
            pattern: Pattern number to clone (1-based). Defaults to the active pattern
            name: Optional name for the clone
        """
        params: dict = {}
        if pattern is not None:
            params["index"] = pattern
        if name is not None:
            params["name"] = name
        return call("patterns.clone", **params)

    @mcp.tool()
    def fl_get_playlist_tracks() -> dict:
        """List playlist tracks that have a custom name, with name and color (hex)."""
        return call("playlist.getTracks")

    @mcp.tool()
    def fl_set_playlist_track(track: int, name: str, red: int, green: int, blue: int) -> dict:
        """Set the name and color of a playlist track.

        Args:
            track: Playlist track number (1-based)
            name: New name for the track
            red: Red component (0-255)
            green: Green component (0-255)
            blue: Blue component (0-255)
        """
        return call("playlist.setTrack", index=track, name=name, r=red, g=green, b=blue)
