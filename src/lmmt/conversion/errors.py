"""Import error categories for user-visible diagnostics."""
class UnsupportedFormatError(ValueError):
    pass


class ConversionError(RuntimeError):
    pass


class PasswordRequiredError(ValueError):
    """An encrypted PDF needs a password, or the one given was wrong."""
