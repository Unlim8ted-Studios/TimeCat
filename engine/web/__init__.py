"""Browser host integration; desktop gameplay does not depend on it."""
import os


def enabled():
    return os.environ.get('TIMECAT_WEB') == '1'


def host():
    import platform
    return platform.window.timecat
