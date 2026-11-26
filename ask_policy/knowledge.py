from pathlib import Path


POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"


def load_policy_context() -> str:
    sections = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        sections.append(f"SOURCE: {path.name}\n{path.read_text(encoding='utf-8')}")
    return "\n\n---\n\n".join(sections)

