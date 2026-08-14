from pathlib import Path
from typing import Iterable


class ManagedPathError(ValueError):
    pass


def resolve_managed_path(
    value: str | Path,
    roots: Iterable[Path],
    *,
    must_exist: bool = False,
    require_file: bool = False,
) -> Path:
    candidate = Path(value).expanduser().resolve(strict=False)
    allowed_roots = [Path(root).resolve(strict=False) for root in roots]
    if not any(_is_relative_to(candidate, root) for root in allowed_roots):
        raise ManagedPathError("Path is outside MoJing managed storage")
    if must_exist and not candidate.exists():
        raise ManagedPathError("Managed path does not exist")
    if require_file and (not candidate.exists() or not candidate.is_file()):
        raise ManagedPathError("Managed path is not a file")
    return candidate


def _is_relative_to(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False
