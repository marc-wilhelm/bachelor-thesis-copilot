import tiktoken
from pathlib import Path


SUPPORTED_EXTENSIONS = {".md", ".txt"}
LINE_WIDTH = 70


def count_tokens(content: str, encoding_model: str) -> int:
    encoding = tiktoken.encoding_for_model(encoding_model)
    return len(encoding.encode(content))


def collect_grouped_tokens(knowledge_base_path: str, encoding_model: str) -> dict:
    """Token-Zahlen der knowledge_base gruppiert: 'root' (Stammdateien) + je Rolle unter roles/"""
    base = Path(knowledge_base_path)
    grouped = {"root": {}, "roles": {}, "interaction_modes": {}}

    for file_path in sorted(base.rglob("*")):
        if not file_path.is_file() or file_path.suffix not in SUPPORTED_EXTENSIONS:
            continue

        relative = file_path.relative_to(base)
        parts = relative.parts
        content = file_path.read_text(encoding="utf-8")
        token_count = count_tokens(content, encoding_model)

        if len(parts) == 1:
            grouped["root"][parts[0]] = token_count
        elif len(parts) >= 3 and parts[0] == "roles":
            role_name = parts[1]
            grouped["roles"].setdefault(role_name, {})
            grouped["roles"][role_name][parts[-1]] = token_count
        elif parts[0] == "interaction_modes":
            grouped["interaction_modes"][parts[-1]] = token_count

    return grouped


def _print_section(title: str, files: dict) -> int:
    subtotal = sum(files.values())
    print(f"\n  {title}")
    print("  " + "-" * (LINE_WIDTH - 2))
    for filename, count in files.items():
        print(f"  {filename:<50} {count:>8} tokens")
    print("  " + "-" * (LINE_WIDTH - 2))
    print(f"  {'Subtotal':<50} {subtotal:>8} tokens")
    return subtotal


def print_token_report(knowledge_base_path: str, encoding_model: str) -> None:
    grouped = collect_grouped_tokens(knowledge_base_path, encoding_model)
    grand_total = 0

    print(f"Token Analysis — Model: {encoding_model}")
    print("=" * LINE_WIDTH)

    if grouped["root"]:
        grand_total += _print_section("Root Level", grouped["root"])

    if grouped["interaction_modes"]:
        grand_total += _print_section("Interaction Modes", grouped["interaction_modes"])

    for role_name, files in sorted(grouped["roles"].items()):
        grand_total += _print_section(f"Role: {role_name}", files)

    print("\n" + "=" * LINE_WIDTH)
    print(f"  {'Grand Total':<50} {grand_total:>8} tokens")


if __name__ == "__main__":
    print_token_report(
        knowledge_base_path="knowledge_base",
        encoding_model="gpt-4o",
    )
