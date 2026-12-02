"""Import error categories for user-visible diagnostics."""
class UnsupportedFormatError(ValueError):
    pass


class ConversionError(RuntimeError):
    pass
