"""Command line for frozen suites, report verification, and strategy selection."""

import argparse
import json
from pathlib import Path
import sys

from .analysis import crossovers, select
from .campaign import run_suite, verify_report
from .fixtures import BUDGET, ROOT, SECONDS, WORKERS
from .storage import write


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for suite in ('smoke', 'matrix', 'holdout'):
        mode.add_argument(f'--{suite}', dest='suite', action='store_const', const=suite)
    mode.add_argument('--verify-report', type=Path, metavar='PATH')
    mode.add_argument('--select', type=Path, metavar='PATH')
    mode.add_argument('--compare-holdout', type=Path, metavar='MATRIX_REPORT')
    parser.add_argument('--holdout-report', type=Path, metavar='PATH')
    parser.add_argument('--rerun', action='store_true', help='reconstruct each passed case in fresh worker processes')
    parser.add_argument('--workers', type=int, default=WORKERS)
    parser.add_argument('--seconds', type=int, default=SECONDS, help='wall-time limit for each phase')
    parser.add_argument('--output', type=Path, help='report or holdout-comparison path')
    parser.add_argument('--where', action='append', default=[], metavar='KEY=VALUE')
    parser.add_argument('--max-interactions', type=int, default=BUDGET['interactions'])
    parser.add_argument('--max-live-cells', type=int, default=BUDGET['live_cells'])
    args = parser.parse_args(argv)
    if args.workers < 1 or not 1 <= args.seconds <= SECONDS:
        parser.error('workers must be positive and seconds must be within the eight-hour limit')
    if args.rerun and not args.verify_report:
        parser.error('--rerun requires --verify-report')
    if bool(args.compare_holdout) != bool(args.holdout_report):
        parser.error('--compare-holdout and --holdout-report are required together')
    if args.where and not args.select:
        parser.error('--where requires --select')
    if min(args.max_interactions, args.max_live_cells) < 0:
        parser.error('resource budgets must be nonnegative')
    return parser, args


def main(argv=None):
    parser, args = _arguments(argv)
    try:
        if args.suite:
            path = args.output or ROOT / 'results' / 'ic_scale' / args.suite / 'report.json.gz'
            report = run_suite(args.suite, path, workers=args.workers, seconds=args.seconds,
                               budget={'interactions': args.max_interactions, 'live_cells': args.max_live_cells})
        elif args.verify_report:
            path = args.verify_report
            report, _ = verify_report(path, rerun=args.rerun, workers=args.workers, seconds=args.seconds)
        elif args.select:
            filters = dict(value.split('=', 1) for value in args.where)
            report, published = verify_report(args.select)
            choices = select(published['comparisons'], filters, args.max_interactions, args.max_live_cells)
            print(json.dumps({'suite': report['identity']['suite'], 'status': report['status'],
                              'matched_replays': report['matched_replays'], 'groups': choices}, indent=2))
            return 0
        else:
            matrix, main = verify_report(args.compare_holdout)
            holdout, held = verify_report(args.holdout_report)
            if (matrix['identity']['suite'], holdout['identity']['suite']) != ('matrix', 'holdout'):
                parser.error('the comparison requires the matrix report and the holdout report in that order')
            value = {'matrix_status': matrix['status'], 'holdout_status': holdout['status'],
                     'delivery_status': ('complete' if matrix['status'] == holdout['status'] == 'complete'
                                         else 'incomplete'),
                     'matched_replays': {'matrix': matrix['matched_replays'], 'holdout': holdout['matched_replays']},
                     'crossovers': crossovers(main['paired_differences'], held['paired_differences'])}
            if args.output:
                write(args.output, value)
            else:
                print(json.dumps(value, indent=2))
            return int(value['delivery_status'] != 'complete')
    except (OSError, EOFError, KeyError, TypeError, ValueError) as error:
        print(f'ic_scale: {error}', file=sys.stderr)
        return 1
    print(f'{path} | {report["status"]} | {report["matched_replays"]}/{len(report["rows"])} matched replays')
    return int(report['status'] != 'complete')


if __name__ == '__main__':
    raise SystemExit(main())
