#!/usr/bin/env python3
"""Exercise retry bounds, backoff, arguments, and failure propagation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

helper = Path(__file__).resolve().parents[1] / '.github/scripts/update-cabal-index.sh'
bash = sys.argv[1] if len(sys.argv) > 1 else 'bash'
with tempfile.TemporaryDirectory(prefix='als-index-retry-') as temp:
    root = Path(temp)
    cabal = root / 'cabal with spaces'
    cabal.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p = Path(os.environ['ALS_RETRY_TEST_ROOT'])
with (p / 'calls').open('a') as f:
    f.write(json.dumps(sys.argv[1:]) + '\\n')
attempt = len((p / 'calls').read_text().splitlines())
sys.exit(7 if attempt <= int(os.environ['ALS_RETRY_TEST_FAILURES']) else 0)
''')
    cabal.chmod(0o755)
    sleep = root / 'sleep'
    sleep.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
with (Path(os.environ['ALS_RETRY_TEST_ROOT']) / 'sleeps').open('a') as f:
    f.write(sys.argv[1] + '\\n')
''')
    sleep.chmod(0o755)
    for name, failures, expected_status, expected_calls, expected_sleeps in (
        ('immediate success', 0, 0, 1, []),
        ('recovery on second attempt', 1, 0, 2, ['10']),
        ('recovery on final attempt', 2, 0, 3, ['10', '30']),
        ('persistent failure', 10, 7, 3, ['10', '30']),
    ):
        for file in ('calls', 'sleeps'):
            (root / file).unlink(missing_ok=True)
        env = dict(os.environ, ALS_RETRY_TEST_ROOT=temp,
                   ALS_RETRY_TEST_FAILURES=str(failures),
                   PATH=temp + os.pathsep + os.environ['PATH'])
        result = subprocess.run([bash, str(helper), str(cabal)], env=env,
                                capture_output=True, text=True, timeout=10)
        calls = [json.loads(line) for line in (root / 'calls').read_text().splitlines()]
        sleeps = (root / 'sleeps').read_text().splitlines() if (root / 'sleeps').exists() else []
        assert result.returncode == expected_status, (name, result.stdout, result.stderr)
        assert calls == [['update', '-v2']] * expected_calls, (name, calls)
        assert sleeps == expected_sleeps, (name, sleeps)
        assert result.stderr.count('::warning::') == len(expected_sleeps), name
        assert ('::error::' in result.stderr) == (expected_status != 0), name
        print('PASS:', name)
    result = subprocess.run([bash, str(helper)], capture_output=True, text=True)
    assert result.returncode == 64 and 'Usage:' in result.stderr
    print('PASS: invalid invocation rejected')
