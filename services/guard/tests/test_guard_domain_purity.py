# LEARN: This test enforces the main design rule from CLAUDE.md automatically: code
# LEARN: in any service's domain/ folder must never import web, payment, LLM or
# LEARN: database libraries. A rule that is only written down gets broken; a rule
# LEARN: that is a failing test does not.

import ast
from pathlib import Path

import pytest

# LEARN: parents[3] walks up from services/guard/tests/this_file.py to the repo root.
REPO_ROOT = Path(__file__).resolve().parents[3]

FORBIDDEN_LIBRARIES = frozenset(
    {
        "fastapi",
        "starlette",
        "uvicorn",
        "stripe",
        "anthropic",
        "openai",
        "httpx",
        "httpx2",
        "requests",
        "aiohttp",
        "sqlalchemy",
        "psycopg",
        "psycopg2",
        "asyncpg",
        "alembic",
        "testcontainers",
        "pydantic_settings",
    }
)
FORBIDDEN_OWN_LAYERS = ("api", "adapters", "main", "config")


def domain_files() -> list[Path]:
    return sorted(REPO_ROOT.glob("services/*/src/*/domain/**/*.py"))


# LEARN: ast = "abstract syntax tree". ast.parse() reads Python code as a tree of
# LEARN: parts (imports, functions, ...) WITHOUT running it, so we can inspect it.
def imported_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def violations(source: str, package: str) -> list[str]:
    bad = []
    for module in sorted(imported_modules(source)):
        top = module.split(".")[0]
        own_layer = module.split(".")[1] if top == package and "." in module else None
        if top in FORBIDDEN_LIBRARIES or own_layer in FORBIDDEN_OWN_LAYERS:
            bad.append(module)
    return bad


def test_domain_files_are_found() -> None:
    assert any(path.name == "guard.py" for path in domain_files())


@pytest.mark.parametrize("path", domain_files(), ids=lambda path: str(path.relative_to(REPO_ROOT)))
def test_domain_imports_only_pure_python(path: Path) -> None:
    package = path.relative_to(REPO_ROOT).parts[3]

    assert violations(path.read_text(), package) == []


# LEARN: A test for the test: prove the checker really catches bad imports.
# LEARN: Without this, a bug in violations() could make the test above always pass.
@pytest.mark.parametrize(
    "source",
    [
        "import fastapi",
        "from stripe import PaymentIntent",
        "import anthropic.types",
        "from sqlalchemy.orm import Session",
        "from apg_guard.adapters.postgres import Store",
        "from apg_guard.api import health",
    ],
)
def test_checker_catches_forbidden_imports(source: str) -> None:
    assert violations(source, "apg_guard") != []


def test_checker_allows_schemas_and_stdlib() -> None:
    source = "from apg_schemas import Money\nfrom apg_guard.domain.ports import Clock\nimport uuid"

    assert violations(source, "apg_guard") == []
