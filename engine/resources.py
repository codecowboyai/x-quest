"""Access bundled X Quest data without relying on the checkout layout."""

from importlib.resources import files


def read_text(*parts: str) -> str:
    return files("engine").joinpath("data", *parts).read_text(encoding="utf-8")


def read_bytes(*parts: str) -> bytes:
    return files("engine").joinpath("data", *parts).read_bytes()
