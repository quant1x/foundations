// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! WAL 提交基准: 固定页数/批次的提交吞吐、`fsync` 成本与页大小影响。
//!
//! 运行: `cargo bench -p panshi --bench wal_bench`
//! 每个场景新建临时库; 结果只在本机同一天内可比。

use std::fs;
use std::path::PathBuf;
use std::time::Instant;

use panshi::wal::store::{PageStore, StoreConfig};

const SEGMENT_SIZE: u64 = 16 << 20;
const POOL_BYTES: usize = 64 << 20;
const PAGES_PER_COMMIT: usize = 8;
const COMMITS: usize = 64;
const GROUP_THREADS: usize = 4;
const CHECKPOINT_SEGMENT_SIZE: u64 = 1 << 20;
const CHECKPOINT_PAGES: usize = 256;

fn config(page_size: u32, sync: bool) -> StoreConfig {
    StoreConfig {
        page_size,
        segment_size: SEGMENT_SIZE,
        pool_bytes: POOL_BYTES,
        auto_checkpoint_bytes: None,
        flush_interval_ms: None,
        sync,
    }
}

fn checkpoint_config(page_size: u32) -> StoreConfig {
    StoreConfig {
        page_size,
        segment_size: CHECKPOINT_SEGMENT_SIZE,
        pool_bytes: POOL_BYTES,
        auto_checkpoint_bytes: None,
        flush_interval_ms: None,
        sync: true,
    }
}

fn workspace(name: &str) -> PathBuf {
    let root = std::env::temp_dir().join(format!("panshi-wal-bench-{}-{name}", std::process::id()));
    let _ = fs::remove_dir_all(&root);
    root
}

fn fill_pages(store: &PageStore, count: usize) -> Vec<u32> {
    let mut tx = store.begin().expect("开始分配事务");
    let pages = (0..count)
        .map(|_| tx.allocate().expect("分配页"))
        .collect::<Vec<_>>();
    for (index, page) in pages.iter().enumerate() {
        tx.get(*page).expect("取页")[0] = index as u8;
    }
    tx.commit().expect("提交分配事务");
    pages
}

fn commit_once(store: &PageStore, pages: &[u32], round: usize) {
    let mut tx = loop {
        match store.begin() {
            Ok(tx) => break tx,
            Err(_) => std::thread::yield_now(),
        }
    };
    for (index, page) in pages.iter().enumerate() {
        tx.get(*page).expect("取页")[0] = (round + index) as u8;
    }
    tx.commit().expect("提交");
}

fn run_single(page_size: u32, sync: bool) {
    let root = workspace(&format!("single-{page_size}-{sync}"));
    let store = PageStore::open(&root, config(page_size, sync), None).expect("打开库");
    let pages = fill_pages(&store, PAGES_PER_COMMIT);
    let start = Instant::now();
    for round in 0..COMMITS {
        commit_once(&store, &pages, round);
    }
    let seconds = start.elapsed().as_secs_f64();
    let throughput = COMMITS as f64 / seconds;
    println!(
        "commit page_size={page_size} segment_size={SEGMENT_SIZE} pages_per_commit={PAGES_PER_COMMIT} \
         commits={COMMITS} threads=1 sync={} seconds={seconds:.6} commits_per_sec={throughput:.1} \
         avg_commit_ms={:.3}",
        u8::from(sync),
        seconds * 1000.0 / COMMITS as f64,
    );
    drop(store);
    let _ = fs::remove_dir_all(&root);
}

fn run_checkpoint(page_size: u32) {
    let root = workspace(&format!("checkpoint-{page_size}"));
    let store = PageStore::open(&root, checkpoint_config(page_size), None).expect("打开库");
    let mut tx = store.begin().expect("开始事务");
    for index in 0..CHECKPOINT_PAGES {
        let page = tx.allocate().expect("分配页");
        tx.get(page).expect("取页").fill(index as u8);
    }
    tx.commit().expect("提交");
    let start = Instant::now();
    let stats = store.checkpoint().expect("checkpoint");
    let seconds = start.elapsed().as_secs_f64();
    let bytes = stats.pages_written as f64 * f64::from(page_size);
    println!(
        "checkpoint page_size={page_size} segment_size={CHECKPOINT_SEGMENT_SIZE}          pages={} written={} segments_removed={} seconds={seconds:.6}          pages_per_sec={:.1} mib_per_sec={:.1}",
        CHECKPOINT_PAGES,
        stats.pages_written,
        stats.segments_removed,
        stats.pages_written as f64 / seconds,
        bytes / seconds / (1024.0 * 1024.0),
    );
    drop(store);
    let _ = fs::remove_dir_all(&root);
}

fn run_group(threads: usize) {
    let root = workspace(&format!("group-{threads}"));
    let store = PageStore::open(&root, config(4096, true), None).expect("打开库");
    let pages = fill_pages(&store, threads * PAGES_PER_COMMIT);
    let per_thread = PAGES_PER_COMMIT;
    let shared = &store;
    let start = Instant::now();
    std::thread::scope(|scope| {
        for thread in 0..threads {
            let slice = &pages[thread * per_thread..(thread + 1) * per_thread];
            scope.spawn(move || {
                for round in 0..COMMITS {
                    commit_once(shared, slice, round);
                }
            });
        }
    });
    let seconds = start.elapsed().as_secs_f64();
    let total = threads * COMMITS;
    println!(
        "group page_size=4096 segment_size={SEGMENT_SIZE} pages_per_commit={per_thread} \
         commits={total} threads={threads} sync=1 seconds={seconds:.6} \
         commits_per_sec={:.1} avg_commit_ms={:.3}",
        total as f64 / seconds,
        seconds * 1000.0 / total as f64,
    );
    drop(store);
    let _ = fs::remove_dir_all(&root);
}

fn main() {
    for page_size in [512u32, 4096, 16384] {
        for sync in [true, false] {
            run_single(page_size, sync);
        }
    }
    run_group(GROUP_THREADS);
    for page_size in [4096u32, 16384] {
        run_checkpoint(page_size);
    }
}
