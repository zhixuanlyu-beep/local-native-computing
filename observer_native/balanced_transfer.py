"""Rotate the frozen observer's bundle frames while preserving their leaves."""


def _read_spine(net, root, leaf_count, left_port):
    cells, right_leaves = [], []
    endpoint = root, 0
    for _ in range(leaf_count - 1):
        cell, port = endpoint
        if port != 0 or net.nodes.get(cell) != 'g':
            raise ValueError('bundle frame differs from the registered gamma spine')
        cells.append(cell)
        right_leaves.append(net.adj[cell, 3 - left_port])
        endpoint = net.adj[cell, left_port]
    leaves = [endpoint, *reversed(right_leaves)]
    frame = set(cells)
    if len(frame) != len(cells) or any(cell in frame for cell, _ in leaves):
        raise ValueError('bundle frame repeats a cell or uses a frame cell as a leaf')
    return cells, leaves


def _balance(net, cells, leaves, left_port):
    for cell in cells:
        for port in (1, 2):
            endpoint = cell, port
            peer = net.adj[endpoint]
            net.adj[endpoint] = net.adj[peer] = None

    available = iter(cells)

    def attach(start, stop):
        if stop - start == 1:
            return leaves[start]
        cell = next(available)
        middle = (start + stop) // 2
        net.link((cell, left_port), attach(start, middle))
        net.link((cell, 3 - left_port), attach(middle, stop))
        return cell, 0

    attach(0, len(leaves))


def prepare_frames(net, blocks, bundles, *, balanced):
    """Find ready-token pairs and optionally rotate each pack and mirror."""
    counts = [2**width - 1 for width in blocks]
    lengths = [1 + 2 * width * sum(counts[i + 1:]) for i, width in enumerate(blocks)]
    readers, ready_anchors = {}, {}
    for root, bundle in bundles.items():
        count = lengths[bundle['block']]
        partner = bundle['partner']
        if partner not in readers:
            readers[partner] = _read_spine(net, partner, count, 2)
        gate, gate_port = readers[partner][1][0]
        cells, leaves = _read_spine(net, root, count, 1)
        ready, ready_port = leaves[0]
        if (ready_port != 0 or gate_port != 0 or net.nodes.get(ready) != 'g' or net.nodes.get(gate) != 'g'
                or net.adj[ready, 1] != (ready, 2)):
            raise ValueError('the first bundle leaf must connect a ready loop to a launch gate')
        ready_anchors[ready] = {**bundle, 'partner': gate}
        if balanced:
            _balance(net, cells, leaves, 1)
    if balanced:
        for cells, leaves in readers.values():
            _balance(net, cells, leaves, 2)
        net.check()
    return ready_anchors
