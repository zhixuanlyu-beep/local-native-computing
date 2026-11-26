"""Scale the existing M5 distribution protocol with independent task targets."""

from collections import Counter, defaultdict
from functools import cache

from ic_coherent_feedback import spec_digest
from ic_composition_certificates import full_match
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_reuse_benchmarks import build_benchmark, make_packet
from ic_structure_capsules import build_capsule
from ic_structure_reuse import _protocol, expected, inputs, predicted_census, task_inputs

from .fixtures import ROOT
from .storage import digest, read


M5_COST = {'literal': (15011, 19902, 15073), 'native_fanout': (3275, 36102, 5477),
           'retained_chain': (3275, 36102, 5029)}


@cache
def _library():
    return inputs()


@cache
def _archived_packets():
    report = read(ROOT / 'results' / 'structure_reuse.json.gz')
    return {row['expected_packet_sha256']: GraphSpec.from_dict(row['retained_artifact']['spec'])
            for row in report['producers'] if row['status'] == 'passed'}


def _tree(leaves):
    if leaves not in (8, 32, 128, 512):
        raise ValueError('unexpected tree leaf count')
    net = Net()

    def build(size, level):
        if size == 1:
            return net.cell('e'), 0
        head = net.cell('g' if level % 2 == 0 else 'd')
        for port in (1, 2):
            net.link((head, port), build(size // 2, level + 1))
        return head, 0

    net.link(build(leaves, 0), net.boundary('ROOT'))
    return GraphSpec.from_net(net)


@cache
def _workload(name):
    library = _library()
    if not name.startswith('tree_'):
        item = next(row for row in library['workloads'] if row['name'] == name)
        return item, _archived_packets()[spec_digest(item['packet'].to_dict())], library['gate']
    component = _tree(int(name.removeprefix('tree_')))
    capsule = build_capsule(component)
    item = {'name': name, 'component': component, 'capsule': capsule, 'task': None,
            'input_labels': (), 'output_labels': (), 'input_reprs': (), 'output_reprs': (),
            'erase_ports': ('ROOT',)}
    return item, make_packet(capsule.code), library['gate']


def _observe(built, events):
    names = {cell: f'c{index}' for index, cell in enumerate(built.net.nodes)}
    watched = defaultdict(list)
    for cell, kind in ((built.producer_fan, 'source-copy'), (built.common_unpack_head, 'source-delivery'),
                       (built.reserve_gate, 'reserve'), (built.reserve_eraser, 'dispose')):
        if cell is not None:
            watched[names[cell]].append((kind, None))
    frames = {}
    for stage in built.stages:
        index = stage['index']
        for field, kind in (('grant_gate', 'grant'), ('copy_head', 'copy'), ('decoder_head', 'decode'),
                            ('unpack_head', 'unpack'), ('ready_fork', 'ready')):
            if stage[field] is not None:
                watched[names[stage[field]]].append((kind, index))
        cells, head = [], stage['unpack_head']
        while built.net.nodes.get(head) == 'g':
            cells.append(names[head])
            other, port = built.net.adj[(head, 2)]
            if port != 0:
                break
            head = other
        frames[index] = cells

    def on_pair(step, pair, net):
        for cell in pair:
            for kind, stage in watched.get(cell, ()):
                event = {'kind': kind, 'stage': stage, 'step': step,
                         'pair': list(pair), 'kinds': [net.nodes[c] for c in pair]}
                if kind == 'ready':
                    event['frame_cells_remaining'] = [c for c in frames[stage] if c in net.nodes]
                events.append(event)

    return on_pair, [names[cell] for cell in built.source_ids]


def run(case, audit):
    name, tasks, strategy, disposition = (case[key] for key in
                                          ('workload', 'tasks', 'strategy', 'disposition'))
    with audit.timed('encode'):
        item, packet, gate = _workload(name)
        vectors = task_inputs(item, tasks)
    with audit.timed('construction'):
        built = build_benchmark(item, packet, tasks, strategy, disposition, vectors, gate, max_tasks=64)
        events = []
        on_pair, source_cells = _observe(built, events)
        categories = dict(Counter(built.initial_categories.values()))
    terminal = audit.reduce(built.net, label='reuse', on_pair=on_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        target = expected(item, tasks, disposition)
        if not full_match(terminal, target) or any(cell in terminal.nodes for cell in source_cells):
            raise ValueError('native reuse terminal or source consumption differs from the reference')
        violations = _protocol(built, events, strategy, disposition)
        if violations:
            raise ValueError(f'native reuse order differs from the protocol: {violations[0]}')
        if audit.stages[-1]['rule_census'] != dict(predicted_census(item, packet, tasks, strategy, disposition)):
            raise ValueError('native reuse rule census differs from the independent cost derivation')
    totals = audit.totals()
    if case.get('legacy') and tuple(totals[key] for key in ('I', 'W', 'P')) != M5_COST[strategy]:
        raise ValueError('four-task Gamma reuse differs from the archived M5 counts')
    output = {'task_inputs': [list(bits) for bits in vectors], 'completed_tasks': tasks,
              'retained_reserve': disposition == 'retain1',
              'verified_target_sha256': digest(GraphSpec.from_net(target).to_dict())}
    return {'output': output, 'events': events, 'probe_count': 0}
