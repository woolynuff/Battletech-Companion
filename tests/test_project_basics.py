from battletech_companion import __version__


def test_development_version_is_declared():
    assert __version__.startswith("4.0.0-dev")
