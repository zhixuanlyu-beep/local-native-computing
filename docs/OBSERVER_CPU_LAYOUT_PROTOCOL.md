# Registered within-pass CPU layout ranking

The frame and strict predicate layouts return the same query record
with the same round and probe budgets. The frame layout has fewer
primitive waves and takes fewer interactions in the depth-24 archive.
Previous Windows medians on the six-round all-one run suggest that
lower symbolic costs may still give a higher wall time. Those earlier
timing studies evaluated the layouts in separate workload batches.

Use the frozen native reducer and the three registered depth-24 words
for both six and eight rounds. For each word and plan, interleave the
frame and strict graphs at one and four threads. Each graph must match
the frozen predicate transcript, work, wave widths and terminal record.
For each arm, also compare its full native frontier and terminal
matching against the numeric-order Python reference. The all-one
graphs have an additional frozen CPU archive to match.

Run one untimed calibration per arm and eight timed passes per word and
plan. The four registered orders each appear twice. Each arm occurs
twice in each position and each ordered adjacent pair appears twice.
The timing interval is complete normalization, with the three standard
phase timers retained. Compare matched arms within each pass and use
the median of ratios across the eight passes.

For six rounds and one thread, predict that the strict graph is at
least `1.05` times faster than the frame graph for at least two of the
three words on Windows. On Linux, predict that the frame graph is at
least `1.05` times faster for at least two of the same three words.
Report all 12 layout contrasts, all raw samples, and the cases that
reverse the symbolic ranking. Windows and Linux denote recorded host
configurations. The design controls timing order within each host.
