use std::fs::{self, File};
use std::io::{self, BufWriter, Write};
use std::time::Instant;

use observer_wave::{Graph, Pool};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args_os().skip(1);
    let input = args.next().ok_or("expected input, result, worker count, and optional trace")?;
    let output = args.next().ok_or("expected result path")?;
    let workers: usize = args.next().ok_or("expected worker count")?.to_string_lossy().parse()?;
    let trace = args.next();
    if args.next().is_some() || !(1..=64).contains(&workers) {
        return Err("usage: observer-wave INPUT RESULT WORKERS [TRACE]".into());
    }
    let graph = Graph::decode(&fs::read(input)?)?;
    let pool = Pool::new(workers);
    let (graph, stats, elapsed) = if let Some(path) = trace {
        let mut trace = BufWriter::new(File::create(path)?);
        let (graph, stats) = graph.normalize(&pool, false, |pairs, cycles| {
            put(&mut trace, pairs.len() as u32)?;
            put(&mut trace, cycles)?;
            for &(left, right) in pairs {
                put(&mut trace, left)?;
                put(&mut trace, right)?;
            }
            Ok(())
        })?;
        put(&mut trace, 0)?;
        trace.flush()?;
        (graph, stats, 0)
    } else {
        let start = Instant::now();
        let (graph, stats) = graph.normalize(&pool, true, |_, _| Ok(()))?;
        (graph, stats, start.elapsed().as_nanos())
    };
    let mut output = BufWriter::new(File::create(output)?);
    graph.encode(&mut output)?;
    output.flush()?;
    println!(
        concat!("{{\"ns\":{},\"work\":{},\"waves\":{},\"parallel_waves\":{},\"max_path\":{},",
                "\"prepare_ns\":{},\"resolve_ns\":{},\"commit_ns\":{}}}"),
        elapsed, stats.work, stats.waves, stats.parallel_waves, stats.max_path,
        stats.prepare_ns, stats.resolve_ns, stats.commit_ns
    );
    Ok(())
}

fn put(out: &mut impl Write, n: u32) -> io::Result<()> {
    out.write_all(&n.to_le_bytes())
}
