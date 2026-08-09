"""GUI-independent filtering for structured validation findings."""
from models.validation_result import ValidationResult
def filter_findings(results:tuple[ValidationResult,...], status:str="All", validator:str="All") -> tuple[ValidationResult,...]:
 severity=status.lower().rstrip("s")
 return tuple(item for item in results if (status=="All" or item.severity.value==severity) and (validator=="All" or item.validator==validator))
