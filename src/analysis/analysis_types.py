from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AnalysisResult:
    ok: bool
    data: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    quality: str = "unknown"
    assumptions: List[str] = field(default_factory=list)


def error_result(message: str, quality: str = "low") -> AnalysisResult:
    return AnalysisResult(ok=False, errors=[message], quality=quality)
