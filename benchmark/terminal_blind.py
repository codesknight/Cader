"""Compatibility imports for the shared cader_mcp.terminal_blind implementation."""

# Archived P3.62/63 replay scripts also inspect the measured row support.
from cader_mcp.terminal_blind import _aligned, _anchors, _profile, _tips, diagnose

__all__ = ["_aligned", "_anchors", "_profile", "_tips", "diagnose"]
