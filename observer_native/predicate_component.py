"""Structured coordinate predicates for native prefix observation.

The hidden word is encoded once for each active request slot.  At every
coordinate the request supplies a three-way selector.  Ordinal one accepts
zero, ordinal two accepts one, and ordinal three accepts either value.  The
component returns the ordinary M21 reply packet, so its reply root can be
used by the existing observer protocol.

All selection, conjunction, erasure, and continuation routing happen through
the primitive interaction rules.  Python inspects the hidden word only while
constructing its literal graph; no branch of the runtime consults it.
"""

from __future__ import annotations

from ic_m21_runtime import _erase, _frame
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import loop
from lafont_ic_macro_builder import build_M_star, build_selector, macro_connect


WILDCARD = 3


def _check_prefix(prefix):
    if type(prefix) is not str or set(prefix) - {"0", "1"}:
        raise ValueError("prefix must be a binary word")


def _check_depth(depth):
    if type(depth) is not int or depth < 2:
        raise ValueError("depth must be an integer of at least two")


def query_packet(net, prefix, depth):
    """Build the direct ``depth``-argument root for a prefix predicate.

    Each argument frame contains a three-way selector principal followed by
    the port through which the component returns the selected control packet.
    The first ``len(prefix)+1`` arguments select the bits of ``prefix``
    followed by one.  Remaining arguments are wildcards.

    The caller connects the returned root directly to a component request
    boundary.  The returned selector output ports are construction-only
    endpoints and are attached by :func:`build_component`.
    """
    _check_prefix(prefix)
    _check_depth(depth)
    if len(prefix) >= depth:
        raise ValueError("a prefix predicate needs one explicit final coordinate")

    ordinals = [int(bit) + 1 for bit in prefix + "1"]
    ordinals += [WILDCARD] * (depth - len(prefix) - 1)
    arguments = []
    for ordinal in ordinals:
        selector = build_selector(net, 3, ordinal)
        arguments.append(_frame(net, [selector.principal, selector.auxiliaries[0]]))
    return _frame(net, arguments)


def build_component(hidden, count, *, net=None, boundary_prefix=""):
    """Build one structured predicate component for each request slot.

    The component accepts a request whose root is the ``depth``-argument
    menu from :func:`query_packet`.  Each coordinate selector chooses a
    control packet for the hidden bit.  The selected control is unpacked and
    its selector drives an AND branch.  ``replies`` maps each anchored reply
    root to its response metadata.  ``readers`` contains the request-root
    gamma address of every slot, in serial order.
    """
    if type(hidden) is not str or len(hidden) < 2 or set(hidden) - {"0", "1"}:
        raise ValueError("hidden must be a binary word of length at least two")
    if type(count) is not int or count < 0:
        raise ValueError("count must be a non-negative integer")
    depth = len(hidden)

    supplied_net = net is not None
    if net is None:
        net = Net()
    replies = {}
    readers = []
    for serial in range(count):
        # The request root is M_d itself.  Its auxiliary ports are the d
        # coordinate arguments, in order.
        launch = build_M_star(net, depth)
        readers.append(launch.principal[0])
        macro_connect(net, launch.principal, net.boundary(f"{boundary_prefix}REQ_{serial}"))

        def reply(bit):
            root = _frame(net, [loop(net), control_packet(bit).open_root(net)])
            replies[root[0]] = {"role": "response", "bit": int(bit), "serial": serial}
            return root

        current = reply(True)
        # The AND fold runs right-to-left.  Every coordinate has its own false
        # reply so a failing test cannot share a consumed packet with another.
        for endpoint, hidden_bit in reversed(tuple(zip(launch.auxiliaries, hidden, strict=True))):
            argument = build_M_star(net, 2)
            macro_connect(net, endpoint, argument.principal)
            selector, returned = argument.auxiliaries
            options = [control_packet(bit).open_root(net)
                       for bit in (hidden_bit == "0", hidden_bit == "1", True)]
            macro_connect(net, selector, _frame(net, options))

            control = build_M_star(net, 3)
            macro_connect(net, returned, control.principal)
            bit, select, selected = control.auxiliaries
            _erase(net, bit)
            macro_connect(net, select, _frame(net, [current, reply(False)]))
            current = selected
        macro_connect(net, current, net.boundary(f"{boundary_prefix}RESP_{serial}"))
    if supplied_net:
        # The caller may attach request material after this component is
        # constructed.  Its subsequent net.check() validates the join.
        return net, replies, readers
    net.check()
    return net, replies, readers
