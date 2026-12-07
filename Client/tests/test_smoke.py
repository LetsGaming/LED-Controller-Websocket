def test_controller_starts_with_fake_driver(make_controller):
    controller = make_controller()
    assert controller.strip.numPixels() == 30
    assert controller.animation_thread is None
    assert controller.sunset_activation_thread is None
