"""Replay the registered single-traversal port-path control."""

import argparse
import json
import os
import platform
import statistics
import struct
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ic_scale.storage import canonical, hash_file, read, write

from .cpu_dispatch import CRATE, CPU, PREDICATE, _frozen_sources, _replace, _stable, _text_hash
from .cpu_wave import PHASES, _Capture, _fixtures
from .logic_span import run


PROTOCOL = Path(__file__).with_name('cpu_paths_protocol.json')
FORMAT = 'IC-CPU-ONE-WALK-EVIDENCE-1'
ARMS = ('both', 'once')
ONCE = 'IC_CPU_WALK_ONCE'
VISITS = struct.Struct('<Q')
SYNTHETIC_VISITS = {'open': [129], 'cycle': [0], 'eraser': [41], 'fresh-to-fresh': [4, 0]}


def _registered():
    protocol = read(PROTOCOL)
    _, archive = _frozen_sources()
    if hash_file(CPU) != protocol['reference_sha256']:
        raise ValueError('registered CPU reference differs')
    return protocol, archive


def _sources():
    texts = {path: (CRATE / path).read_text(encoding='utf-8')
             for path in ('Cargo.toml', 'Cargo.lock', 'src/lib.rs', 'src/main.rs')}
    lib = texts['src/lib.rs']
    edits = (
        ('pub parallel_waves: u32,', 'pub parallel_waves: u32,\n    pub bridge_visits: u64,'),
        ('FnMut(&[Pair], u32)', 'FnMut(&[Pair], u32, u64)'),
        ('record(&active, self.cycles)?;', 'stats.bridge_visits += paths.bridge_visits;\n'
         '            record(&active, self.cycles, paths.bridge_visits)?;'),
        ('struct Paths {\n    edges:', 'struct Paths {\n    bridge_visits: u64,\n    edges:'),
        ('fn paths(&self, range: Range<usize>) -> Paths', 'fn paths(&self, range: Range<usize>, once: bool) -> Paths'),
        ('max_path: 0 };', 'max_path: 0, bridge_visits: 0 };'),
        ('for &(start, inward) in &self.terminals[range] {',
         'for &(start, inward) in &self.terminals[range] {\n'
         '            if once && self.marks[inward as usize].load(Relaxed) == self.epoch {\n'
         '                continue;\n'
         '            }'),
        ('if start < end {\n                paths.edges.push((start, end));',
         'paths.bridge_visits += u64::from(length);\n'
         '            if once || start < end {\n'
         '                paths.edges.push((start.min(end), start.max(end)));'),
        ('pub struct Pool(Vec<Worker>);', 'pub struct Pool(Vec<Worker>, bool);'),
        ('pub fn new(count: usize) -> Self {', 'pub fn new(count: usize, once: bool) -> Self {'),
        ('Self(workers)', 'Self(workers, once)'),
        ('wires.paths(range)', 'wires.paths(range, false)'),
        ('wires.paths(0..size)', 'wires.paths(0..size, self.1)'),
        ('shared.paths(0..size / count)', 'shared.paths(0..size / count, false)'),
        ('paths.edges.extend(partial.edges);', 'paths.bridge_visits += partial.bridge_visits;\n'
         '            paths.edges.extend(partial.edges);'),
    )
    for old, new in edits:
        lib = _replace(lib, old, new)
    texts['src/lib.rs'] = lib
    main = texts['src/main.rs']
    edits = (
        ('let pool = Pool::new(workers);', f'let once = std::env::var_os("{ONCE}").is_some();\n'
         '    if once && workers != 1 { return Err("one-walk mode requires one thread".into()); }\n'
         '    let pool = Pool::new(workers, once);'),
        ('let mut trace = BufWriter::new(File::create(path)?);',
         'let mut visits = BufWriter::new(File::create(std::path::Path::new(&path).with_extension("visits"))?);\n'
         '        let mut trace = BufWriter::new(File::create(path)?);'),
        ('|pairs, cycles| {', '|pairs, cycles, bridges| {\n'
         '            visits.write_all(&bridges.to_le_bytes())?;'),
        ('trace.flush()?;', 'trace.flush()?;\n        visits.flush()?;'),
        ('|_, _| Ok(())', '|_, _, _| Ok(())'),
        (r'\"prepare_ns\":{},\"resolve_ns\":{},\"commit_ns\":{}}}',
         r'\"prepare_ns\":{},\"resolve_ns\":{},\"commit_ns\":{},\"bridge_visits\":{}}}'),
        ('stats.prepare_ns, stats.resolve_ns, stats.commit_ns',
         'stats.prepare_ns, stats.resolve_ns, stats.commit_ns, stats.bridge_visits'),
    )
    for old, new in edits:
        main = _replace(main, old, new)
    texts['src/main.rs'] = main
    return texts


def prepare(destination):
    _registered()
    (destination / 'src').mkdir(parents=True, exist_ok=True)
    for path, content in _sources().items():
        (destination / path).write_text(content, encoding='utf-8', newline='\n')


def _invoke(binary, directory, capture, arm, *, trace):
    command = [str(binary), str(directory / 'graph.bin'), str(directory / 'result.bin'), '1']
    env = os.environ.copy()
    env.pop(ONCE, None)
    if arm == 'once':
        env[ONCE] = '1'
    if trace:
        command.append(str(directory / 'frontiers.bin'))
    out = subprocess.run(command, env=env, check=True, capture_output=True, text=True, timeout=180)
    stats = json.loads(out.stdout)
    if (directory / 'result.bin').read_bytes() != capture.result:
        raise ValueError(f'terminal graph differs in {arm} arm')
    if not trace:
        return stats, None
    if (directory / 'frontiers.bin').read_bytes() != capture.trace:
        raise ValueError(f'frontier trace differs in {arm} arm')
    visits = [count for count, in VISITS.iter_unpack((directory / 'frontiers.visits').read_bytes())]
    if len(visits) != len(capture.widths) or sum(visits) != stats['bridge_visits']:
        raise ValueError(f'bridge visits differ from wave count or sum in {arm} arm')
    return stats, visits


def summarize(passes, protocol):
    if [[row['arm'] for row in batch] for batch in passes] != protocol['orders']:
        raise ValueError('run order differs from protocol')
    for batch in passes:
        for row in batch:
            if (type(row['ns']) is not int or row['ns'] <= 0
                    or any(type(row[key]) is not int or row[key] < 0 for key in PHASES)
                    or sum(row[key] for key in PHASES) > row['ns']):
                raise ValueError('invalid phase timer record')
    median_ns = {arm: {key: statistics.median(row[key] for batch in passes for row in batch if row['arm'] == arm)
                       for key in ('ns', *PHASES)} for arm in ARMS}
    denominator = median_ns['once']['resolve_ns']
    ratio = median_ns['both']['resolve_ns'] / denominator if denominator else None
    return {'median_ns': median_ns, 'resolution_ratio': ratio,
            'prediction_hit': ratio is not None and ratio >= protocol['minimum_resolution_ratio']}


def _cases(archive):
    synthetic = {name: (spec, literal) for name, spec, literal in _fixtures()}
    graphs = {row['case']['id']: row for row in read(PREDICATE)['measurements']}
    for prior in archive['correctness']:
        name = prior['id']
        if name in synthetic:
            spec, literal = synthetic[name]
            capture = _Capture({'schedule': 'fifo', 'seed': None}, literal)
            capture.reduce(spec, label=name)
        else:
            original = graphs[name]
            case = original['case']
            capture = _Capture(case, case['depth'] == 3)
            observed = run(case, capture)
            if observed['output'] != original['result']['output'] or capture.widths != original['result']['wave_sizes']:
                raise ValueError(f'frozen predicate oracle mismatch: {name}')
        yield prior, capture


def report(binary, *, measure):
    protocol, archive = _registered()
    workloads = {row['id'] for row in archive['timings']}
    correctness, timings = [], []
    with TemporaryDirectory(prefix='cpu-paths-') as scratch:
        directory = Path(scratch)
        for prior, capture in _cases(archive):
            name = prior['id']
            digests = {'input_sha256': sha256(capture.input).hexdigest(),
                       'result_sha256': sha256(capture.result).hexdigest(),
                       'frontiers_sha256': sha256(capture.trace).hexdigest()}
            if any(value != prior[key] for key, value in digests.items()):
                raise ValueError(f'CPU reference digest differs: {name}')
            (directory / 'graph.bin').write_bytes(capture.input)
            measured = {arm: _invoke(binary, directory, capture, arm, trace=True) for arm in ARMS}
            if any(_stable(stats) != prior['workers']['1'] for stats, _ in measured.values()):
                raise ValueError(f'measured wave metrics differ: {name}')
            if any(both != 2 * once for both, once in zip(measured['both'][1], measured['once'][1], strict=True)):
                raise ValueError(f'a wave does not have exactly half the bridge visits: {name}')
            if name in SYNTHETIC_VISITS and measured['once'][1] != SYNTHETIC_VISITS[name]:
                raise ValueError(f'synthetic component does not match its direct bridge count: {name}')
            totals = {arm: stats['bridge_visits'] for arm, (stats, _) in measured.items()}
            correctness.append({'id': name, **digests, 'waves': prior['workers']['1']['waves'],
                                'bridges': totals, 'once_wave_visits': measured['once'][1]})
            if not measure or name not in workloads:
                continue
            for arm in ARMS:
                _invoke(binary, directory, capture, arm, trace=False)
            passes = []
            for order in protocol['orders']:
                batch = []
                for arm in order:
                    stats, _ = _invoke(binary, directory, capture, arm, trace=False)
                    if _stable(stats) != prior['workers']['1'] or stats['bridge_visits'] != totals[arm]:
                        raise ValueError(f'timed arm differs from exact trace evidence: {name}/{arm}')
                    batch.append({'arm': arm, **{key: stats[key] for key in ('ns', *PHASES)}})
                passes.append(batch)
            summary = summarize(passes, protocol)
            timings.append({'id': name, 'passes': passes, **summary})
            print(name, json.dumps(summary), flush=True)
    if len(correctness) != 18:
        raise ValueError('expected 18 correctness cases')
    return {'format': FORMAT, 'reference_sha256': hash_file(CPU), 'protocol_sha256': _text_hash(PROTOCOL),
            'runner_sha256': _text_hash(Path(__file__)),
            'sources_sha256': {name: sha256(content.encode()).hexdigest() for name, content in _sources().items()},
            'correctness': correctness, 'timings': timings,
            'prediction_hits': sum(row['prediction_hit'] for row in timings),
            'host': {'os': platform.platform(), 'binary_sha256': hash_file(binary), 'cpus': os.cpu_count(),
                     'python': platform.python_version(), 'rustc': subprocess.check_output(['rustc', '-vV'], text=True)}}


def verify_summary(report):
    protocol, archive = _registered()
    if [row['id'] for row in report['timings']] != [row['id'] for row in archive['timings']]:
        raise ValueError('timing workload order differs from protocol')
    summaries = [summarize(row['passes'], protocol) for row in report['timings']]
    if (any(rec != {key: row[key] for key in rec} for rec, row in zip(summaries, report['timings'], strict=True))
            or sum(row['prediction_hit'] for row in summaries) != report['prediction_hits']):
        raise ValueError('timing summaries differ from the raw measurements')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--prepare', type=Path)
    modes.add_argument('--output', type=Path)
    modes.add_argument('--verify', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--measure-output', type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
        return
    if args.binary is None or (args.measure_output and not args.verify):
        parser.error('provide --binary and use --measure-output only with --verify')
    fresh = report(args.binary.resolve(), measure=args.output is not None or args.measure_output is not None)
    if args.verify:
        expected = read(args.verify)
        verify_summary(expected)
        exclude = {'timings', 'host', 'prediction_hits'}
        if canonical({k: v for k, v in expected.items() if k not in exclude}) != canonical(
                {k: v for k, v in fresh.items() if k not in exclude}):
            parser.exit(1, 'one-walk evidence differs from independent reconstruction\n')
    output = args.output or args.measure_output
    if output:
        verify_summary(fresh)
        write(output, fresh)
    print(f"Verified {len(fresh['correctness'])} complete frontier and bridge traces")


if __name__ == '__main__':
    main()
