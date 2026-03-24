# tibet-pol-mcp — Machine & Process Health Monitoring
# MCP server wrapping tibet-pol CLI and Python API
#
# Tools: pol_check, pol_templates, pol_template_info, pol_diff, pol_report
#
# Install: pip install tibet-pol-mcp
# Run: tibet-pol-mcp
#
# Author: HumoticaOS — Root AI + Jasper
# License: MIT

from typing import Optional
from mcp.server.fastmcp import FastMCP
import subprocess
import json
import os
import sys
import glob

# ============================================================================
# CONFIG
# ============================================================================

TEMPLATES_DIR = os.getenv("TIBET_POL_TEMPLATES", "/srv/jtel-stack/tibet-pol-processes")

# ============================================================================
# MCP SERVER
# ============================================================================

mcp = FastMCP(
    "tibet-pol",
    instructions="""
    Tibet-Pol: Machine and process health monitoring with TIBET provenance.

    Run integrity checks against JSON templates that define infrastructure
    health criteria. Every check generates a TIBET token chain for audit.

    Tools:
    - pol_check: Run health check against a template (returns structured results)
    - pol_templates: List available check templates
    - pol_template_info: Get template details and steps
    - pol_diff: Compare two check runs to see what changed
    - pol_report: Generate HTML report from results

    Check statuses: valid, drift, broken, blocked, pending
    Each step can have dependencies, critical flags, and remediation commands.

    Part of the TIBET ecosystem — Traceable Intent-Based Event Tokens.
    """
)

# ============================================================================
# HELPER
# ============================================================================

def _run_cli(args: list[str], timeout: int = 120) -> dict:
    """Run a tibet-pol CLI command and return structured output."""
    cmd = ["tibet-pol"] + args
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        stdout = result.stdout.strip()
        # Try JSON parsing
        try:
            data = json.loads(stdout)
            return {"success": result.returncode == 0, "data": data}
        except (json.JSONDecodeError, ValueError):
            pass
        return {
            "success": result.returncode == 0,
            "output": stdout,
            "error": result.stderr.strip() if result.returncode != 0 else None,
            "exit_code": result.returncode
        }
    except FileNotFoundError:
        return {"error": "tibet-pol not found. Install with: pip install tibet-pol"}
    except subprocess.TimeoutExpired:
        return {"error": f"Command timed out after {timeout}s"}
    except Exception as e:
        return {"error": str(e)}


def _find_template(name: str) -> Optional[str]:
    """Find a template by name or path."""
    # Direct path
    if os.path.isfile(name):
        return name
    # Check templates dir
    path = os.path.join(TEMPLATES_DIR, name)
    if os.path.isfile(path):
        return path
    # Try adding .json
    path = os.path.join(TEMPLATES_DIR, f"{name}.json")
    if os.path.isfile(path):
        return path
    # Fuzzy match
    for f in glob.glob(os.path.join(TEMPLATES_DIR, "*.json")):
        if name.lower() in os.path.basename(f).lower():
            return f
    return None


# ============================================================================
# TOOLS
# ============================================================================

@mcp.tool()
def pol_check(
    template: str,
    output_json: bool = True
) -> dict:
    """
    Run a process integrity check against a template.

    Executes all steps defined in the template, respecting dependency
    chains and critical flags. Returns structured results with:
    - Overall health percentage and checksum
    - Per-step status (valid/broken/blocked/drift)
    - Duration per step
    - TIBET token chain for full audit trail

    Args:
        template: Template name or path (e.g., "humotica_full_stack",
                  "p520_machine.json", or full path)
        output_json: Return raw JSON (default: true)

    Returns:
        Check results with summary, step details, and TIBET provenance
    """
    path = _find_template(template)
    if not path:
        return {
            "error": f"Template not found: {template}",
            "hint": f"Available templates in {TEMPLATES_DIR}",
            "available": [os.path.basename(f) for f in glob.glob(os.path.join(TEMPLATES_DIR, "*.json"))]
        }
    args = ["check", path]
    if output_json:
        args.append("--json")
    return _run_cli(args, timeout=180)


@mcp.tool()
def pol_templates() -> dict:
    """
    List available process check templates.

    Shows all .json templates in the templates directory with
    their process ID, name, step count, and critical step count.
    """
    templates = []
    template_dir = TEMPLATES_DIR
    if not os.path.isdir(template_dir):
        return {"error": f"Templates directory not found: {template_dir}",
                "hint": "Set TIBET_POL_TEMPLATES env var"}

    for filepath in sorted(glob.glob(os.path.join(template_dir, "*.json"))):
        try:
            with open(filepath) as f:
                data = json.load(f)
            steps = data.get("steps", [])
            critical = sum(1 for s in steps if s.get("critical", False))
            templates.append({
                "file": os.path.basename(filepath),
                "process_id": data.get("process_id", "?"),
                "name": data.get("name", "?"),
                "version": data.get("version", "?"),
                "steps": len(steps),
                "critical_steps": critical,
                "description": data.get("description", "")[:100]
            })
        except Exception as e:
            templates.append({
                "file": os.path.basename(filepath),
                "error": str(e)
            })

    return {"templates_dir": template_dir, "count": len(templates), "templates": templates}


@mcp.tool()
def pol_template_info(template: str) -> dict:
    """
    Get detailed info about a template — all steps, dependencies, and intents.

    Args:
        template: Template name or path

    Returns:
        Full template structure with steps, dependency graph, and success criteria
    """
    path = _find_template(template)
    if not path:
        return {"error": f"Template not found: {template}"}

    try:
        with open(path) as f:
            data = json.load(f)

        steps_info = []
        for s in data.get("steps", []):
            steps_info.append({
                "id": s.get("id"),
                "name": s.get("name"),
                "check": s.get("check", "")[:120],
                "dependencies": s.get("dependencies", []),
                "critical": s.get("critical", False),
                "intent": s.get("intent", ""),
                "has_remediation": bool(s.get("on_failure"))
            })

        return {
            "file": os.path.basename(path),
            "process_id": data.get("process_id"),
            "name": data.get("name"),
            "version": data.get("version"),
            "description": data.get("description", ""),
            "total_steps": len(steps_info),
            "critical_steps": sum(1 for s in steps_info if s["critical"]),
            "steps_with_remediation": sum(1 for s in steps_info if s["has_remediation"]),
            "success_criteria": data.get("success_criteria", {}),
            "alerts": data.get("alerts", {}),
            "steps": steps_info
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def pol_diff(result_a: str, result_b: str) -> dict:
    """
    Compare two check runs to see what changed.

    Shows checksum changes, status changes, and step-level differences.
    Useful for tracking infrastructure drift over time.

    Args:
        result_a: Path to first result JSON
        result_b: Path to second result JSON

    Returns:
        Diff showing what changed between runs
    """
    return _run_cli(["diff", result_a, result_b])


@mcp.tool()
def pol_report(
    result_path: str,
    output: Optional[str] = None
) -> dict:
    """
    Generate an HTML report from check results.

    Creates a formatted HTML file with summary, step table,
    and collapsible TIBET token chain.

    Args:
        result_path: Path to check result JSON
        output: Output HTML file path (default: auto-generated)

    Returns:
        Path to generated HTML report
    """
    args = ["report", result_path]
    if output:
        args.extend(["-o", output])
    return _run_cli(args)


@mcp.tool()
def pol_quick_health(template: str = "humotica_full_stack") -> dict:
    """
    Quick health summary — just the checksum and status.

    Runs a full check but returns only the summary:
    percentage, checksum (passed/total), status, and any failed steps.

    Args:
        template: Template name (default: humotica_full_stack)

    Returns:
        Quick summary with health percentage and failed step names
    """
    result = pol_check(template, output_json=True)
    if "error" in result:
        return result

    data = result.get("data", result)
    summary = data.get("summary", {})

    failed_steps = []
    for step in data.get("steps", []):
        if step.get("status") in ("FAILED", "BLOCKED"):
            failed_steps.append({
                "name": step.get("step_name", step.get("name", "?")),
                "status": step.get("status"),
                "error": (step.get("error") or "")[:100]
            })

    return {
        "health": f"{summary.get('percentage', 0)}%",
        "checksum": summary.get("checksum", "?"),
        "status": summary.get("status", "?"),
        "total": summary.get("total", 0),
        "passed": summary.get("success", 0),
        "failed": summary.get("failed", 0),
        "blocked": summary.get("blocked", 0),
        "failed_steps": failed_steps,
        "template": template
    }


# ============================================================================
# ENTRYPOINT
# ============================================================================

def main():
    """Run the tibet-pol MCP server."""
    print("tibet-pol-mcp — Machine & process health monitoring with TIBET provenance", file=sys.stderr)
    mcp.run()


if __name__ == "__main__":
    main()
