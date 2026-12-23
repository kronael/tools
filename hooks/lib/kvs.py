"""Hook memory in the kvs CLI (../../kvs): keys scoped by project and session."""

import os
import shutil
import subprocess

TIMEOUT_S = 1


def find_kvs():
    """Path of the kvs binary: on PATH, else kvs's default install path; None if neither."""
    path = shutil.which('kvs') or os.path.expanduser('~/.local/bin/kvs')
    if not os.access(path, os.X_OK):
        return None
    return path


class Store:
    """The kvs keys of the project of cwd and one session; without a session, of the session
    kvs takes from the environment, else of the project.

    `failed` turns True at the first call that kvs does not answer: no binary, a timeout
    or an error exit. Every later call then answers None at once, so a stuck kvs costs a
    hook one TIMEOUT_S and a hook without a working kvs still runs and only forgets.
    """

    def __init__(self, cwd, session):
        self.scope = ['-p', cwd, '-s', session] if session else ['-p', cwd]
        self.failed = False

    def run_kvs(self, args, options=()):
        """The finished kvs process, exit 0 or 1; None once kvs has failed."""
        if self.failed:
            return None
        binary = find_kvs()
        done = None
        if binary is not None:
            try:
                done = subprocess.run(
                    [binary, *self.scope, *options, '--', *args],
                    capture_output=True,
                    text=True,
                    errors='replace',
                    timeout=TIMEOUT_S,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError):
                done = None
        if done is None or done.returncode not in (0, 1):
            self.failed = True
            return None
        return done

    def get(self, key):
        done = self.run_kvs(['get', key])
        if done is None or done.returncode != 0:
            return None
        return done.stdout.rstrip('\n')

    def set(self, key, value, ttl, if_old=None):
        """True when the value was written, False when the if_old condition failed, None
        when kvs failed. ttl is seconds to expiry; if_old writes only over that value, ''
        meaning an absent key."""
        condition = [] if if_old is None else ['-i', if_old]
        done = self.run_kvs(['set', key, str(value)], ['-t', str(ttl), *condition])
        if done is None:
            return None
        return done.returncode == 0
