class McpToolError(Exception):
    """A tool failure the AI can read and correct."""


class McpDenied(McpToolError):
    """The MCP rules refused this call. Logged as a denial, not an error."""
