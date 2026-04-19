from __future__ import annotations

from pathlib import Path


def remove_empty_pytest_temp_dirs(root: Path) -> tuple[list[str], list[str]]:
    removed: list[str] = []
    skipped: list[str] = []

    for candidate in sorted(root.glob("pytest-cache-files-*")):
        if not candidate.is_dir():
            continue
        try:
            next(candidate.iterdir())
        except StopIteration:
            try:
                candidate.rmdir()
                removed.append(candidate.name)
            except OSError:
                skipped.append(candidate.name)
        except (OSError, PermissionError):
            skipped.append(candidate.name)

    return removed, skipped


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    removed, skipped = remove_empty_pytest_temp_dirs(root)

    if removed:
        print("Removed empty pytest temp directories:")
        for name in removed:
            print(f"- {name}")
    else:
        print("No empty pytest temp directories removed.")

    if skipped:
        print("Skipped directories that were non-empty or inaccessible:")
        for name in skipped:
            print(f"- {name}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
