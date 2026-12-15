import pytest


@pytest.fixture(autouse=True)
def no_user_settings(tmp_path_factory, monkeypatch):
    missing = tmp_path_factory.mktemp('settings') / 'settings.json'
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(missing))
    monkeypatch.delenv('CAVEMAN_SCREEN', raising=False)
