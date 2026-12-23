import os
import subprocess

import pytest


@pytest.fixture(autouse=True)
def no_user_settings(tmp_path_factory, monkeypatch):
    missing = tmp_path_factory.mktemp('settings') / 'settings.json'
    monkeypatch.setattr('pretool_nudge.SETTINGS_PATH', str(missing))
    monkeypatch.delenv('CAVEMAN_SCREEN', raising=False)


@pytest.fixture(scope='session')
def kvs_bin(pytestconfig):
    """Directory of the kvs binary built from ../kvs, the store the hooks keep state in."""
    kvs = pytestconfig.rootpath.parent / 'kvs'
    subprocess.run(['make', '-C', str(kvs), 'build'], check=True)
    return kvs / 'dist'


@pytest.fixture(autouse=True)
def kvs_env(kvs_bin, tmp_path_factory, monkeypatch):
    """The variables that put kvs on PATH with an empty database, set in this process too."""
    env = {
        'PATH': f'{kvs_bin}{os.pathsep}{os.environ["PATH"]}',
        'KVS_DIR': str(tmp_path_factory.mktemp('kvs')),
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    return env
