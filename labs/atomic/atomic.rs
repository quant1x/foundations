// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 原子操作陷阱的 Rust 侧实验: T1 锁自由退化、T2 缓存行颠簸、T3 伪共享。
//! Rust 侧没有 16 字节原子类型, T1 只有原生宽度可表达。

use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use std::thread;
use std::time::Instant;

const ITERS: u64 = 2_000_000;
const REPEATS: usize = 5;

/// T3 的三种步长: 紧邻 8 字节 / 64 字节对齐 / 128 字节对齐。
#[repr(transparent)]
struct Adjacent(AtomicU64);

#[repr(align(64))]
struct Line64(AtomicU64);

#[repr(align(128))]
struct Line128(AtomicU64);

trait Slot: Sync {
    fn counter(&self) -> &AtomicU64;
}

impl Slot for Adjacent {
    fn counter(&self) -> &AtomicU64 {
        &self.0
    }
}

impl Slot for Line64 {
    fn counter(&self) -> &AtomicU64 {
        &self.0
    }
}

impl Slot for Line128 {
    fn counter(&self) -> &AtomicU64 {
        &self.0
    }
}

fn measure(slots: usize, threads: usize) -> f64 {
    let counters: Vec<Adjacent> = (0..slots).map(|_| Adjacent(AtomicU64::new(0))).collect();
    let begin = Instant::now();
    thread::scope(|scope| {
        for worker in 0..threads {
            let counters = &counters;
            scope.spawn(move || {
                let counter = counters[if slots == 1 { 0 } else { worker % slots }].counter();
                for _ in 0..ITERS {
                    counter.fetch_add(1, Ordering::Relaxed);
                }
            });
        }
    });
    let elapsed = begin.elapsed().as_nanos() as f64;
    (ITERS as f64) * (threads as f64) * 1e9 / elapsed
}

fn measure_slots<S: Slot + NewSlot>(threads: usize) -> f64 {
    let cells: Vec<S> = (0..threads).map(|_| S::new()).collect();
    let begin = Instant::now();
    thread::scope(|scope| {
        for worker in 0..threads {
            let cells = &cells;
            scope.spawn(move || {
                let counter = cells[worker].counter();
                for _ in 0..ITERS {
                    counter.fetch_add(1, Ordering::Relaxed);
                }
            });
        }
    });
    let elapsed = begin.elapsed().as_nanos() as f64;
    (ITERS as f64) * (threads as f64) * 1e9 / elapsed
}

trait NewSlot: Slot + Sized {
    fn new() -> Self;
}

impl NewSlot for Adjacent {
    fn new() -> Self {
        Adjacent(AtomicU64::new(0))
    }
}

impl NewSlot for Line64 {
    fn new() -> Self {
        Line64(AtomicU64::new(0))
    }
}

impl NewSlot for Line128 {
    fn new() -> Self {
        Line128(AtomicU64::new(0))
    }
}

fn report(tag: &str, name: &str, slots: usize, threads: usize) {
    let mut samples: Vec<f64> = (0..REPEATS).map(|_| measure(slots, threads)).collect();
    samples.sort_by(|left, right| left.partial_cmp(right).expect("有限值"));
    let median = samples[REPEATS / 2];
    println!(
        "{tag} type={name} slots={slots} threads={threads} median_ops={median:.0} min_ops={:.0} ns_per_op={:.2} runs={REPEATS}",
        samples[0],
        1e9 / median
    );
}

fn report_slots<S: NewSlot>(tag: &str, layout: &str, threads: usize) {
    let mut samples: Vec<f64> = (0..REPEATS).map(|_| measure_slots::<S>(threads)).collect();
    samples.sort_by(|left, right| left.partial_cmp(right).expect("有限值"));
    let median = samples[REPEATS / 2];
    println!(
        "{tag} layout={layout} threads={threads} median_ops={median:.0} min_ops={:.0} ns_per_op={:.2} runs={REPEATS}",
        samples[0],
        1e9 / median
    );
}

/// T4 的节点: 用下标代替裸指针, 便于在安全代码里复刻同一段交错。
struct Node {
    value: i32,
    next: Option<usize>,
}

/// 单线程可控交错复刻 ABA: 慢线程读到栈顶之后, 快线程 pop 两次再把旧节点 push 回来。
fn aba_demo(versioned: bool) {
    let mut nodes = [
        Node {
            value: 1,
            next: None,
        },
        Node {
            value: 2,
            next: Some(0),
        },
        Node {
            value: 3,
            next: Some(1),
        },
    ];
    let mut top = 2usize;
    let mut version = 0u64;

    let expected = top;
    let expected_next = nodes[top].next;
    let seen_version = version;

    top = nodes[top].next.expect("栈非空");
    version += 1;
    top = nodes[top].next.expect("栈非空");
    version += 1;
    nodes[2].next = Some(top);
    top = 2;
    version += 1;

    let matched = if versioned {
        top == expected && version == seen_version
    } else {
        top == expected
    };
    if matched {
        top = expected_next.expect("栈非空");
    }
    println!(
        "T4 aba versioned={} stale_cas_ok={} top_value={}",
        u8::from(versioned),
        u8::from(matched),
        nodes[top].value
    );
}

/// 8 线程各自把同一个计数器加 20 万次, 统计 CAS 失败次数; 弱 CAS 允许伪失败。
fn cas_retries(weak: bool) {
    const THREADS: usize = 8;
    const PER_THREAD: usize = 200_000;
    let counter = AtomicU64::new(0);
    let failures = AtomicU64::new(0);
    thread::scope(|scope| {
        for _ in 0..THREADS {
            let counter = &counter;
            let failures = &failures;
            scope.spawn(move || {
                for _ in 0..PER_THREAD {
                    let mut expected = counter.load(Ordering::Relaxed);
                    loop {
                        let desired = expected + 1;
                        let outcome = if weak {
                            counter.compare_exchange_weak(
                                expected,
                                desired,
                                Ordering::Relaxed,
                                Ordering::Relaxed,
                            )
                        } else {
                            counter.compare_exchange(
                                expected,
                                desired,
                                Ordering::Relaxed,
                                Ordering::Relaxed,
                            )
                        };
                        match outcome {
                            Ok(_) => break,
                            Err(current) => {
                                expected = current;
                                failures.fetch_add(1, Ordering::Relaxed);
                            }
                        }
                    }
                }
            });
        }
    });
    let successes = (THREADS * PER_THREAD) as f64;
    let failed = failures.load(Ordering::Relaxed) as f64;
    println!(
        "T4 cas mode={} successes={successes:.0} failures={failed:.0} attempts_per_success={:.2}",
        if weak { "weak" } else { "strong" },
        (successes + failed) / successes
    );
}

/// T5: 生产者-消费者, ping-pong 一次一轮, 避免「数据被下一次覆盖」带来的假失败。
fn ordering_demo(release: bool) {
    const ROUNDS: u32 = 50_000;
    let flag = AtomicU32::new(0);
    let ack = AtomicU32::new(0);
    let left = AtomicU32::new(0);
    let right = AtomicU32::new(0);
    let mismatches = AtomicU32::new(0);
    let (load_order, store_order) = if release {
        (Ordering::Acquire, Ordering::Release)
    } else {
        (Ordering::Relaxed, Ordering::Relaxed)
    };
    thread::scope(|scope| {
        let flag = &flag;
        let ack = &ack;
        let left = &left;
        let right = &right;
        let mismatches = &mismatches;
        scope.spawn(move || {
            for round in 1..=ROUNDS {
                while flag.load(load_order) != round {
                    std::hint::spin_loop();
                }
                let a = left.load(Ordering::Relaxed);
                let b = right.load(Ordering::Relaxed);
                if a != round || b != round * 2 {
                    mismatches.fetch_add(1, Ordering::Relaxed);
                }
                ack.store(round, store_order);
            }
        });
        for round in 1..=ROUNDS {
            left.store(round, Ordering::Relaxed);
            right.store(round * 2, Ordering::Relaxed);
            flag.store(round, store_order);
            while ack.load(load_order) != round {
                std::hint::spin_loop();
            }
        }
    });
    println!(
        "T5 ordering mode={} mismatches={} rounds={ROUNDS}",
        if release {
            "release-acquire"
        } else {
            "relaxed"
        },
        mismatches.load(Ordering::Relaxed)
    );
}

fn main() {
    println!("T1 wide16 unsupported reason=stable 无 16 字节原子类型");
    println!(
        "T3 stride adjacent={} line64={} line128={}",
        std::mem::size_of::<Adjacent>(),
        std::mem::size_of::<Line64>(),
        std::mem::size_of::<Line128>()
    );

    for slots in [1usize, 64] {
        for threads in [1usize, 8] {
            report("T1", "native", slots, threads);
        }
    }
    for threads in [2usize, 4, 8] {
        report("T2", "native", 1, threads);
    }
    report_slots::<Adjacent>("T3", "adjacent", 8);
    report_slots::<Line64>("T3", "pad64", 8);
    report_slots::<Line128>("T3", "pad128", 8);
    aba_demo(false);
    aba_demo(true);
    cas_retries(false);
    cas_retries(true);
    ordering_demo(false);
    ordering_demo(true);
}
