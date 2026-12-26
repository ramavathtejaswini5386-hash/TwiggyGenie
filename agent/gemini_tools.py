
from google.genai import types


def clean_schema(schema: dict) -> dict:
    """Convert MCP JSON schema into Gemini-compatible JSON schema."""

    if not isinstance(schema, dict):
        return {}

    result = {}

    # Remove nullable anyOf wrappers and retain the actual data type.
    if "anyOf" in schema:
        choices = schema["anyOf"]
        actual = next(
            (item for item in choices if item.get("type") != "null"),
            {}
        )
        return clean_schema(actual)

    for key in ("type", "description", "enum", "required"):
        if key in schema:
            result[key] = schema[key]

    if "properties" in schema:
        result["properties"] = {
            name: clean_schema(value)
            for name, value in schema["properties"].items()
        }

    if "items" in schema:
        result["items"] = clean_schema(schema["items"])

    return result


def build_gemini_tools(mcp_tools):
    """Build Gemini function declarations from discovered MCP tools."""

    declarations = []

    for tool in mcp_tools:
        schema = clean_schema(tool.inputSchema)

        declaration = types.FunctionDeclaration(
            name=tool.name,
            description=tool.description or f"Execute {tool.name}",
            parameters_json_schema=schema
        )

        declarations.append(declaration)

    return [
        types.Tool(function_declarations=declarations)
    ]
