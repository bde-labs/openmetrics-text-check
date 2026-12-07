import sys

from .validator import validate


def _read_path(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def run(argv, read_path=_read_path):
    if not isinstance(argv, list) or len(argv) != 2 or not isinstance(argv[1], str):
        return 2, '', 'usage: openmetrics-text-check <path>\n'
    try:
        raw = read_path(argv[1])
    except FileNotFoundError:
        return 2, '', 'not-found\n'
    except IsADirectoryError:
        return 2, '', 'not-file\n'
    except (OSError, ValueError):
        return 2, '', 'not-readable\n'
    if not isinstance(raw, bytes):
        return 2, '', 'not-readable\n'
    failure = validate(raw)
    return (1, 'fail: ' + failure + '\n', '') if failure else (0, 'ok\n', '')


def main() -> int:
    code, stdout, stderr = run(sys.argv, _read_path)
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return code
