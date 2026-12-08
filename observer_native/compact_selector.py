"""Sparse binary selectors and balanced response tables for prefix probes.

The full response table has one leaf for every ``depth``-bit address.  Only
the first ``2**depth - 1`` leaves are admissible queries; the final leaf is
an inert dummy that keeps the menu a complete binary tree.  A request
selector contains only its chosen path and one eraser per unselected
sibling, so it uses exactly ``2 * depth`` cells.
"""

from __future__ import annotations

from ic_m21_runtime import _frame
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import loop
from lafont_ic_macro_builder import Macro, _fresh_boundary, build_M_star, macro_connect


def _check_depth(depth):
    if type(depth) is not int or depth < 1:
        raise ValueError("selector depth must be a positive integer")


def _check_query(depth, query):
    _check_depth(depth)
    if type(query) is not int or not 0 <= query < 2**depth - 1:
        raise ValueError("query must be an admissible non-negative d-bit index")


def build_selector(net, depth, query):
    """Build a path-sized selector for a zero-based ``depth``-bit address.

    The returned principal is the root of the mirrored gamma path.  Its sole
    auxiliary is the free output selected from a complete balanced menu.
    The least-significant address bit chooses the root branch, and bit zero
    follows port two while bit one follows port one.  This matches the menu's
    breadth-first binary leaf order.  The trailing full-table leaf is
    deliberately not addressable.
    """
    _check_query(depth, query)
    output = _fresh_boundary(net, f"S{depth}-{query}-output")
    continuation = output
    for position in range(depth):
        cell = net.cell("g")
        eraser = (net.cell("e"), 0)
        bit = (query >> position) & 1
        if bit:
            net.link((cell, 1), continuation)
            net.link((cell, 2), eraser)
        else:
            net.link((cell, 1), eraser)
            net.link((cell, 2), continuation)
        continuation = (cell, 0)
    return Macro(continuation, (output,))


def _balanced_menu(net, leaves):
    """Join ordered package roots into a complete balanced gamma tree."""
    if not leaves or len(leaves) & (len(leaves) - 1):
        raise ValueError("a balanced menu needs a nonempty power-of-two leaf count")

    def build(start, stop):
        if stop - start == 1:
            return leaves[start]
        middle = (start + stop) // 2
        left = build(start, middle)
        right = build(middle, stop)
        cell = net.cell("g")
        net.link((cell, 1), left)
        net.link((cell, 2), right)
        return (cell, 0)

    return Macro(build(0, len(leaves)), tuple(leaves))


def build_component(bits, count, *, net=None, boundary_prefix=''):
    """Build M21-compatible request/response boundaries and balanced menus.

    ``bits`` contains one response for every admissible prefix and ``count``
    is the number of request/response serials.  Each serial receives the full
    table.  The menu is balanced over all ``len(bits) + 1`` binary addresses;
    the extra leaf is an inert epsilon.  Anchors, boundary names, and returned
    menu identifiers retain the M21 runtime contract. An observer can
    supply its own net and a separate boundary namespace for the component.
    """
    try:
        bits = tuple(bits)
    except TypeError as error:
        raise ValueError("bits must be an iterable of Booleans") from error
    if any(type(bit) is not int or bit not in (0, 1) for bit in bits):
        raise ValueError("every response must be an integer zero or one")
    if len(bits) + 1 & len(bits):
        raise ValueError("len(bits) + 1 must be a power of two")
    if type(count) is not int or count < 0:
        raise ValueError("count must be a non-negative integer")

    if net is None:
        net = Net()
    anchors = {}
    menus = []
    for serial in range(count):
        replies = []
        for q, bit in enumerate(bits):
            reply = _frame(net, [loop(net), control_packet(bool(bit)).open_root(net)])
            anchors[reply[0]] = {
                "role": "response",
                "q": q,
                "bit": bit,
                "serial": serial,
            }
            replies.append(reply)
        replies.append((net.cell("e"), 0))

        incoming = build_M_star(net, 2)
        macro_connect(net, incoming.principal, net.boundary(f"{boundary_prefix}REQ_{serial}"))
        menu = _balanced_menu(net, replies).principal
        menus.append(menu[0])
        macro_connect(net, incoming.auxiliaries[0], menu)
        macro_connect(net, incoming.auxiliaries[1], net.boundary(f"{boundary_prefix}RESP_{serial}"))

    net.check()
    return net, anchors, menus
