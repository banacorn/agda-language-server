#!/usr/bin/env python3
"""Use the real pinned WASM Cabal with injected HTTP transport failures."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[1]
helper = repo / '.github/scripts/update-cabal-index.sh'
wasm = Path.home() / '.ghc-wasm/wasm32-wasi-cabal/bin/wasm32-wasi-cabal'
config = Path.home() / '.ghc-wasm/.cabal/config'
real_curl = shutil.which('curl')
assert real_curl and wasm.is_file() and config.is_file()
assert 'secure: True' in config.read_text()

with tempfile.TemporaryDirectory(prefix='als-index-transport-') as temp:
    root = Path(temp)
    (root / 'config').write_text(config.read_text() + '\nhttp-transport: curl\n')
    wrapper = root / 'probe-cabal'
    wrapper.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
root = Path(os.environ['ALS_RETRY_PROBE_ROOT'])
counter = root / 'attempt'
attempt = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(attempt))
os.environ['ALS_RETRY_PROBE_INJECT'] = str(attempt <= int(os.environ['ALS_RETRY_PROBE_FAILURES']))
wasm = os.environ['ALS_RETRY_PROBE_WASM']
os.execv(wasm, [wasm, '--config-file=' + str(root / 'config'), *sys.argv[1:]])
''')
    wrapper.chmod(0o755)
    shim = root / 'curl'
    shim.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
args = sys.argv[1:]
if '--version' in args or os.environ.get('ALS_RETRY_PROBE_INJECT') != 'True':
    real = os.environ['ALS_RETRY_PROBE_REAL_CURL']
    os.execv(real, [real, *args])
url = next(arg for arg in args if arg.startswith(('http://', 'https://')))
code = '403' if 'dream.io' in url else '503'
for flag in ('--output', '-o'):
    if flag in args:
        Path(args[args.index(flag) + 1]).write_text('Injected HTTP failure')
for flag in ('--dump-header', '-D'):
    if flag in args:
        Path(args[args.index(flag) + 1]).write_text('HTTP/1.1 ' + code + ' Injected\\r\\nContent-Length: 0\\r\\n\\r\\n')
print(code, end='')
''')
    shim.chmod(0o755)
    for name, failures, expected_success in (
        ('recovery', 2, True),
        ('persistent-failure', 10, False),
    ):
        (root / 'attempt').unlink(missing_ok=True)
        env = dict(os.environ, ALS_RETRY_PROBE_ROOT=temp,
                   ALS_RETRY_PROBE_FAILURES=str(failures),
                   ALS_RETRY_PROBE_WASM=str(wasm),
                   ALS_RETRY_PROBE_REAL_CURL=real_curl,
                   PATH=temp + os.pathsep + os.environ['PATH'])
        result = subprocess.run(['bash', str(helper), str(wrapper)], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=300)
        print(result.stdout, flush=True)
        assert int((root / 'attempt').read_text()) == 3
        assert (result.returncode == 0) == expected_success, name
        assert 'Selected mirror https://hackage.haskell.org/' in result.stdout
        assert 'Unexpected response 503' in result.stdout
        assert result.stdout.count('::warning::Cabal index update failed') == 2
        if not expected_success:
            assert '::error::Cabal index update failed after 3 attempts' in result.stdout
        print('PASS: real Cabal transport', name, flush=True)
