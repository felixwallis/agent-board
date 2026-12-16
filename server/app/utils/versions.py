from app.core.types import BoardException


def parse_version(version: str) -> tuple[int, ...]:
    parts = version.strip().split(".")
    if not all(part.isdigit() for part in parts):
        raise BoardException(
            message=f"The plugin version {version!r} is not readable",
            status_code=400,
        )
    return tuple(int(part) for part in parts)


def version_is_supported(version: str, minimum: str) -> bool:
    if not version:
        return False
    return parse_version(version=version) >= parse_version(version=minimum)
