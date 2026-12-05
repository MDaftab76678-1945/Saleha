import pytest
from anomaly_engine import detect_spikes

def test_detects_clear_spike() -> None:
    data = [10.0, 10.2, 9.8, 10.1, 9.9, 45.0, 10.0]
    assert detect_spikes(data, window=5, z_thresh=2.0) == [5]

def test_flat_series_has_no_spikes() -> None:
    assert detect_spikes([5.0] * 10, window=4, z_thresh=2.0) == []

def test_validates_window() -> None:
    with pytest.raises(ValueError):
        detect_spikes([1.0, 2.0], window=1, z_thresh=2.0)
