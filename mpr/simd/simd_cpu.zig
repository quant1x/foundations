// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 运行期 CPU 能力检测：查本机是否真的支持构建里编入的内核。
//!
//! 模块本身按目标 CPU 在编译期选核（见 `simd.zig` 的 `backend`），这里补的是**运行期**的一侧：
//! 消费方在启动时调一次 `hostBackend()`，与 `simd.backend` 比对，就能在分发到老机器时先
//! 报错，而不是执行到不支持的指令。
//!
//! 取一次结果就缓存；CPUID 与 XGETBV 的序列与 Zig 自己的 `std.zig.system.x86` 同口径。

const std = @import("std");
const builtin = @import("builtin");

/// 原生内核。
pub const Backend = enum { avx2, neon, generic };

const Probe = enum(u8) { idle, running, done };

var probe_state = std.atomic.Value(u8).init(@backingInt(Probe.idle));
var probed_backend: Backend = .generic;

/// 本机实际支持的内核。
///
/// 首次调用做检测，之后读缓存；建议在启动时取一次，不要放进热路径。
/// 并发首调时只有一个线程做检测，其余线程自旋等结果，不用锁。
pub fn hostBackend() Backend {
    const done = @backingInt(Probe.done);
    if (probe_state.load(.acquire) == done) return probed_backend;
    if (probe_state.cmpxchgStrong(@backingInt(Probe.idle), @backingInt(Probe.running), .acq_rel, .acquire) == null) {
        probed_backend = detectNow();
        probe_state.store(done, .release);
    } else {
        while (probe_state.load(.acquire) != done) std.atomic.spinLoopHint();
    }
    return probed_backend;
}

fn detectNow() Backend {
    return switch (builtin.cpu.arch) {
        .x86_64 => if (hasAvx2()) .avx2 else .generic,
        // AArch64 的 AdvSIMD 属基线，不存在缺失的情况
        .aarch64 => .neon,
        else => .generic,
    };
}

/// 按 CPUID 叶 1（OSXSAVE / AVX / FMA）、叶 7（AVX2）与 XCR0 判定 AVX2 + FMA。
fn hasAvx2() bool {
    var leaf = cpuid(0, 0);
    if (leaf.eax < 7) return false;
    leaf = cpuid(1, 0);
    const osxsave = bit(leaf.ecx, 27);
    const avx = bit(leaf.ecx, 28);
    const fma = bit(leaf.ecx, 12);
    if (!osxsave or !avx or !fma) return false;
    // 内核没有启用 XSAVE 的 YMM 状态时，AVX 指令仍是非法指令
    if (getXcr0() & 0x6 != 0x6) return false;
    leaf = cpuid(7, 0);
    return bit(leaf.ebx, 5);
}

fn bit(word: u32, index: u5) bool {
    return word & (@as(u32, 1) << index) != 0;
}

const CpuidLeaf = struct { eax: u32, ebx: u32, ecx: u32, edx: u32 };

fn cpuid(leaf_id: u32, subid: u32) CpuidLeaf {
    var eax: u32 = undefined;
    var ebx: u32 = undefined;
    var ecx: u32 = undefined;
    var edx: u32 = undefined;
    asm volatile ("cpuid"
        : [_] "={eax}" (eax),
          [_] "={ebx}" (ebx),
          [_] "={ecx}" (ecx),
          [_] "={edx}" (edx),
        : [_] "{eax}" (leaf_id),
          [_] "{ecx}" (subid),
    );
    return .{ .eax = eax, .ebx = ebx, .ecx = ecx, .edx = edx };
}

/// 读 XCR0；调用前必须确认 CPUID 报告了 XSAVE + AVX。
fn getXcr0() u32 {
    return asm volatile (
        \\ xor %%ecx, %%ecx
        \\ xgetbv
        : [_] "={eax}" (-> u32),
        :
        : .{ .edx = true, .ecx = true });
}
