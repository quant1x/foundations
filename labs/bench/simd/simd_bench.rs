// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! mpr.simd 基准的 Rust 侧: 8 lane 批次的原生 / 通用实现开销。
//!
//! 数据 1M 个 f32, 32 轮, 5 次取中位数; 每批结果 `reduce_add` 成标量累加,
//! 防止被优化掉。指标 ns/元素 与 Zig 侧同形。

use std::hint::black_box;
use std::time::Instant;

use mpr::simd::{Batch, add, exp, fma, min, mul, reduce_add, rsqrt};

const N: usize = 8;
const LEN: usize = 1 << 20;
const PASSES: usize = 32;
const REPEATS: usize = 5;

type Op = fn(Batch<f32, N>, Batch<f32, N>) -> f32;

fn load(data: &[f32], index: usize) -> Batch<f32, N> {
    let mut batch = [0.0f32; N];
    batch.copy_from_slice(&data[index..index + N]);
    batch
}

fn run_op(op: Op, a: &[f32], b: &[f32]) -> f32 {
    let mut sink = 0.0f32;
    for _ in 0..PASSES {
        let mut index = 0;
        while index < LEN {
            sink += op(load(a, index), load(b, index));
            index += N;
        }
    }
    sink
}

fn measure(op: Op, a: &[f32], b: &[f32]) -> f64 {
    black_box(run_op(op, a, b));
    let mut samples = [0.0f64; REPEATS];
    for sample in &mut samples {
        let begin = Instant::now();
        black_box(run_op(op, a, b));
        *sample = begin.elapsed().as_secs_f64();
    }
    samples.sort_by(|left, right| left.partial_cmp(right).unwrap());
    samples[REPEATS / 2] * 1e9 / (LEN * PASSES) as f64
}

fn main() {
    let a: Vec<f32> = (0..LEN)
        .map(|index| 1.0 + (index % 1000) as f32 * 0.001)
        .collect();
    let b: Vec<f32> = (0..LEN)
        .map(|index| 1.0 + ((index * 7) % 1000) as f32 * 0.0005)
        .collect();

    let ops: [(&str, Op); 7] = [
        ("add", |x, y| reduce_add(add(x, y))),
        ("mul", |x, y| reduce_add(mul(x, y))),
        ("fma", |x, y| reduce_add(fma(x, y, x))),
        ("min", |x, y| reduce_add(min(x, y))),
        ("rsqrt", |x, _| reduce_add(rsqrt(x))),
        ("reduce", |x, _| reduce_add(x)),
        ("exp", |x, _| reduce_add(exp(x))),
    ];
    for (name, op) in ops {
        println!("op={name} lanes={N} ns_per_elem={:.4}", measure(op, &a, &b));
    }
}
