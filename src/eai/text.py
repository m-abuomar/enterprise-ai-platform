"""Small text helpers shared by the eai modules."""


def one_line(value: object) -> str:
    """str(value) with every run of whitespace, line breaks included, as one space."""
    return " ".join(str(value).split())
