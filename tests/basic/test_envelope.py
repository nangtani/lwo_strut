import pytest

from lwo_strut.lwoBase import _obj_envelope
from lwo_strut.lwoEnvelope import tangent
from lwo_strut.lwsScene import lwsScene


def make(*keys, pre=1, post=1):
    e = _obj_envelope()
    e.keys = list(keys)
    e.pre = pre
    e.post = post
    return e


def key(time, value, shape="TCB", *parameters):
    return (time, value, shape, parameters)


def test_no_keys():
    assert make().evaluate(1) == 0
    assert make(key(1, 5)).evaluate(0) == 5


@pytest.mark.parametrize(
    "shape, value", [("LINE", 2.5), ("STEP", 0), ("TCB", 2.5), ("BEZI", 1.5625)]
)
def test_shapes(shape, value):
    # The shape is the one of the key at the end of the span.
    e = make(key(0, 0, "HERM", 0, 10), key(1, 10, shape))
    if shape in ("TCB", "BEZI"):
        # These use the tangents, which are the same as a line for TCB.
        e.keys[0] = key(0, 0, "HERM", 0, 10 if "TCB" == shape else 0)
    assert e.evaluate(0.25) == pytest.approx(value)
    assert e.evaluate(1) == 10


def test_bezier_handles():
    # Both handles at a third of the span make a line.
    e = make(key(0, 0, "BEZ2", 0, 0, 1, 2), key(3, 6, "BEZ2", -1, -2, 0, 0))
    assert e.evaluate(1.2) == pytest.approx(2.4)
    # With flat handles it's slower at the ends.
    e = make(key(0, 0, "BEZ2", 0, 0, 1, 0), key(3, 6, "BEZ2", -1, 0, 0, 0))
    assert e.evaluate(1.5) == pytest.approx(3)
    assert 0 < e.evaluate(0.3) < 0.3


def test_tangents_of_lightwave():
    """LightWave has written the tangents of these keys to the file."""
    keys = [key(0, 0), key(0.6666667, 2.0691125), key(1.3333333, -2.3748658)]
    assert tangent(keys, 1, False) == pytest.approx(-1.1874329, abs=1e-5)
    assert tangent(keys, 1, True) == pytest.approx(-1.1874329, abs=1e-5)


def test_uneven_keys():
    # A straight line stays one, wherever the key in the middle is.
    e = make(key(0, 0), key(1, 2), key(4, 8))
    for time in (0.3, 0.9, 1.5, 3.7):
        assert e.evaluate(time) == pytest.approx(2 * time)


def test_tension_continuity_bias():
    keys = [key(0, 0), key(1, 1, "TCB", 1, 0, 0), key(2, 4)]
    assert tangent(keys, 1, True) == tangent(keys, 1, False) == 0
    # The most bias only uses the change from the key before.
    keys[1] = key(1, 1, "TCB", 0, 0, 1)
    assert tangent(keys, 1, True) == tangent(keys, 1, False) == 1
    # The most continuity gives a corner, that overshoots.
    keys[1] = key(1, 1, "TCB", 0, 1, 0)
    assert (tangent(keys, 1, False), tangent(keys, 1, True)) == (3, 1)


@pytest.mark.parametrize(
    "behavior, before, after",
    [
        (0, 0, 0),
        (1, 1, 5),
        (None, 1, 5),
        (2, 4, 2),
        (3, 2, 4),
        (4, 0, 6),
        (5, 0, 6),
        (641, 1, 5),  # One of the scenes that was tested has this.
    ],
)
def test_outside_the_keys(behavior, before, after):
    e = make(key(1, 1, "LINE"), key(5, 5, "LINE"), pre=behavior, post=behavior)
    assert e.evaluate(0) == pytest.approx(before)
    assert e.evaluate(6) == pytest.approx(after)


def test_keys_at_the_same_time():
    e = make(key(0, 0), key(0, 1), key(1, 2), key(1, 3), pre=5, post=5)
    for time in (-1, 0, 0.5, 1, 2):
        e.evaluate(time)


def test_motion():
    x = lwsScene("tests/basic/scenes/box.lws")
    x.read()
    position, rotation, scale = x.objects[0].motion(0.5)
    assert position == (1.5, 1, 0)
    assert rotation == (0, 0, 0)
    assert scale == (1, 1, 1)
    assert x.cameras[0].motion(0)[2] == (1, 1, 1)
