// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! simd 通用实现与原生加速层的吞吐对比。
//!
//! 一次进程跑完 generic / native 两组; 每个场景重复 `passes` 轮, 取中位数。
//! 数据是 1M 个 f32, 按 8 lane 批次处理。

const std = @import("std");
const simd = @import("simd");
const generic = simd.generic;

const N = 8;
const len = 1 << 20;
const passes = 32;
const repeats = 5;

const Op = enum { add, mul, fma, min, rsqrt, swizzle, reduce, exp, zscore };
const Impl = enum { scalar, generic, native };

fn nowNs(io: std.Io) i96 {
    return std.Io.Clock.now(.awake, io).nanoseconds;
}

fn median(samples: *[repeats]f64) f64 {
    std.mem.sort(f64, samples, {}, std.sort.asc(f64));
    return samples[repeats / 2];
}

fn run(comptime op: Op, comptime impl: Impl, data: []const f32, other: []const f32, idx_data: []const u32, io: std.Io) f64 {
    var sink: f32 = 0;
    const begin = nowNs(io);
    var pass: usize = 0;
    while (pass < passes) : (pass += 1) {
        var i: usize = 0;
        while (i + N <= data.len) : (i += N) {
            if (comptime impl == .scalar and op == .zscore) {
                var mean: f32 = 0;
                inline for (0..N) |j| mean += data[i + j];
                mean /= N;
                var variance: f32 = 0;
                inline for (0..N) |j| {
                    const d = data[i + j] - mean;
                    variance += d * d;
                }
                variance /= N;
                const inv = 1.0 / @sqrt(variance);
                inline for (0..N) |j| sink += (data[i + j] - mean) * inv;
                continue;
            }
            if (comptime impl == .scalar) {
                var j: usize = 0;
                while (j < N) : (j += 1) {
                    const x = data[i + j];
                    const y = other[i + j];
                    sink += switch (op) {
                        .add => x + y,
                        .mul => x * y,
                        .fma => @mulAdd(f32, x, y, x),
                        .min => @min(x, y),
                        .rsqrt => 1.0 / @sqrt(x),
                        .swizzle => data[i + idx_data[i + j]],
                        .reduce => x,
                        .exp => std.math.exp(x),
                        .zscore => 0,
                    };
                }
                continue;
            }
            const a: @Vector(N, f32) = data[i..][0..N].*;
            const b: @Vector(N, f32) = other[i..][0..N].*;
            switch (op) {
                .add => {
                    const r = if (impl == .native) simd.add(a, b) else generic.add(a, b);
                    sink += @reduce(.Add, r);
                },
                .mul => {
                    const r = if (impl == .native) simd.mul(a, b) else generic.mul(a, b);
                    sink += @reduce(.Add, r);
                },
                .fma => {
                    const r = if (impl == .native) simd.fma(a, b, a) else generic.fma(a, b, a);
                    sink += @reduce(.Add, r);
                },
                .min => {
                    const r = if (impl == .native) simd.min(a, b) else generic.min(a, b);
                    sink += @reduce(.Add, r);
                },
                .rsqrt => {
                    const r = if (impl == .native) simd.rsqrtApprox(a) else generic.rsqrt(a);
                    sink += @reduce(.Add, r);
                },
                .swizzle => {
                    const idx: @Vector(N, u32) = idx_data[i..][0..N].*;
                    const r = if (impl == .native) simd.swizzle(a, idx) else generic.swizzle(a, idx);
                    sink += @reduce(.Add, r);
                },
                .reduce => {
                    sink += if (impl == .native) simd.reduceAdd(a) else generic.reduceAdd(a);
                },
                .exp => {
                    const r = if (impl == .native) simd.exp(a) else generic.exp(a);
                    sink += @reduce(.Add, r);
                },
                .zscore => {
                    const mean = if (impl == .native) simd.reduceAdd(a) else generic.reduceAdd(a);
                    const centered = a - @as(@Vector(N, f32), @splat(mean / @as(f32, N)));
                    const variance = (if (impl == .native) simd.reduceAdd(centered * centered) else generic.reduceAdd(centered * centered)) / @as(f32, N);
                    const inv = if (impl == .native) simd.rsqrtApprox(@as(@Vector(N, f32), @splat(variance))) else generic.rsqrt(@as(@Vector(N, f32), @splat(variance)));
                    sink += @reduce(.Add, centered * inv);
                },
            }
        }
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(sink);
    return elapsed / @as(f64, @floatFromInt(@as(usize, len) * passes));
}

const window: usize = 20;

fn rollingVol(comptime impl: Impl, data: []const f32, out: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    var sum: f32 = 0;
    var sumsq: f32 = 0;
    for (0..window - 1) |i| {
        sum += data[i];
        sumsq += data[i] * data[i];
    }
    if (comptime impl == .scalar) {
        var i: usize = window - 1;
        while (i < data.len) : (i += 1) {
            sum += data[i];
            sumsq += data[i] * data[i];
            const mean = sum / @as(f32, window);
            const variance = sumsq / @as(f32, window) - mean * mean;
            out[i] = @sqrt(variance);
            sum -= data[i - (window - 1)];
            sumsq -= data[i - (window - 1)] * data[i - (window - 1)];
        }
    } else {
        var i: usize = window - 1;
        while (i + 8 <= data.len) : (i += 8) {
            var sums: [8]f32 = undefined;
            var sqs: [8]f32 = undefined;
            inline for (0..8) |j| {
                const idx = i + j;
                sum += data[idx];
                sumsq += data[idx] * data[idx];
                sums[j] = sum;
                sqs[j] = sumsq;
                const old = data[idx - (window - 1)];
                sum -= old;
                sumsq -= old * old;
            }
            const sm: @Vector(8, f32) = sums;
            const sq: @Vector(8, f32) = sqs;
            const mean = sm / @as(@Vector(8, f32), @splat(@as(f32, window)));
            const variance = sq / @as(@Vector(8, f32), @splat(@as(f32, window))) - mean * mean;
            const r = if (impl == .native) variance * simd.rsqrtApprox(variance) else @sqrt(variance);
            out[i..][0..8].* = r;
        }
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[data.len - 1]);
    return elapsed / @as(f64, @floatFromInt(data.len));
}

fn expLog(comptime impl: Impl, data: []const f32, out: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    if (comptime impl == .scalar) {
        var sink: f32 = 0;
        for (data) |x| sink += @exp(@log(x) * 0.5 + 0.1);
        std.mem.doNotOptimizeAway(sink);
    } else {
        var i: usize = 0;
        while (i + 8 <= data.len) : (i += 8) {
            const a: @Vector(8, f32) = data[i..][0..8].*;
            const l = if (impl == .native) simd.log(a) else generic.log(a);
            const t = l * @as(@Vector(8, f32), @splat(0.5)) + @as(@Vector(8, f32), @splat(0.1));
            out[i..][0..8].* = if (impl == .native) simd.exp(t) else generic.exp(t);
        }
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[0]);
    return elapsed / @as(f64, @floatFromInt(data.len));
}

fn seriesZScore(comptime impl: Impl, data: []const f32, out: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    const n = @as(f32, @floatFromInt(data.len));
    if (comptime impl == .scalar) {
        var sum: f32 = 0;
        var sq: f32 = 0;
        for (data) |x| {
            sum += x;
            sq += x * x;
        }
        const mean = sum / n;
        const variance = sq / n - mean * mean;
        const inv = 1.0 / @sqrt(variance);
        for (data, out) |x, *o| o.* = (x - mean) * inv;
    } else {
        var vs: @Vector(8, f32) = @splat(0);
        var vq: @Vector(8, f32) = @splat(0);
        var i: usize = 0;
        while (i + 8 <= data.len) : (i += 8) {
            const a: @Vector(8, f32) = data[i..][0..8].*;
            vs += a;
            vq += a * a;
        }
        const sum = if (impl == .native) simd.reduceAdd(vs) else generic.reduceAdd(vs);
        const sq = if (impl == .native) simd.reduceAdd(vq) else generic.reduceAdd(vq);
        const mean = sum / n;
        const variance = sq / n - mean * mean;
        const inv_scalar = if (comptime impl == .native)
            simd.rsqrtApprox(@as(@Vector(8, f32), @splat(variance)))[0]
        else
            1.0 / @sqrt(variance);
        const meanv: @Vector(8, f32) = @splat(mean);
        const invv: @Vector(8, f32) = @splat(inv_scalar);
        i = 0;
        while (i + 8 <= data.len) : (i += 8) {
            const a: @Vector(8, f32) = data[i..][0..8].*;
            out[i..][0..8].* = (a - meanv) * invv;
        }
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[0]);
    return elapsed / @as(f64, @floatFromInt(data.len));
}

fn rollingVolPrefix(comptime impl: Impl, data: []const f32, out: []f32, prefix: []f32, prefix_sq: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    prefix[0] = 0;
    prefix_sq[0] = 0;
    for (data, 0..) |x, i| {
        prefix[i + 1] = prefix[i] + x;
        prefix_sq[i + 1] = prefix_sq[i] + x * x;
    }
    const w: f32 = window;
    if (comptime impl == .scalar) {
        var i: usize = window - 1;
        while (i < data.len) : (i += 1) {
            const sum = prefix[i + 1] - prefix[i + 1 - window];
            const sq = prefix_sq[i + 1] - prefix_sq[i + 1 - window];
            const mean = sum / w;
            out[i] = @sqrt(sq / w - mean * mean);
        }
    } else {
        var i: usize = window - 1;
        while (i + 8 <= data.len) : (i += 8) {
            const hi: @Vector(8, f32) = prefix[i + 1 ..][0..8].*;
            const lo: @Vector(8, f32) = prefix[i + 1 - window ..][0..8].*;
            const sqhi: @Vector(8, f32) = prefix_sq[i + 1 ..][0..8].*;
            const sqlo: @Vector(8, f32) = prefix_sq[i + 1 - window ..][0..8].*;
            const sum = hi - lo;
            const sq = sqhi - sqlo;
            const mean = sum / @as(@Vector(8, f32), @splat(w));
            const variance = sq / @as(@Vector(8, f32), @splat(w)) - mean * mean;
            const r = if (impl == .native) variance * simd.rsqrtApprox(variance) else @sqrt(variance);
            const arr: [8]f32 = r;
            out[i..][0..8].* = arr;
        }
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[0]);
    return elapsed / @as(f64, @floatFromInt(data.len));
}

fn rollingVolChunks(comptime chunks: usize, comptime impl: Impl, data: []const f32, out: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    const chunk_len = data.len / chunks;
    const steps = chunk_len - (window - 1);
    var sums: [chunks]f32 = undefined;
    var sqs: [chunks]f32 = undefined;
    for (0..chunks) |c| {
        sums[c] = 0;
        sqs[c] = 0;
        for (0..window - 1) |j| {
            const x = data[c * chunk_len + j];
            sums[c] += x;
            sqs[c] += x * x;
        }
    }
    if (comptime impl == .scalar) {
        var k: usize = 0;
        while (k < steps) : (k += 1) {
            for (0..chunks) |c| {
                const x = data[c * chunk_len + window - 1 + k];
                sums[c] += x;
                sqs[c] += x * x;
                const mean = sums[c] / @as(f32, window);
                const variance = sqs[c] / @as(f32, window) - mean * mean;
                out[c * chunk_len + window - 1 + k] = @sqrt(variance);
                const old = data[c * chunk_len + k];
                sums[c] -= old;
                sqs[c] -= old * old;
            }
        }
        const elapsed_scalar = @as(f64, @floatFromInt(nowNs(io) - begin));
        std.mem.doNotOptimizeAway(out[0]);
        return elapsed_scalar / @as(f64, @floatFromInt(data.len));
    }
    const wv: @Vector(chunks, f32) = @splat(@as(f32, window));
    var sumv: @Vector(chunks, f32) = sums;
    var sqv: @Vector(chunks, f32) = sqs;
    var k: usize = 0;
    while (k < steps) : (k += 1) {
        var new_values: [chunks]f32 = undefined;
        var old_values: [chunks]f32 = undefined;
        for (0..chunks) |c| {
            new_values[c] = data[c * chunk_len + window - 1 + k];
            old_values[c] = data[c * chunk_len + k];
        }
        const newv: @Vector(chunks, f32) = new_values;
        const oldv: @Vector(chunks, f32) = old_values;
        sumv += newv;
        sqv += newv * newv;
        const mean = sumv / wv;
        const variance = sqv / wv - mean * mean;
        const r = if (impl == .native) variance * simd.rsqrtApprox(variance) else @sqrt(variance);
        const rv: [chunks]f32 = r;
        for (0..chunks) |c| out[c * chunk_len + window - 1 + k] = rv[c];
        sumv -= oldv;
        sqv -= oldv * oldv;
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[0]);
    return elapsed / @as(f64, @floatFromInt(data.len));
}

fn rollingCorr(comptime impl: Impl, x: []const f32, y: []const f32, out: []f32, io: std.Io) f64 {
    const begin = nowNs(io);
    const chunks = 4;
    const chunk_len = x.len / chunks;
    const steps = chunk_len - (window - 1);
    var sx: [chunks]f32 = undefined;
    var sy: [chunks]f32 = undefined;
    var sxx: [chunks]f32 = undefined;
    var syy: [chunks]f32 = undefined;
    var sxy: [chunks]f32 = undefined;
    for (0..chunks) |c| {
        sx[c] = 0;
        sy[c] = 0;
        sxx[c] = 0;
        syy[c] = 0;
        sxy[c] = 0;
        for (0..window - 1) |j| {
            const a = x[c * chunk_len + j];
            const b = y[c * chunk_len + j];
            sx[c] += a;
            sy[c] += b;
            sxx[c] += a * a;
            syy[c] += b * b;
            sxy[c] += a * b;
        }
    }
    if (comptime impl == .scalar) {
        var k: usize = 0;
        while (k < steps) : (k += 1) {
            for (0..chunks) |c| {
                const a = x[c * chunk_len + window - 1 + k];
                const b = y[c * chunk_len + window - 1 + k];
                sx[c] += a;
                sy[c] += b;
                sxx[c] += a * a;
                syy[c] += b * b;
                sxy[c] += a * b;
                const cov = sxy[c] / @as(f32, window) - (sx[c] / @as(f32, window)) * (sy[c] / @as(f32, window));
                const varx = sxx[c] / @as(f32, window) - (sx[c] / @as(f32, window)) * (sx[c] / @as(f32, window));
                const vary = syy[c] / @as(f32, window) - (sy[c] / @as(f32, window)) * (sy[c] / @as(f32, window));
                out[c * chunk_len + window - 1 + k] = cov / @sqrt(vary * varx);
                const oa = x[c * chunk_len + k];
                const ob = y[c * chunk_len + k];
                sx[c] -= oa;
                sy[c] -= ob;
                sxx[c] -= oa * oa;
                syy[c] -= ob * ob;
                sxy[c] -= oa * ob;
            }
        }
        const elapsed_scalar = @as(f64, @floatFromInt(nowNs(io) - begin));
        std.mem.doNotOptimizeAway(out[0]);
        return elapsed_scalar / @as(f64, @floatFromInt(x.len));
    }
    const wv: @Vector(chunks, f32) = @splat(@as(f32, window));
    var vx: @Vector(chunks, f32) = sx;
    var vy: @Vector(chunks, f32) = sy;
    var vxx: @Vector(chunks, f32) = sxx;
    var vyy: @Vector(chunks, f32) = syy;
    var vxy: @Vector(chunks, f32) = sxy;
    var k: usize = 0;
    while (k < steps) : (k += 1) {
        var xn: [chunks]f32 = undefined;
        var yn: [chunks]f32 = undefined;
        var xo: [chunks]f32 = undefined;
        var yo: [chunks]f32 = undefined;
        for (0..chunks) |c| {
            xn[c] = x[c * chunk_len + window - 1 + k];
            yn[c] = y[c * chunk_len + window - 1 + k];
            xo[c] = x[c * chunk_len + k];
            yo[c] = y[c * chunk_len + k];
        }
        const nx: @Vector(chunks, f32) = xn;
        const ny: @Vector(chunks, f32) = yn;
        const ox: @Vector(chunks, f32) = xo;
        const oy: @Vector(chunks, f32) = yo;
        vx += nx;
        vy += ny;
        vxx += nx * nx;
        vyy += ny * ny;
        vxy += nx * ny;
        const cov = vxy / wv - (vx / wv) * (vy / wv);
        const varx = vxx / wv - (vx / wv) * (vx / wv);
        const vary = vyy / wv - (vy / wv) * (vy / wv);
        const r = if (impl == .native) cov * simd.rsqrtApprox(vary * varx) else cov / @sqrt(vary * varx);
        const rv: [chunks]f32 = r;
        for (0..chunks) |c| out[c * chunk_len + window - 1 + k] = rv[c];
        vx -= ox;
        vy -= oy;
        vxx -= ox * ox;
        vyy -= oy * oy;
        vxy -= ox * oy;
    }
    const elapsed = @as(f64, @floatFromInt(nowNs(io) - begin));
    std.mem.doNotOptimizeAway(out[0]);
    return elapsed / @as(f64, @floatFromInt(x.len));
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const allocator = std.heap.page_allocator;
    const data = try allocator.alloc(f32, len);
    defer allocator.free(data);
    const other = try allocator.alloc(f32, len);
    defer allocator.free(other);
    for (data, other, 0..) |*a, *b, i| {
        a.* = 0.5 + @as(f32, @floatFromInt(i % 97)) * 0.01;
        b.* = 0.25 + @as(f32, @floatFromInt(i % 89)) * 0.02;
    }
    const idx_values = try allocator.alloc(u32, len);
    defer allocator.free(idx_values);
    for (idx_values, 0..) |*v, i| v.* = @intCast((i * 5 + 3) % N);

    {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = rollingCorr(.scalar, data, other, out, io);
            generic_samples[r] = rollingCorr(.generic, data, other, out, io);
            native_samples[r] = rollingCorr(.native, data, other, out, io);
        }
        std.debug.print("op=rolling_corr chunks=4 window={d} scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            window, median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }

    inline for ([_]usize{ 4, 8, 16, 32 }) |chunks| {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = rollingVolChunks(chunks, .scalar, data, out, io);
            generic_samples[r] = rollingVolChunks(chunks, .generic, data, out, io);
        }
        std.debug.print("op=rolling_vol_chunks chunks={d} window={d} scalar={d:.4} generic={d:.4} ns/elem\n", .{
            chunks, window, median(&scalar_samples), median(&generic_samples),
        });
    }

    {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        const prefix = try allocator.alloc(f32, len + 1);
        defer allocator.free(prefix);
        const prefix_sq = try allocator.alloc(f32, len + 1);
        defer allocator.free(prefix_sq);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = rollingVolPrefix(.scalar, data, out, prefix, prefix_sq, io);
            generic_samples[r] = rollingVolPrefix(.generic, data, out, prefix, prefix_sq, io);
            native_samples[r] = rollingVolPrefix(.native, data, out, prefix, prefix_sq, io);
        }
        std.debug.print("op=rolling_vol_prefix window={d} scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            window, median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }

    {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = seriesZScore(.scalar, data, out, io);
            generic_samples[r] = seriesZScore(.generic, data, out, io);
            native_samples[r] = seriesZScore(.native, data, out, io);
        }
        std.debug.print("op=series_zscore scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }

    {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = expLog(.scalar, data, out, io);
            generic_samples[r] = expLog(.generic, data, out, io);
            native_samples[r] = expLog(.native, data, out, io);
        }
        std.debug.print("op=exp_log scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }

    {
        const out = try allocator.alloc(f32, len);
        defer allocator.free(out);
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = rollingVol(.scalar, data, out, io);
            generic_samples[r] = rollingVol(.generic, data, out, io);
            native_samples[r] = rollingVol(.native, data, out, io);
        }
        std.debug.print("op=rolling_vol window={d} scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            window, median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }

    inline for ([_]Op{ .add, .mul, .fma, .min, .rsqrt, .swizzle, .reduce, .exp, .zscore }) |op| {
        var scalar_samples: [repeats]f64 = undefined;
        var generic_samples: [repeats]f64 = undefined;
        var native_samples: [repeats]f64 = undefined;
        for (0..repeats) |r| {
            scalar_samples[r] = run(op, .scalar, data, other, idx_values, io);
            generic_samples[r] = run(op, .generic, data, other, idx_values, io);
            native_samples[r] = run(op, .native, data, other, idx_values, io);
        }
        std.debug.print("op={s} scalar={d:.4} generic={d:.4} native={d:.4} ns/elem\n", .{
            @tagName(op), median(&scalar_samples), median(&generic_samples), median(&native_samples),
        });
    }
}
