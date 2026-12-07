from led.controller import LEDController


def test_controller_starts_with_fake_driver(strip_config, tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    controller = LEDController(strip_config, {"disable_provider": True}, str(tmp_path / "state.json"))
    assert controller.strip.numPixels() == 30
