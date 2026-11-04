"""The ``@mcp_tool`` decorator and argument checks. No Odoo imports.

Other modules add a tool by inheriting ``dotbd.mcp.server`` and decorating a method.
"""
from .errors import McpToolError

JSON_TYPES = {
    'string': str, 'integer': int, 'number': (int, float), 'boolean': bool,
    'array': list, 'object': dict,
}


def mcp_tool(name, description, input_schema, read_only=False, destructive=False, title=None):
    def decorator(method):
        method._mcp_tool = {
            'name': name,
            'title': title or name.replace('_', ' ').capitalize(),
            'description': description,
            'inputSchema': input_schema,
            'annotations': {'readOnlyHint': bool(read_only), 'destructiveHint': bool(destructive)},
        }
        # Tools are public names, so without this Odoo's external API could call them and skip
        # the master switch, the MCP group, the scope and the audit log.
        method._api_private = True
        return method
    return decorator


def _matches(value, type_name):
    if isinstance(value, bool):
        return type_name == 'boolean'
    if type_name == 'integer' and isinstance(value, float):
        return value.is_integer()
    expected = JSON_TYPES.get(type_name)
    return expected is None or isinstance(value, expected)


def validate_arguments(schema, arguments):
    """Check required, unknown and top-level typed arguments. Raises McpToolError."""
    if not isinstance(arguments, dict):
        raise McpToolError("'arguments' must be an object.")
    properties = schema.get('properties') or {}
    missing = [key for key in schema.get('required') or () if arguments.get(key) is None]
    if missing:
        raise McpToolError('Missing required argument(s): %s' % ', '.join(missing))
    if schema.get('additionalProperties') is False:
        unknown = sorted(str(key) for key in arguments if key not in properties)
        if unknown:
            raise McpToolError('Unknown argument(s): %s' % ', '.join(unknown))
    for key, spec in properties.items():
        value = arguments.get(key)
        if value is None or not isinstance(spec, dict):
            continue
        type_name = spec.get('type')
        if isinstance(type_name, str) and not _matches(value, type_name):
            raise McpToolError("Argument '%s' must be of type %s." % (key, type_name))
        if spec.get('enum') and value not in spec['enum']:
            raise McpToolError("Argument '%s' must be one of: %s." % (key, ', '.join(map(str, spec['enum']))))
