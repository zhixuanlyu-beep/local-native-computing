"""Run historical checks with their archived bytes intact."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from ic_evidence_json import loads


ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = {
    'tree': ('ic_size_family_audit.py', 'results/size_family_audit.json'),
    'boolean': ('ic_boolean_size_family.py', 'results/boolean_size_family.json'),
}


def verified_source_bytes(raw, expected, name):
    if sha256(raw).hexdigest() == expected:
        return raw
    lf = raw.replace(b'\r\n', b'\n')
    if sha256(lf).hexdigest() == expected:
        return lf
    raise ValueError(f'historical source digest differs for {name}')


def replay(family):
    script, archive = ARCHIVES[family]
    report = ROOT / archive
    bindings = loads(report.read_bytes())['source_sha256']
    if script not in bindings:
        raise ValueError('the historical verifier is not bound by its archive')
    with TemporaryDirectory(prefix='ic-size-family-') as directory:
        snapshot = Path(directory)
        for name, expected in bindings.items():
            if not name.endswith('.py') or not name[:-3].isidentifier():
                raise ValueError(f'invalid historical source name {name!r}')
            raw = (ROOT / name).read_bytes()
            (snapshot / name).write_bytes(verified_source_bytes(raw, expected, name))
        env = dict(os.environ)
        env['PYTHONPATH'] = str(ROOT)
        return subprocess.run([sys.executable, str(snapshot / script), '--verify-report', str(report)],
                              cwd=snapshot, env=env).returncode


def replay_phi_psi():
    script = 'lafont_phi_psi_split.py'
    artifact = 'lafont_15_rules_phi_psi_split.json'
    with TemporaryDirectory(prefix='ic-source-split-') as directory:
        snapshot = Path(directory)
        (snapshot / script).write_bytes((ROOT / script).read_bytes())
        env = {**os.environ, 'PYTHONPATH': str(ROOT)}
        subprocess.run([sys.executable, str(snapshot / script)], cwd=snapshot, env=env, check=True)
        if loads((snapshot / artifact).read_bytes()) != loads((ROOT / artifact).read_bytes()):
            raise ValueError('Lafont source-split result differs from the bound ruleset')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('family', choices=(*ARCHIVES, 'phi-psi'))
    family = parser.parse_args().family
    raise SystemExit(replay_phi_psi() if family == 'phi-psi' else replay(family))
