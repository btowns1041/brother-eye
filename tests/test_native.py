"""The three versions of the distance loop must agree."""

import numpy as np
import pytest

from detector.geo import step_distances, step_distances_numpy, step_distances_python

native = pytest.importorskip("brother_eye_native", reason="build it with: pip install ./native")


def test_all_versions_agree():
    rng = np.random.default_rng(1)
    lat = rng.uniform(-89, 89, 2000)
    lon = rng.uniform(-180, 180, 2000)
    expected = step_distances_python(lat.tolist(), lon.tolist())
    assert np.allclose(step_distances_numpy(lat, lon), expected, rtol=1e-9, atol=1e-6)
    assert np.allclose(native.step_distances(lat, lon), expected, rtol=1e-9, atol=1e-6)


def test_known_distance():
    # One degree of latitude is about 111.2 km everywhere.
    assert step_distances([0, 1], [0, 0])[0] == pytest.approx(111_195, abs=1)


@pytest.mark.parametrize("size", [0, 1])
def test_too_few_reports_give_no_steps(size):
    assert len(native.step_distances(np.zeros(size), np.zeros(size))) == 0


def test_mismatched_input_is_refused():
    with pytest.raises(ValueError, match="same length"):
        native.step_distances(np.zeros(3), np.zeros(4))
