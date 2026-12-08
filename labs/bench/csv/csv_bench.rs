// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `mpr.csv` 基准的 Rust 侧: 同一份语料上与 `csv` crate 对比。
//!
//! 运行: `cargo bench -p labs --bench csv_bench`
//! 每个场景先预热一次, 再重复 `REPEATS` 次取中位数; 结果只在本机同一天内可比。
//! 对照库 `csv` 1.4 是 Rust 生态里的事实标准; `loads_into` 无对应实现, 只测本仓。

use std::fs;
use std::hint::black_box;
use std::time::Instant;

use ::csv::{ReaderBuilder, Terminator, WriterBuilder};

use mpr::csv::{
    Cell, CellRow, CsvError, IntoOptions, ReadOptions, WriteOptions, dumps, loads, loads_into,
};

const REPEATS: usize = 9;
const CORPUS: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/bench/csv/corpus.csv");

fn measure(mut run: impl FnMut()) -> f64 {
    run();
    let mut samples = [0.0f64; REPEATS];
    for sample in &mut samples {
        let begin = Instant::now();
        run();
        *sample = begin.elapsed().as_secs_f64();
    }
    samples.sort_by(|left, right| left.partial_cmp(right).unwrap());
    samples[REPEATS / 2]
}

fn report(scene: &str, lib: &str, rows: usize, fields: usize, bytes: usize, seconds: f64) {
    println!(
        "scene={scene} lib={lib} rows={rows} fields={fields} bytes={bytes} med_ms={:.3} \
         mib_per_sec={:.2} ns_per_row={:.1}",
        seconds * 1000.0,
        bytes as f64 / 1048576.0 / seconds,
        seconds * 1e9 / rows as f64
    );
}

/// `csv` crate 解析: 每条记录一个 `StringRecord`。
fn loads_crate(text: &str) -> usize {
    let mut reader = ReaderBuilder::new()
        .has_headers(false)
        .flexible(true)
        .from_reader(text.as_bytes());
    let mut fields = 0usize;
    for record in reader.records() {
        fields += record.expect("csv 解析").len();
    }
    fields
}

/// `csv` crate 格式化。
fn dumps_crate(rows: &mpr::csv::Rows) -> Vec<u8> {
    let mut writer = WriterBuilder::new()
        .terminator(Terminator::Any(b'\n'))
        .from_writer(Vec::new());
    for row in rows {
        writer.write_record(row).expect("csv 格式化");
    }
    writer.into_inner().expect("csv 输出")
}

fn main() {
    let data = fs::read(CORPUS).expect("读 corpus.csv");
    let text = std::str::from_utf8(&data).expect("corpus.csv 是 UTF-8");
    let rows = loads(text, ReadOptions::default()).expect("解析 corpus");
    let fields = rows[0].len();

    let seconds = measure(|| {
        black_box(loads(text, ReadOptions::default()).expect("解析 corpus"));
    });
    report("loads", "mpr", rows.len(), fields, data.len(), seconds);

    let seconds = measure(|| {
        black_box(loads_crate(text));
    });
    report("loads", "csv", rows.len(), fields, data.len(), seconds);

    let cells: Vec<CellRow> = rows
        .iter()
        .map(|row| row.iter().cloned().map(Cell::Text).collect())
        .collect();
    let encoded = dumps(&cells, WriteOptions::default()).expect("格式化 corpus");
    let seconds = measure(|| {
        black_box(dumps(&cells, WriteOptions::default()).expect("格式化 corpus"));
    });
    report("dumps", "mpr", rows.len(), fields, encoded.len(), seconds);

    let crate_encoded = dumps_crate(&rows);
    let seconds = measure(|| {
        black_box(dumps_crate(&rows));
    });
    report(
        "dumps",
        "csv",
        rows.len(),
        fields,
        crate_encoded.len(),
        seconds,
    );

    let seconds = measure(|| {
        black_box(
            loads_into(
                text,
                |mut values| Ok::<_, CsvError>(values.remove(0)),
                IntoOptions::default(),
            )
            .expect("零拷贝解析 corpus"),
        );
    });
    report("loads_into", "mpr", rows.len(), fields, data.len(), seconds);
}
