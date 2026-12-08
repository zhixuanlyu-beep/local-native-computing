"""Build fixed serial slots and native transfers of learned prefix blocks."""

from dataclasses import dataclass

from ic_m21_runtime import _erase, _frame, completion_gate
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import gate_port, loop
from lafont_ic_macro_builder import build_M, build_M_star, build_selector, macro_connect


@dataclass(frozen=True, slots=True)
class _Slot:
    request: tuple
    ready: tuple
    select: tuple
    selected: tuple
    arguments: list[tuple]
    tag_bits: list[tuple]


def _atom(net, bit):
    return loop(net) if bit == '1' else (net.cell('e'), 0)


def _argument(net, ordinal):
    selector = build_selector(net, 3, ordinal)
    return _frame(net, [selector.principal, selector.auxiliaries[0]])


def _pack_bundle(net, roots):
    """Build the ordered M frame without naming temporary bundle ports."""
    current = roots[0]
    for right in roots[1:]:
        cell = net.cell('g')
        macro_connect(net, current, (cell, 1))
        macro_connect(net, right, (cell, 2))
        current = cell, 0
    return current


def _bundle_reader(net, block, width):
    """Build the mirrored frame with distinct, named outputs for later slots."""
    leaves = [net.boundary(f'block-{block}-receive-{i}') for i in range(width)]
    current = leaves[0]
    for right in leaves[1:]:
        cell = net.cell('g')
        macro_connect(net, right, (cell, 1))
        macro_connect(net, current, (cell, 2))
        current = cell, 0
    return current, leaves


def build_observer(depth, blocks):
    """Prepare one request per serial and alternatives only for local block words."""
    if (type(depth) is not int or depth < 2 or not blocks
            or any(type(b) is not int or b < 1 for b in blocks) or sum(blocks) != depth):
        raise ValueError('expected positive block widths summing to depth')
    tails_by_block = [[tail for length in range(width) for tail in words(length)] for width in blocks]
    q = sum(map(len, tails_by_block))
    net = Net()
    anchors, transfers, readers = {}, {}, []
    record = build_M(net, q)
    macro_connect(net, record.principal, net.boundary('RECORD'))
    slots = []
    sections = []
    prefix_width = 0
    for index, tails in enumerate(tails_by_block):
        start = len(slots)
        for tail in tails:
            serial = len(slots)
            args = [net.boundary(f'stream-arg-{serial}-{pos}') for pos in range(prefix_width)]
            tags = [net.boundary(f'stream-tag-{serial}-{pos}') for pos in range(prefix_width)]
            suffix = [_argument(net, int(bit) + 1) for bit in tail + '1']
            padding = '0' * (depth - prefix_width - len(tail) - 1)
            suffix.extend(_argument(net, 3) for _ in padding)
            request = _frame(net, args + suffix)
            anchors[request[0]] = {'role': 'request', 'serial': serial, 'block': index, 'tail': tail}
            tag = _frame(net, [_atom(net, bit) for bit in padding + '1'] + tags
                         + [_atom(net, bit) for bit in tail])
            incoming = build_M_star(net, 2)
            readers.append(incoming.principal[0])
            macro_connect(net, incoming.principal, net.boundary(f'RESP_{serial}'))
            ready, packet = incoming.auxiliaries
            control = build_M_star(net, 3)
            macro_connect(net, control.principal, packet)
            bit, select, selected = control.auxiliaries
            macro_connect(net, _frame(net, [tag, bit]), record.auxiliaries[serial])
            slots.append(_Slot(request, ready, select, selected, args, tags))
        sections.append((start, len(slots), prefix_width))
        prefix_width += blocks[index]

    for index, (start, end, prefix_width) in enumerate(sections):
        if end == len(slots):
            for slot in slots[start:end]:
                _erase(net, slot.select)
                _erase(net, slot.selected)
            continue
        width = blocks[index]
        later_slots = slots[end:]
        targets = [(slot.arguments[pos], slot.tag_bits[pos])
                   for slot in later_slots for pos in range(prefix_width, prefix_width + width)]
        reader, ports = _bundle_reader(net, index, 1 + 2 * len(targets))
        for (argument, tag), argument_out, tag_out in zip(targets, ports[1::2], ports[2::2], strict=True):
            macro_connect(net, argument, argument_out)
            macro_connect(net, tag, tag_out)

        def bundle(bits):
            package = [loop(net)]
            for _ in later_slots:
                for bit in bits:
                    package.extend((_argument(net, int(bit) + 1), _atom(net, bit)))
            root = _pack_bundle(net, package)
            transfers[root[0]] = {'block': index, 'bits': bits, 'partner': reader[0]}
            return root

        current = bundle('0' * width)
        for slot, tail in zip(slots[start:end], tails_by_block[index], strict=True):
            proposal = bundle((tail + '1').ljust(width, '0'))
            macro_connect(net, slot.select, _frame(net, [proposal, current]))
            current = slot.selected
        macro_connect(net, current, reader)
        _erase(net, slots[end - 1].ready)
        gated, _ = gate_port(net, completion_gate(), ports[0], slots[end].request)
        macro_connect(net, gated, net.boundary(f'REQ_{end}'))

    for start, end, _ in sections:
        for serial in range(start + 1, end):
            gated, _ = gate_port(net, completion_gate(), slots[serial - 1].ready, slots[serial].request)
            macro_connect(net, gated, net.boundary(f'REQ_{serial}'))
    macro_connect(net, slots[0].request, net.boundary('REQ_0'))
    done, gate = gate_port(net, completion_gate(), slots[-1].ready, loop(net))
    macro_connect(net, done, net.boundary('DONE'))
    anchors[gate] = {'role': 'completion'}
    net.check()
    return net, anchors, readers, transfers
