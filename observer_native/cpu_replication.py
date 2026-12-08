"""Check the bytes and cross-host results of two published CPU replications."""

import argparse
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from ic_scale.storage import canonical, hash_file, read

from . import cpu_layout, cpu_paths


REPORTS = Path(__file__).resolve().parents[1] / 'results' / 'observer_native'
SOURCES = REPORTS / 'cpu-replication-sources.json'
STUDIES = {
    'paths': (cpu_paths.verify_summary, 'prediction_hits', 'correctness'),
    'layout': (cpu_layout.verify_summary, 'outcome', 'evidence'),
}


def _check_digest(path, expected):
    if hash_file(path) != expected:
        raise ValueError(f'{path.name} differs from its published SHA-256')


def _check_artifact(archive, expected, report):
    _check_digest(archive, expected)
    with ZipFile(archive) as zipped:
        if zipped.namelist() != [report.name] or zipped.read(report.name) != report.read_bytes():
            raise ValueError(f'{archive.name} does not contain exactly the published Linux report')


def verify_published(reports=REPORTS, artifacts=None):
    sources = read(SOURCES)
    if sources['format'] != 'IC-CPU-REPLICATION-SOURCES-1' or sources['studies'].keys() != STUDIES.keys():
        raise ValueError('unexpected CPU replication source inventory')
    summary = {}
    for name, (verify_summary, outcome, evidence) in STUDIES.items():
        records = {}
        stable = {}
        for system in ('windows', 'linux'):
            entry = sources['studies'][name][system]
            stem = f'cpu-{name}-{system}'
            path = reports / f'{stem}.json.gz'
            _check_digest(path, entry['report_sha256'])
            if system == 'linux' and artifacts is not None:
                _check_artifact(artifacts / f'{stem}.zip', entry['artifact_zip_sha256'], path)
            report = read(path)
            verify_summary(report)
            stable[system] = canonical({key: value for key, value in report.items()
                                        if key not in {'host', 'timings', outcome}})
            records[system] = {'timed_runs': sum(len(batch) for row in report['timings'] for batch in row['passes']),
                               'recorded_binary_sha256': report['host']['binary_sha256'],
                               'prediction': report[outcome]}
        if stable['windows'] != stable['linux']:
            raise ValueError(f'{name} deterministic evidence differs between the published hosts')
        summary[name] = {'matching_records': len(report[evidence]), 'hosts': records}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reports', type=Path, default=REPORTS, help='directory containing the four reports')
    parser.add_argument('--artifacts', type=Path, help='also verify the two downloaded GitHub artifact ZIPs')
    args = parser.parse_args()
    try:
        observed = verify_published(args.reports, args.artifacts)
    except (BadZipFile, KeyError, OSError, ValueError) as error:
        parser.exit(1, f'CPU replication check failed: {error}\n')
    print(json.dumps(observed, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
