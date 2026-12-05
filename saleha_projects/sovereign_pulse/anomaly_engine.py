from typing import *
from collections import *

def detect_spikes(values: list[float], window: int = 5, z_thresh: float = 2.0) -> list[int]:
    if window < 2:
        raise ValueError("Window size must be at least 2.")
    
    spikes = []
    for i in range(window, len(values)):
        mean = sum(values[i-window:i]) / window
        std = (sum((x - mean) ** 2 for x in values[i-window:i]) / window) ** 0.5
        if std > 0 and abs(values[i] - mean) / std >= z_thresh:
            spikes.append(i)
    
    return spikes
