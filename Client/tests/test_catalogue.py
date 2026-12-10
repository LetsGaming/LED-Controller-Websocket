import pytest

from led.catalogue import EFFECTS, CatalogueError, validate_args


def test_defaults_fill_missing():
    assert validate_args("blink", {}) == {"red": 255, "green": 147, "blue": 41, "speed": 50}


def test_none_args_means_defaults():
    assert validate_args("white", None) == {}
    assert validate_args("fade", None) == {
        "from_red": 255, "from_green": 147, "from_blue": 41,
        "to_red": 0, "to_green": 0, "to_blue": 255,
        "steps": 50, "speed": 50,
    }


def test_given_values_win_and_bounds_are_inclusive():
    args = validate_args("custom_fill", {"red": 0, "blue": 255, "percentage": 100})
    assert args == {"red": 0, "green": 147, "blue": 255, "percentage": 100}


def test_default_colors_are_not_shared():
    first = validate_args("custom_rainbow_cycle", {})
    assert first == {"colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255]], "speed": 50}
    first["colors"][0][0] = 1
    assert validate_args("custom_rainbow_cycle", {})["colors"][0] == [255, 0, 0]


@pytest.mark.parametrize("effect,args", [
    ("nope", {}),
    ("blink", {"speed": "x"}),
    ("blink", {"speed": 0}),
    ("blink", {"speed": True}),
    ("blink", {"speed": 2.0}),
    ("blink", {"extra": 1}),
    ("scanner_effect", {"tail_length": 10**9}),
    ("custom_color", {"red": 256}),
    ("white", {"red": 1}),
    ("custom_rainbow_cycle", {"colors": [[1, 2, 3]]}),
    ("custom_rainbow_cycle", {"colors": [[1, 2, 3], [1, 2]]}),
    ("custom_rainbow_cycle", {"colors": [[1, 2, 3]] * 9}),
    ("custom_rainbow_cycle", {"colors": [[1, 2, 3], [1, 2, 256]]}),
    ("custom_rainbow_cycle", {"colors": "red"}),
    ("blink", []),
    (["blink"], {}),
])
def test_rejects(effect, args):
    with pytest.raises(CatalogueError):
        validate_args(effect, args)


def test_has_all_effects():
    assert len(EFFECTS) == 21 and "random_bounce" in EFFECTS
    assert all(name == effect.name for name, effect in EFFECTS.items())


STILL = {"white", "custom_color", "custom_fill", "ranges"}
# Their normal pace is their fastest.
CAPPED = {"strobe", "theater_chase", "theater_chase_rainbow"}


def test_every_moving_effect_has_a_speed():
    for name, effect in EFFECTS.items():
        speed = [(p.min, p.max, p.default, p.label) for p in effect.params if p.name == "speed"]
        expected = [] if name in STILL else [(1, 100, 100 if name in CAPPED else 50, "Speed")]
        assert speed == expected, name


def test_other_parameter_ranges():
    actual = {
        (effect.name, param.name): (param.min, param.max, param.default, param.label)
        for effect in EFFECTS.values()
        for param in effect.params
        if param.name != "speed"
    }
    assert actual == {
        ("custom_fill", "percentage"): (0, 100, 50, "Filled part (%)"),
        ("fade", "steps"): (2, 200, 50, "Steps"),
        ("sparkle", "sparkle_count"): (1, 100, 20, "Sparkles"),
        ("scanner_effect", "tail_length"): (1, 50, 8, "Tail length"),
    }
