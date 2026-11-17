"""
Standalone test harness -- calls the MCP tool functions directly as plain Python,
bypassing the MCP protocol layer entirely. @server.tool() registers a function but
returns it unmodified, so this exercises the exact same code the MCP runtime would
call. Run this after any change to server.py/solidworks_com.py, against the
real running SolidWorks instance, before trusting the MCP server wiring.
"""

import json

import server

print("=== get_feature_tree ===")
tree = server.get_feature_tree()
for node in tree:
    print(f"  {node['name']}  [{node['type']}]")
print(f"  ({len(tree)} nodes)")

print("\n=== get_equations ===")
eqs = server.get_equations()
for e in eqs:
    print(f"  [{e['index']}] {e['text']}  (value={e['value']}, driven={e['is_driven_dimension']})")

print("\n=== propose_equation_change (Fillet -> 12mm) ===")
proposal = server.propose_equation_change("Fillet", "12mm")
print(json.dumps(proposal, indent=2))

print("\n=== apply_equation_change WITHOUT confirmed (should raise ToolError) ===")
try:
    server.apply_equation_change("Fillet", "12mm", confirmed=False)
    print("  FAIL: did not raise")
except Exception as e:
    print(f"  OK, raised as expected: {type(e).__name__}: {e}")

print("\n=== apply_equation_change WITH confirmed=True ===")
result = server.apply_equation_change("Fillet", "12mm", confirmed=True)
print(json.dumps(result, indent=2))

print("\n=== reverting Fillet back to 10mm ===")
revert = server.apply_equation_change("Fillet", "10mm", confirmed=True)
print(json.dumps(revert, indent=2))
