"""ecgval: ECG signal processing with causal filters, streaming QRS detection and traceable evaluation.

For engineering evaluation and education. Not a medical device, not for diagnosis.
"""

from .config import Config
from .detect import BaselineDetector, Beat, QRSDetector, RobustDetector
from .stream import Replay, StreamProcessor

__all__ = ["BaselineDetector", "Beat", "Config", "QRSDetector", "Replay", "RobustDetector", "StreamProcessor"]
__version__ = "1.1.0"
