"""Compile strict balanced Boolean predicates using gamma and epsilon only."""

from ic_m21_runtime import _erase, _frame
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import loop
from lafont_ic_macro_builder import build_M_star, macro_connect

from .balanced_transfer import _balance, _read_spine


def reply_packet(net, bit):
    return _frame(net, [loop(net), control_packet(bit).open_root(net)])


def _select(net, control, yes, no):
    reader = build_M_star(net, 3)
    macro_connect(net, control, reader.principal)
    bit, select, selected = reader.auxiliaries
    _erase(net, bit)
    macro_connect(net, select, _frame(net, [yes, no]))
    return selected


def _gate(net, ready, data):
    cell = net.cell('g')
    macro_connect(net, ready, (cell, 0))
    macro_connect(net, data, (cell, 1))
    return cell, 2


def _unpack(net, packet):
    reader = build_M_star(net, 2)
    macro_connect(net, packet, reader.principal)
    return reader.auxiliaries


def _synchronize(net, left_ready, right_ready, result):
    return _gate(net, _gate(net, right_ready, left_ready), result)


def _merge(net, left, right, reply):
    left_ready, left_control = _unpack(net, left)
    right_ready, right_control = _unpack(net, right)
    value = _select(net, left_control, right_control, control_packet(False).open_root(net))
    output = _select(net, value, reply(True), reply(False))
    return _synchronize(net, left_ready, right_ready, output)


def conjunction(net, packets, reply=None):
    """Reduce ordered packet leaves to one reply through a balanced tree."""
    if not packets:
        raise ValueError('conjunction needs at least one coordinate')

    def make_reply(bit):
        return reply_packet(net, bit)

    def attach(start, stop, output):
        if stop - start == 1:
            return packets[start]
        middle = (start + stop) // 2
        left = attach(start, middle, make_reply)
        right = attach(middle, stop, make_reply)
        return _merge(net, left, right, output)

    return attach(0, len(packets), reply or make_reply)


def build_component(hidden, count, *, net=None, boundary_prefix=''):
    if type(hidden) is not str or len(hidden) < 2 or set(hidden) - {'0', '1'}:
        raise ValueError('hidden must be a binary word of length at least two')
    if type(count) is not int or count < 0:
        raise ValueError('count must be a non-negative integer')
    supplied_net = net is not None
    if net is None:
        net = Net()
    replies, readers = {}, []
    for serial in range(count):
        reader = build_M_star(net, len(hidden))
        readers.append(reader.principal[0])
        macro_connect(net, reader.principal, net.boundary(f'{boundary_prefix}REQ_{serial}'))

        def reply(bit):
            root = reply_packet(net, bit)
            replies[root[0]] = {'role': 'response', 'bit': int(bit), 'serial': serial}
            return root

        arguments = []
        for wire, hidden_bit in zip(reader.auxiliaries, hidden, strict=True):
            argument = build_M_star(net, 2)
            macro_connect(net, wire, argument.principal)
            selector, returned = argument.auxiliaries
            options = [reply_packet(net, bit) for bit in (hidden_bit == '0', hidden_bit == '1', True)]
            macro_connect(net, selector, _frame(net, options))
            arguments.append(returned)
        result = conjunction(net, arguments, reply)
        macro_connect(net, result, net.boundary(f'{boundary_prefix}RESP_{serial}'))
    if not supplied_net:
        net.check()
    return net, replies, readers


def balance_requests(net, request_cells, reader_cells, depth):
    """Rotate both request frames and return each hidden coordinate reader."""
    coordinates = {}
    for serial, (request, reader) in enumerate(zip(request_cells, reader_cells, strict=True)):
        cells, leaves = _read_spine(net, request, depth, 1)
        _balance(net, cells, leaves, 1)
        cells, leaves = _read_spine(net, reader, depth, 2)
        for index, (cell, port) in enumerate(leaves):
            if port != 0 or net.nodes.get(cell) != 'g' or cell in coordinates:
                raise ValueError('coordinate does not have a unique gamma reader')
            coordinates[cell] = (serial, index)
        _balance(net, cells, leaves, 2)
    return coordinates
