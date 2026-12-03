"""Check native block transfers, literal traces, and scalable transcript reconstruction."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from ic_observer_rounds import words
from ic_research_artifacts import GraphSpec
from ic_scale.observation import prefix_index
from ic_scale.storage import read
from observer_native.stream import recover_prefix
from observer_native.stream_campaign import PROTOCOL, execute, inventory, observer_cell_count, verify_transfers
from observer_native.stream_observer import build_observer


def complete_record(hidden, blocks):
    start, record = 0, []
    for width in blocks:
        for size in range(width):
            for tail in words(size):
                probe = hidden[:start] + tail
                record.append([prefix_index(probe), int(hidden.startswith(probe + '1'))])
        start += width
    return record


class StreamObserverIntegrity(unittest.TestCase):
    def test_long_transcript_reconstructs_without_enumerating_hidden_words(self):
        hidden = '0110101010010111' * 8
        blocks = [4] * 32
        record = complete_record(hidden, blocks)

        def local_words(width):
            self.assertLess(width, 4)
            return words(width)

        with patch('observer_native.stream.words', side_effect=local_words):
            self.assertEqual(recover_prefix(record, blocks),
                             (hidden, [hidden[i:i+4] for i in range(0, len(hidden), 4)]))
        with self.assertRaisesRegex(ValueError, 'whole block'):
            recover_prefix(record[:-1], blocks)

    def test_literal_reduction_matches_every_pilot_trace_and_transfer(self):
        protocol = read(PROTOCOL)
        for case in inventory(protocol, 'pilot'):
            job = case, protocol['budget'], protocol['case_seconds']
            fast = execute(job)
            with patch('observer_native.stream.PredicateGraphSpec', GraphSpec):
                literal = execute(job)
            self.assertEqual(literal['status'], 'passed', literal['reason'])
            self.assertEqual(fast, literal)

    def test_serial_slots_and_local_alternatives_have_exact_size(self):
        for blocks in ([2], [1, 2], [2, 1], [2, 2, 2], [3, 4]):
            depth = sum(blocks)
            net, requests, readers, bundles = build_observer(depth, blocks)
            self.assertLessEqual(set(net.nodes.values()), {'g', 'e'})
            self.assertEqual(len(net.nodes), observer_cell_count(depth, blocks))
            self.assertEqual(len(readers), sum(2**width - 1 for width in blocks))
            self.assertEqual(len(requests), len(readers) + 1)  # The completion anchor.
            self.assertEqual(len(bundles), sum(2**width for width in blocks[:-1]))

    def test_swapping_native_bundle_roots_invalidates_the_terminal_record(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))

        def switched(depth, blocks):
            net, anchors, readers, bundles = build_observer(depth, blocks)
            roots = {bundle['bits']: (cell, 0) for cell, bundle in bundles.items() if bundle['block'] == 0}
            left, right = roots['0'], roots['1']
            left_peer, right_peer = net.adj[left], net.adj[right]
            net.adj[left], net.adj[right] = right_peer, left_peer
            net.adj[right_peer], net.adj[left_peer] = left, right
            net.check()
            return net, anchors, readers, bundles

        with patch('observer_native.stream.build_observer', side_effect=switched):
            row = execute((case, protocol['budget'], protocol['case_seconds']))
        self.assertEqual(row['status'], 'failed')
        self.assertRegex(row['reason'], 'transcript|bundle bits')

    def test_tampered_transfer_chronology_and_bits_are_rejected(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))
        row = execute((case, protocol['budget'], protocol['case_seconds']))
        self.assertEqual(row['status'], 'passed', row['reason'])
        result = row['result']
        boundaries = result['batch_boundaries']
        wrong_time = deepcopy(result)
        wrong_time['details']['transfers'][0]['step'] = boundaries[0]['last_reply']
        with self.assertRaisesRegex(ValueError, 'round causality'):
            verify_transfers(wrong_time, boundaries)
        wrong_bits = deepcopy(result)
        event = wrong_bits['details']['transfers'][0]
        event['bits'] = '1' if event['bits'] == '0' else '0'
        with self.assertRaisesRegex(ValueError, 'bundle bits'):
            verify_transfers(wrong_bits, boundaries)


if __name__ == '__main__':
    unittest.main()
