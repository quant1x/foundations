// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! T1: 锁自由退化。Rust 侧只有原生宽度可表达, 16 字节结构体原子在 stable 上不存在。

use std::sync::atomic::{AtomicU64, Ordering};
use std::thread;
use std::time::Instant;

const ITERS: u64 = 2_000_000;
const REPEATS: usize = 5;

fn measure(slots: usize, threads: usize) -> f64 {
    let counters: Vec<AtomicU64> = (0..slots).map(|_| AtomicU64::new(0)).collect();
    let begin = Instant::now();
    thread::scope(|scope| {
        for worker in 0..threads {
            let counters = &counters;
            scope.spawn(move || {
                let counter = &counters[if slots == 1 { 0 } else { worker % slots }];
                for _ in 0..ITERS {
                    counter.fetch_add(1, Ordering::Relaxed);
                }
            });
        }
    });
    let elapsed = begin.elapsed().as_nanos() as f64;
    (ITERS as f64) * (threads as f64) * 1e9 / elapsed
}

fn report(slots: usize, threads: usize) {
    let mut samples: Vec<f64> = (0..REPEATS).map(|_| measure(slots, threads)).collect();
    samples.sort_by(|left, right| left.partial_cmp(right).expect("有限值"));
    println!(
        "T1 type=native slots={slots} threads={threads} median_ops={:.0} min_ops={:.0} runs={REPEATS}",
        samples[REPEATS / 2],
        samples[0]
    );
}

fn main() {
    println!("T1 wide16 unsupported reason=stable 无 16 字节原子类型");
    for slots in [1usize, 64] {
        for threads in [1usize, 8] {
            report(slots, threads);
        }
    }
}
