//! Wave contraction in the gamma/epsilon fragment.

use std::io::{self, Write};
use std::ops::Range;
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::Instant;

const NONE: u32 = u32::MAX;
const EMPTY: u8 = b'-';
const MIN_TERMINALS_PER_WORKER: usize = 32;
type Pair = (u32, u32);

pub struct Graph {
    kinds: Vec<u8>,
    boundaries: u32,
    cycles: u32,
    wires: Wires,
}

struct Wires {
    mate: Vec<u32>,
    bridge: Vec<u32>,
    marks: Vec<AtomicU32>,
    terminals: Vec<Pair>,
    old_size: u32,
    epoch: u32,
}

#[derive(Default)]
pub struct Statistics {
    pub work: usize,
    pub waves: u32,
    pub parallel_waves: u32,
    pub max_path: u32,
    pub prepare_ns: u128,
    pub resolve_ns: u128,
    pub commit_ns: u128,
}

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

impl Graph {
    pub fn decode(input: &[u8]) -> io::Result<Self> {
        if !input.starts_with(b"ICW1") || input.len() < 20 {
            return Err(invalid("invalid wave graph header"));
        }
        let read = |i| u32::from_le_bytes(input[i..i + 4].try_into().unwrap());
        let (count, boundaries, cycles, edges) = (read(4), read(8), read(12), read(16));
        let size = count.checked_mul(3).and_then(|n| n.checked_add(boundaries))
            .filter(|&n| n < NONE - 6).ok_or_else(|| invalid("port count overflow"))?;
        let offset = 20usize + count as usize;
        if input.len() != offset + 8 * edges as usize || u64::from(boundaries) > 2 * u64::from(edges) {
            return Err(invalid("invalid graph length"));
        }
        let kinds = input[20..offset].to_vec();
        if kinds.iter().any(|&kind| kind != b'g' && kind != b'e') {
            return Err(invalid("input is outside the gamma/epsilon fragment"));
        }
        let mut graph = Self { kinds, boundaries, cycles, wires: Wires {
            mate: vec![NONE; size as usize], bridge: vec![NONE; size as usize],
            marks: (0..size).map(|_| AtomicU32::new(0)).collect(), terminals: Vec::new(),
            old_size: size, epoch: 0,
        }};
        for i in (offset..input.len()).step_by(8) {
            let (a, b) = (read(i), read(i + 4));
            if a >= size || b >= size || a == b || !graph.live(a) || !graph.live(b)
                || graph.wires.mate[a as usize] != NONE || graph.wires.mate[b as usize] != NONE {
                return Err(invalid("input edges are not a port matching"));
            }
            graph.link(a, b);
        }
        if (0..size).any(|p| graph.live(p) && graph.wires.mate[p as usize] == NONE) {
            return Err(invalid("input graph has unpaired live ports"));
        }
        Ok(graph)
    }

    pub fn encode(&self, out: &mut impl Write) -> io::Result<()> {
        let edges: Vec<_> = self.wires.mate.iter().enumerate().filter_map(|(a, &b)| {
            ((a as u32) < b && self.live(a as u32)).then_some((a as u32, b))
        }).collect();
        out.write_all(b"ICR1")?;
        for n in [self.kinds.len() as u32, self.boundaries, self.cycles, edges.len() as u32] {
            out.write_all(&n.to_le_bytes())?;
        }
        out.write_all(&self.kinds)?;
        for (a, b) in edges {
            out.write_all(&a.to_le_bytes())?;
            out.write_all(&b.to_le_bytes())?;
        }
        Ok(())
    }

    fn live(&self, p: u32) -> bool {
        if p < self.boundaries { return true; }
        let local = p - self.boundaries;
        match self.kinds[(local / 3) as usize] {
            b'g' => true,
            b'e' => local % 3 == 0,
            _ => false,
        }
    }

    fn principal(&self, p: u32) -> bool {
        p >= self.boundaries && (p - self.boundaries) % 3 == 0
    }

    fn link(&mut self, a: u32, b: u32) {
        self.wires.mate[a as usize] = b;
        self.wires.mate[b as usize] = a;
    }

    fn cell_port(&self, index: u32) -> u32 {
        self.boundaries + 3 * index
    }

    fn new_eraser(&mut self) -> io::Result<u32> {
        let root = self.wires.mate.len();
        if root >= (NONE - 3) as usize { return Err(invalid("cell capacity overflow")); }
        self.kinds.push(b'e');
        self.wires.mate.extend([NONE; 3]);
        self.wires.bridge.extend([NONE; 3]);
        self.wires.marks.extend((0..3).map(|_| AtomicU32::new(0)));
        Ok(root as u32)
    }

    pub fn normalize(mut self, pool: &Pool, clock: bool, mut record: impl FnMut(&[Pair], u32) -> io::Result<()>)
        -> io::Result<(Self, Statistics)>
    {
        let mut active = Vec::new();
        let mut next = Vec::new();
        for i in 0..self.kinds.len() as u32 {
            let a = self.cell_port(i);
            let b = self.wires.mate[a as usize];
            if a < b && self.principal(b) {
                active.push((i, (b - self.boundaries) / 3));
            }
        }

        let mut stats = Statistics::default();
        let mut changed = Vec::new();
        while !active.is_empty() {
            let start = clock.then(Instant::now);
            active.sort_unstable();
            stats.work += active.len();
            stats.waves += 1;
            self.wires.epoch = stats.waves;
            self.wires.old_size = self.wires.mate.len() as u32;
            for &(a, b) in &active {
                let (left, right) = (self.cell_port(a), self.cell_port(b));
                match (self.kinds[a as usize], self.kinds[b as usize]) {
                    (b'g', b'g') => {
                        for (i, j) in [(1, 2), (2, 1)] {
                            self.wires.bridge[(left + i) as usize] = right + j;
                            self.wires.bridge[(right + j) as usize] = left + i;
                            changed.extend([left + i, right + j]);
                        }
                    }
                    (b'g', b'e') | (b'e', b'g') => {
                        let gamma = if self.kinds[a as usize] == b'g' { left } else { right };
                        for index in 1..=2 {
                            let port = gamma + index;
                            let fresh = self.new_eraser()?;
                            self.wires.bridge[port as usize] = fresh;
                            self.wires.terminals.push((fresh, port));
                            changed.push(port);
                        }
                    }
                    (b'e', b'e') => {}
                    _ => return Err(invalid("frontier contains a dead cell")),
                }
                self.kinds[a as usize] = EMPTY;
                self.kinds[b as usize] = EMPTY;
            }
            for &port in &changed {
                let old = self.wires.mate[port as usize];
                if self.wires.bridge[old as usize] == NONE {
                    self.wires.terminals.push((old, port));
                }
            }
            let resolve = clock.then(Instant::now);
            let (wires, paths, parallel) = pool.paths(self.wires);
            let commit = clock.then(Instant::now);
            self.wires = wires;
            stats.parallel_waves += u32::from(parallel);
            stats.max_path = stats.max_path.max(paths.max_path);
            for (a, b) in paths.edges {
                self.link(a, b);
                if self.principal(a) && self.principal(b) {
                    next.push(((a - self.boundaries) / 3, (b - self.boundaries) / 3));
                }
            }
            self.cycles = self.cycles.checked_add(self.wires.closed_cycles(&changed))
                .ok_or_else(|| invalid("cycle count overflow"))?;
            record(&active, self.cycles)?;
            for port in changed.drain(..) {
                self.wires.bridge[port as usize] = NONE;
            }
            self.wires.terminals.clear();
            active.clear();
            std::mem::swap(&mut active, &mut next);
            if let (Some(start), Some(resolve), Some(commit)) = (start, resolve, commit) {
                stats.prepare_ns += (resolve - start).as_nanos();
                stats.resolve_ns += (commit - resolve).as_nanos();
                stats.commit_ns += commit.elapsed().as_nanos();
            }
        }
        Ok((self, stats))
    }
}

#[derive(Default)]
struct Paths {
    edges: Vec<Pair>,
    max_path: u32,
}

impl Wires {
    fn paths(&self, range: Range<usize>) -> Paths {
        let mut paths = Paths { edges: Vec::with_capacity(range.len() / 2), max_path: 0 };
        for &(start, inward) in &self.terminals[range] {
            let (mut port, mut length) = if start >= self.old_size {
                self.marks[inward as usize].store(self.epoch, Relaxed);
                (self.mate[inward as usize], 1)
            } else {
                (inward, 0)
            };
            let end = loop {
                let target = self.bridge[port as usize];
                if target == NONE {
                    break port;
                }
                self.marks[port as usize].store(self.epoch, Relaxed);
                length += 1;
                if target >= self.old_size {
                    break target;
                }
                self.marks[target as usize].store(self.epoch, Relaxed);
                port = self.mate[target as usize];
            };
            if start < end {
                paths.edges.push((start, end));
                paths.max_path = paths.max_path.max(length);
            }
        }
        paths
    }

    fn closed_cycles(&self, changed: &[u32]) -> u32 {
        let mut count = 0;
        for &start in changed {
            if self.marks[start as usize].load(Relaxed) == self.epoch { continue; }
            count += 1;
            let mut port = start;
            while self.marks[port as usize].load(Relaxed) != self.epoch {
                let other = self.bridge[port as usize];
                self.marks[port as usize].store(self.epoch, Relaxed);
                self.marks[other as usize].store(self.epoch, Relaxed);
                port = self.mate[other as usize];
            }
        }
        count
    }
}

struct Job {
    wires: Arc<Wires>,
    range: Range<usize>,
}

struct Worker {
    submit: mpsc::Sender<Job>,
    result: mpsc::Receiver<Paths>,
    thread: thread::JoinHandle<()>,
}

pub struct Pool(Vec<Worker>);

impl Pool {
    pub fn new(count: usize) -> Self {
        let mut workers = Vec::with_capacity(count.saturating_sub(1));
        for _ in 1..count {
            let (submit, input) = mpsc::channel::<Job>();
            let (output, result) = mpsc::channel();
            let (ready, started) = mpsc::sync_channel(0);
            let thread = thread::spawn(move || {
                ready.send(()).expect("coordinator starts the worker");
                while let Ok(Job { wires, range }) = input.recv() {
                    let paths = wires.paths(range);
                    drop(wires);
                    if output.send(paths).is_err() { break; }
                }
            });
            started.recv().expect("worker starts before normalization");
            workers.push(Worker { submit, result, thread });
        }
        Self(workers)
    }

    fn paths(&self, wires: Wires) -> (Wires, Paths, bool) {
        let count = self.0.len() + 1;
        let size = wires.terminals.len();
        if count == 1 || size < 2 * count * MIN_TERMINALS_PER_WORKER {
            let paths = wires.paths(0..size);
            return (wires, paths, false);
        }
        let shared = Arc::new(wires);
        for (id, worker) in self.0.iter().enumerate() {
            let range = size * (id + 1) / count .. size * (id + 2) / count;
            worker.submit.send(Job { wires: Arc::clone(&shared), range }).expect("worker alive");
        }
        let mut paths = shared.paths(0..size / count);
        for worker in &self.0 {
            let partial = worker.result.recv().expect("worker finished");
            paths.edges.extend(partial.edges);
            paths.max_path = paths.max_path.max(partial.max_path);
        }
        (Arc::try_unwrap(shared).ok().expect("all workers released the wave"), paths, true)
    }
}

impl Drop for Pool {
    fn drop(&mut self) {
        for Worker { submit, result: _, thread } in self.0.drain(..) {
            drop(submit);
            let _ = thread.join();
        }
    }
}
