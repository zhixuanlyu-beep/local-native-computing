"""Build requests that share a launch and a native all-reply barrier."""

from ic_m21_runtime import _erase, _frame, completion_gate
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import gate_port, loop
from lafont_ic_macro_builder import build_M, build_M_star, macro_connect

from .stream_observer import _Slot, _argument, _atom, _bundle_reader, _pack_bundle


def _join(net, ready_ports):
    if len(ready_ports) == 1:
        return ready_ports[0]
    middle = len(ready_ports) // 2
    left = _join(net, ready_ports[:middle])
    right = _join(net, ready_ports[middle:])
    output, _ = gate_port(net, completion_gate(), right, left)
    return output


def _request_packet(net, requests):
    if len(requests) == 1:
        return requests[0]
    middle = len(requests) // 2
    left, left_reader = _request_packet(net, requests[:middle])
    right, right_reader = _request_packet(net, requests[middle:])
    reader = build_M_star(net, 2)
    for port, child in zip(reader.auxiliaries, (left_reader, right_reader), strict=True):
        macro_connect(net, port, child)
    return _frame(net, [left, right]), reader.principal


def _launch(net, ready, requests):
    packet, reader = _request_packet(net, requests)
    launch, _ = gate_port(net, completion_gate(), ready, packet)
    macro_connect(net, launch, reader)


def _prepare_slot(net, record_port, depth, prefix_width, tail, serial):
    args = [net.boundary(f'batch-arg-{serial}-{pos}') for pos in range(prefix_width)]
    tags = [net.boundary(f'batch-tag-{serial}-{pos}') for pos in range(prefix_width)]
    padding = '0' * (depth - prefix_width - len(tail) - 1)
    suffix = [_argument(net, int(bit) + 1) for bit in tail + '1']
    suffix.extend(_argument(net, 3) for _ in padding)
    request = _frame(net, args + suffix)
    tag = _frame(net, [_atom(net, bit) for bit in padding + '1'] + tags
                 + [_atom(net, bit) for bit in tail])
    incoming = build_M_star(net, 2)
    macro_connect(net, incoming.principal, net.boundary(f'RESP_{serial}'))
    ready, packet = incoming.auxiliaries
    control = build_M_star(net, 3)
    macro_connect(net, control.principal, packet)
    bit, select, selected = control.auxiliaries
    macro_connect(net, _frame(net, [tag, bit]), record_port)
    return _Slot(request, ready, select, selected, args, tags), incoming.principal[0]


def _transfer(net, block, coordinate, width, slots, tails, later, ready, transfers):
    targets = [(slot.arguments[pos], slot.tag_bits[pos])
               for slot in later for pos in range(coordinate, coordinate + width)]
    reader, ports = _bundle_reader(net, block, 1 + 2 * len(targets))
    for (argument, tag), argument_out, tag_out in zip(targets, ports[1::2], ports[2::2], strict=True):
        macro_connect(net, argument, argument_out)
        macro_connect(net, tag, tag_out)

    def bundle(bits):
        contents = [loop(net)]
        for _ in later:
            for bit in bits:
                contents.extend((_argument(net, int(bit) + 1), _atom(net, bit)))
        root = _pack_bundle(net, contents)
        transfers[root[0]] = {'block': block, 'bits': bits, 'partner': reader[0]}
        return root

    current = bundle('0' * width)
    for slot, tail in zip(slots, tails, strict=True):
        proposal = bundle((tail + '1').ljust(width, '0'))
        macro_connect(net, slot.select, _frame(net, [proposal, current]))
        current = slot.selected
    chosen, _ = gate_port(net, completion_gate(), ready, current)
    macro_connect(net, chosen, reader)
    return ports[0]


def build_observer(depth, blocks):
    if (type(depth) is not int or depth < 2 or not blocks
            or any(type(width) is not int or width < 1 for width in blocks) or sum(blocks) != depth):
        raise ValueError('expected positive block widths summing to depth')
    tails_by_block = [[tail for length in range(width) for tail in words(length)] for width in blocks]
    net = Net()
    anchors, transfers, readers = {}, {}, []
    record = build_M(net, sum(map(len, tails_by_block)))
    macro_connect(net, record.principal, net.boundary('RECORD'))
    slots, sections = [], []
    coordinate = 0
    for block, (width, tails) in enumerate(zip(blocks, tails_by_block, strict=True)):
        start = len(slots)
        for tail in tails:
            serial = len(slots)
            slot, reader = _prepare_slot(net, record.auxiliaries[serial], depth, coordinate, tail, serial)
            anchors[slot.request[0]] = {'role': 'request', 'serial': serial, 'block': block, 'tail': tail}
            slots.append(slot)
            readers.append(reader)
        sections.append((start, len(slots), coordinate))
        coordinate += width

    launch_token = None
    for block, (start, end, coordinate) in enumerate(sections):
        current = slots[start:end]
        requests = [(slot.request, net.boundary(f'REQ_{serial}'))
                    for serial, slot in enumerate(current, start)]
        if launch_token is None:
            for request, reader in requests:
                macro_connect(net, request, reader)
        else:
            _launch(net, launch_token, requests)
        ready = _join(net, [slot.ready for slot in current])
        if end < len(slots):
            launch_token = _transfer(net, block, coordinate, blocks[block], current,
                                     tails_by_block[block], slots[end:], ready, transfers)
        else:
            for slot in current:
                _erase(net, slot.select)
                _erase(net, slot.selected)
            done, gate = gate_port(net, completion_gate(), ready, loop(net))
            macro_connect(net, done, net.boundary('DONE'))
            anchors[gate] = {'role': 'completion'}

    net.check()
    return net, anchors, readers, transfers
