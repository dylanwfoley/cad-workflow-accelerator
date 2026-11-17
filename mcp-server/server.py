"""
CAD Workflow Accelerator MCP server -- SolidWorks, via pywin32.

Exposes feature tree read and equation read/edit on the ACTIVE document as MCP tools, so an agent calls SolidWorks directly instead
of writing a macro for a human to paste and run. See references/solidworks-patterns.md
for the COM connection details this relies on, and SKILL.md for the edit policy and the
approval requirement this file implements in apply_equation_change.

Run: python server.py   (stdio transport)
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import solidworks_com as sw

server = MCPServer(
    name="cad-workflow-accelerator",
    instructions=(
        "Read and edit SolidWorks models through the API. "
        "apply_equation_change mutates the model and REQUIRES that the calling agent "
        "has already gotten explicit user approval in chat before setting confirmed=True; "
        "propose it and show current vs proposed value first."
    ),
)


@server.tool(annotations={"readOnlyHint": True} )
def get_feature_tree() -> list[dict]:
    """List every node in the feature tree (name and type), in order.
    Includes non-geometric folders (Equations, Material, Annotations, etc.) --
    filter by the 'type' field, not by position in the list."""
    conn = sw.connect()
    return checks_safe(lambda: sw.get_feature_tree(conn))


@server.tool(annotations={"readOnlyHint": True})
def get_equations() -> list[dict]:
    """List every equation/global variable, with its parsed name, right-hand side,
    current value (in the DOCUMENT'S DISPLAY UNITS, not necessarily meters), and
    whether it's a named global (e.g. 'R') or a driven dimension (e.g. 'D1@Sketch2')."""
    conn = sw.connect()
    equations = sw.get_equations(conn)
    return [
        {
            "index": e.index,
            "name": e.name,
            "rhs": e.rhs,
            "value": e.value,
            "text": e.text,
            "is_driven_dimension": e.is_driven_dimension,
        }
        for e in equations
    ]


@server.tool(annotations={"readOnlyHint": True})
def propose_equation_change(name: str, new_value_text: str) -> dict:
    """Read-only preview of an equation edit -- does NOT modify the model. Shows the
    current text/value and what the proposed text would be, so the calling agent can
    show the user a concrete before/after and get explicit approval BEFORE calling
    apply_equation_change with confirmed=True.

    Args:
        name: the equation's variable name, e.g. "Fillet" (not "D1@Fillet1").
        new_value_text: the new value INCLUDING units, e.g. "10mm". Units are written
            explicitly to avoid the mm-vs-meters ambiguity on the read path
            (EquationMgr.Value returns document display units, not meters).
    """
    conn = sw.connect()
    equations = sw.get_equations(conn)
    try:
        target = sw.find_equation(equations, name)
    except sw.NoSuchEquationError as e:
        raise ToolError(str(e)) from e

    proposed_text = f'"{name}"= {new_value_text}{target.comment}'
    return {
        "name": name,
        "current_text": target.text,
        "current_value": target.value,
        "proposed_text": proposed_text,
        "note": "This is a preview only. Nothing has been changed. Get explicit user "
        "approval, then call apply_equation_change with confirmed=True.",
    }


@server.tool(annotations={"destructiveHint": True, "idempotentHint": False})
def apply_equation_change(name: str, new_value_text: str, confirmed: bool = False) -> dict:
    """Set an equation's value and rebuild the model. MUTATES THE PART.

    Do not call this without first calling propose_equation_change and getting the
    user's explicit approval in chat for the exact change shown. confirmed=True is a
    hard requirement, not a formality -- calling this speculatively or "to see what
    happens" is exactly the failure mode it exists to prevent.

    Args:
        name: the equation's variable name, e.g. "Fillet".
        new_value_text: the new value including units, e.g. "10mm".
        confirmed: must be True. Set it only after the user has explicitly approved
            this exact change in chat.
    """
    if not confirmed:
        raise ToolError(
            "confirmed=True is required, and must only be set after the user has "
            "explicitly approved this exact change in chat. Call propose_equation_change "
            "first to show them the current vs. proposed value."
        )

    conn = sw.connect()
    try:
        return sw.set_equation_value(conn, name, new_value_text)
    except sw.NoSuchEquationError as e:
        raise ToolError(str(e)) from e


def checks_safe(fn):
    try:
        return fn()
    except sw.NoActiveDocumentError as e:
        raise ToolError(str(e)) from e


if __name__ == "__main__":
    server.run(transport="stdio")
