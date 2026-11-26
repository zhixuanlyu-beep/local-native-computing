"""Native M21 request, response, and retained-record networks."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ic_m21_model import RULES, STRATEGY_SPECS
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net
from ic_program_suspension import append_spec
from ic_research_artifacts import GraphSpec
from ic_result_controlled_library import load_control_library
from ic_safe_program_activation import gate_port, loop, take
from lafont_ic_macro_builder import build_M, build_M_star, build_menu, build_selector, macro_connect


LIBRARY_PATH = Path(__file__).resolve().parent / "results/structure_library.json.gz"


@cache
def completion_gate():
    return load_control_library(LIBRARY_PATH).gate


def _frame(net, ports):
    frame = build_M(net, len(ports))
    for leaf, port in zip(frame.auxiliaries, ports):
        macro_connect(net, leaf, port)
    return frame.principal


def _bit(net, value):
    return loop(net) if value else (net.cell("e"), 0)


def _tag(net, q):
    return _frame(net, [_bit(net, q & 1), _bit(net, q >> 1)])


def _erase(net, port):
    macro_connect(net, port, (net.cell("e"), 0))


def _request(net, q, serial, anchors):
    selector = build_selector(net, 3, q + 1)
    anchors[selector.principal[0]] = {"role": "request", "q": q, "serial": serial}
    return _frame(net, [selector.principal, selector.auxiliaries[0], _tag(net, q)])


def _done(net, ready, anchors):
    out, gate = gate_port(net, completion_gate(), ready, loop(net))
    macro_connect(net, out, net.boundary("DONE"))
    anchors[gate] = {"role": "completion"}


def build_observer(strategy, *, reverse_branch=False):
    recipe = STRATEGY_SPECS[strategy]
    mode = recipe["mode"]
    net = Net()
    anchors = {}
    if mode == "passive":
        _done(net, net.boundary("READY"), anchors)
        net.check()
        return net, anchors, []

    count = 2 if mode == "adaptive" else len(recipe["probes"])
    first = recipe["first"] if mode == "adaptive" else recipe["probes"][0]
    launches = [build_M_star(net, 3) for _ in range(count)]
    macro_connect(net, _request(net, first, 0, anchors), launches[0].principal)
    record = build_M(net, count)
    macro_connect(net, record.principal, net.boundary("RECORD"))
    response_readers = []
    for serial, record_slot in enumerate(record.auxiliaries):
        selector_in, selector_out, tag = launches[serial].auxiliaries
        request = _frame(net, [selector_in, selector_out])
        macro_connect(net, request, net.boundary(f"REQ_{serial}"))
        incoming = build_M_star(net, 2)
        response_readers.append(incoming.principal[0])
        macro_connect(net, incoming.principal, net.boundary(f"RESP_{serial}"))
        ready, packet = incoming.auxiliaries
        control = build_M_star(net, 3)
        macro_connect(net, control.principal, packet)
        bit, selector, selected = control.auxiliaries
        macro_connect(net, _frame(net, [tag, bit]), record_slot)
        if mode == "adaptive" and serial == 0:
            branches = recipe["branches"]
            order = (0, 1) if reverse_branch else (1, 0)
            choices = [_request(net, branches[b], 1, anchors) for b in order]
            macro_connect(net, selector, build_menu(net, choices).principal)
            macro_connect(net, selected, launches[1].principal)
            _erase(net, ready)
        else:
            _erase(net, selector)
            _erase(net, selected)
            if serial + 1 == count:
                _done(net, ready, anchors)
            else:
                q = recipe["probes"][serial + 1]
                out, _ = gate_port(net, completion_gate(), ready, _request(net, q, serial + 1, anchors))
                macro_connect(net, out, launches[serial + 1].principal)
    net.check()
    return net, anchors, response_readers


def build_component(bits, count):
    net = Net()
    anchors = {}
    menus = []
    if count == 0:
        macro_connect(net, loop(net), net.boundary("READY"))
    for serial in range(count):
        replies = []
        for q, bit in enumerate(bits):
            reply = _frame(net, [loop(net), control_packet(bool(bit)).open_root(net)])
            anchors[reply[0]] = {"role": "response", "q": q, "bit": bit, "serial": serial}
            replies.append(reply)
        incoming = build_M_star(net, 2)
        macro_connect(net, incoming.principal, net.boundary(f"REQ_{serial}"))
        menu = build_menu(net, replies).principal
        menus.append(menu[0])
        macro_connect(net, incoming.auxiliaries[0], menu)
        macro_connect(net, incoming.auxiliaries[1], net.boundary(f"RESP_{serial}"))
    net.check()
    return net, anchors, menus


@dataclass
class BuiltCase:
    net: Net
    observer_summary: GraphSpec
    event_map: dict


def build_case(rule, strategy, *, reverse_branch=False):
    observer, observer_anchors, response_readers = build_observer(strategy, reverse_branch=reverse_branch)
    observer_spec = GraphSpec.from_net(observer)
    component, component_anchors, menus = build_component(RULES[rule], len(response_readers))
    component_spec = GraphSpec.from_net(component)
    bindings = {name: take(observer, ("F", name)) for name in component_spec.boundaries}
    names = append_spec(component_spec, observer, bindings)
    component_names = dict(zip(component.nodes, names))
    events = {
        component_names[cell]: {"kind": "g", "partner_kind": "g",
                                "partner": response_readers[anchor["serial"]], **anchor}
        for cell, anchor in component_anchors.items()
    }
    for cell, anchor in observer_anchors.items():
        events[cell] = {"kind": "g", "partner_kind": "g", **anchor}
        if anchor["role"] == "request":
            events[cell]["partner"] = component_names[menus[anchor["serial"]]]
    observer.check()
    return BuiltCase(observer, observer_spec, events)


def build_expected_terminal(record):
    net = Net()
    if record:
        items = [_frame(net, [_tag(net, q), _bit(net, bit)]) for q, bit in record]
        macro_connect(net, _frame(net, items), net.boundary("RECORD"))
    macro_connect(net, loop(net), net.boundary("DONE"))
    net.check()
    return net


def _atom(net, port):
    cell, number = port
    if number != 0:
        raise ValueError("expected a principal Boolean port")
    kind = net.nodes[cell]
    if kind == "e":
        return 0
    if kind == "g" and net.adj[cell, 1] == (cell, 2):
        return 1
    raise ValueError("expected an epsilon or loop")


def decode_terminal(net):
    """Read the retained port graph without observing rule labels or events."""
    if net.active():
        return None
    try:
        if _atom(net, net.adj["F", "DONE"]) != 1:
            return None
        if ("F", "RECORD") not in net.free:
            return []

        def tree(port):
            cell, number = port
            if number != 0 or net.nodes[cell] != "g":
                raise ValueError("record item is not a gamma pair")
            return net.adj[cell, 1], net.adj[cell, 2]

        def entries(root):
            left, right = tree(root)
            try:
                bit = _atom(net, right)
            except ValueError:
                return entries(left) + entries(right)
            lo, hi = tree(left)
            q = _atom(net, lo) + 2 * _atom(net, hi)
            if q > 2:
                raise ValueError("unknown probe tag")
            return [[q, bit]]

        return entries(net.adj["F", "RECORD"])
    except (KeyError, ValueError, RecursionError):
        return None
