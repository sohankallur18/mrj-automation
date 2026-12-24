"""
Specific exception classes extending the base automation exception.
"""
from .base import AutomationBaseException

class ConfigurationError(AutomationBaseException):
    """Raised when there is an issue loading or validating configuration."""
    pass

class WindowError(AutomationBaseException):
    """Raised when a window cannot be found, activated, or interacted with."""
    pass

class ControlError(AutomationBaseException):
    """Raised when a UI control cannot be found, is disabled, or hidden."""
    pass

class NavigationError(AutomationBaseException):
    """Raised when the application cannot navigate to the expected state or screen."""
    pass

class DropdownError(ControlError):
    """Raised when interacting with a dropdown/combo box fails."""
    pass

class DatePickerError(ControlError):
    """Raised when interacting with a date picker fails."""
    pass

class UploadError(AutomationBaseException):
    """Raised when a file upload process fails."""
    pass

class ValidationError(AutomationBaseException):
    """Raised when data validation fails before or after processing."""
    pass

class RecoveryError(AutomationBaseException):
    """Raised when the system fails to recover from an error state."""
    pass

class TimeoutError(AutomationBaseException):
    """Raised when an operation exceeds its allowed time limit."""
    pass

class FocusError(WindowError):
    """Raised when the MPF window or control loses focus unexpectedly."""
    pass

class AutomationError(AutomationBaseException):
    """Raised for generic automation logic failures not covered by specific exceptions."""
    pass
