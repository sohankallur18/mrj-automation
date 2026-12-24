import re
from typing import Optional
import time
from ..interfaces.i_text_validator import ITextValidator
from ..models.text_field import TextField
from ..models.text_validation_result import TextValidationResult
from ..models.config import TextEntryConfiguration
from ..logger import logger

class TextValidator(ITextValidator):
    def __init__(self, config: TextEntryConfiguration):
        self._config = config

    def _normalize(self, text: str) -> str:
        res = text.strip()
        res = re.sub(r'\s+', ' ', res)
        if self._config.ignore_spaces:
            res = res.replace(' ', '')
        if self._config.ignore_case:
            res = res.lower()
        return res

    def validate(self, field: TextField, expected: str, actual: Optional[str]) -> TextValidationResult:
        start_time = time.time()
        
        # Handle None vs empty string matching
        if actual is None:
            actual = ""
        if expected is None:
            expected = ""
            
        mode = self._config.validation_mode
        normalized_expected = None
        normalized_actual = None
        reason = None
        
        if mode == "NORMALIZED":
            normalized_expected = self._normalize(expected)
            normalized_actual = self._normalize(actual)
            is_valid = (normalized_expected == normalized_actual)
            if not is_valid:
                reason = "Normalized values do not match."
        else:
            is_valid = (expected == actual)
            if not is_valid:
                reason = "Strict values do not match."
        
        duration = time.time() - start_time
        
        if not is_valid:
            if mode == "NORMALIZED":
                logger.warning(f"Validation failed for {field.control.automation_id}. Expected: '{expected}', Actual: '{actual}' (Normalized Expected: '{normalized_expected}', Normalized Actual: '{normalized_actual}')")
            else:
                logger.warning(f"Validation failed for {field.control.automation_id}. Expected: '{expected}', Actual: '{actual}'")
            
        return TextValidationResult(
            is_valid=is_valid,
            expected_value=expected,
            actual_value=actual,
            duration_sec=duration,
            normalized_expected=normalized_expected,
            normalized_actual=normalized_actual,
            mode=mode,
            reason=reason
        )
