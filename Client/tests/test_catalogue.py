import pytest

from led.catalogue import EFFECTS, CatalogueError, validate_args


def test_defaults_fill_missing():
    assert validate_args("blink", {}) == {"red": 255, "green": 147, "blue": 41, "blinking_speed": 2}


def test_none_args_means_defaults():
    assert validate_args("white", None) == {}
    assert validate_args("fade", None) == {
        "from_red": 255, "from_green": 147, "from_blue": 41,
        "to_red": 0, "to_green": 0, "to_blue": 255,
        "steps": 50, "fading_speed": 2,
    }


def test_given_values_win_and_bounds_are_inclusive():
    args = validate_args("custom_fill", {"red": 0, "blue": 255, "percentage": 100})
    assert args == {"red": 0, "green": 147, "blue": 255, "percentage": 100}


def test_default_colors_are_not_shared():
    first = validate_args("custom_rainbow_cycle", {})
    assert first == {"colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255]]}
    first["colors"][0][0] = 1
    assert validate_args("custom_rainbow_cycle", {})["colors"][0] == [255, 0, 0]


@pytest.mark.parametrize("effect,args", [
    ("nope", {}),
    ("blink", {"blinking_speed": "x"}),
    ("blink", {"blinking_speed": 0}),
    ("blink", {"blinking_speed": True}),
    ("blink", {"blinking_speed": 2.0}),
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
    assert len(EFFECTS) == 20 and "random_bounce" in EFFECTS
    assert all(name == effect.name for name, effect in EFFECTS.items())


def test_parameter_ranges_match_the_contract():
    actual = {
        (effect.name, param.name): (param.min, param.max, param.default, param.label)
        for effect in EFFECTS.values()
        for param in effect.params
    }
    assert actual == {
        ("custom_fill", "percentage"): (0, 100, 50, "Filled part (%)"),
        ("blink", "blinking_speed"): (1, 20, 2, "Speed"),
        ("fade", "steps"): (2, 200, 50, "Steps"),
        ("fade", "fading_speed"): (1, 20, 2, "Speed"),
        ("sparkle", "sparkle_count"): (1, 100, 20, "Sparkles"),
        ("scanner_effect", "scan_speed"): (1, 200, 50, "Speed"),
        ("scanner_effect", "tail_length"): (1, 50, 8, "Tail length"),
        ("yoyo_theater", "yoyo_speed"): (1, 5000, 1000, "Cycle length"),
        ("breathing_effect", "breathing_duration"): (1, 30, 4, "Seconds per half breath"),
        ("color_ripple", "ripple_speed"): (1, 100, 30, "Speed"),
    }
