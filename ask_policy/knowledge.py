from pathlib import Path
from typing import List, Tuple


POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"


def load_policy_context() -> str:
    sections = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        sections.append(f"SOURCE: {path.name}\n{path.read_text(encoding='utf-8')}")
    return "\n\n---\n\n".join(sections)


def load_policies() -> List[Tuple[str, str]]:
    policies = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        first_line = content.split("\n", 1)[0]
        title = first_line.lstrip("# ").strip() if first_line.startswith("#") else path.stem.replace("_", " ").title()
        policies.append((title, content))
    return policies

