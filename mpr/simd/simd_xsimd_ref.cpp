// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// simd 的对拍参考值生成器: 用 xsimd 14.3.0 (commit 4ed4186e) 在 x86-64 AVX2 + FMA 下算出
// `mpr/simd/testdata/simd_xsimd_avx2.txt`, 作为 Zig 用例的逐位基准。
//
// 构建 (走 Conan 的 xsimd/14.3.0.4ed4186e, 目标默认不构建):
//   cmake --build --preset release-dynamic --target mpr_simd_ref
//   ./build/release-dynamic/Release/mpr_simd_ref.exe simd_xsimd_avx2.txt
//
// 编译参数与 xsimd 自己的 AVX2 + FMA 构建同口径: `-mavx2 -mfma` 打开指令集,
// `-ffp-contract=off`(MSVC 为 `/fp:precise`) 阻止把 a*b+c 融合成 FMA, 融合只应出现在
// xsimd 显式调用 fma/fnma 的地方。
//
// 未定义 SIMD_XSIMD_REF_BUILD 时整个编译单元为空: clangd / clang-tidy 在没有
// xsimd 头文件路径时也能正常解析本文件.

#if defined(SIMD_XSIMD_REF_BUILD)

#include <xsimd/xsimd.hpp>

#if !XSIMD_WITH_AVX2 || !XSIMD_WITH_FMA3_AVX2
#error "simd_xsimd_ref 需要 -mavx2 -mfma (xsimd 的 AVX2 + FMA3 构建)"
#endif

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <string>
#include <type_traits>
#include <vector>

namespace {
    constexpr size_t kScalars = 64;

    uint64_t sm64(uint64_t &state) {
        state += 0x9e3779b97f4a7c15ull;
        uint64_t z = state;
        z          = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
        z          = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
        return z ^ (z >> 31);
    }

    template <class T>
    struct Bits;
    template <>
    struct Bits<float> {
        using type = uint32_t;
        static const char *name() { return "f32"; }
    };
    template <>
    struct Bits<double> {
        using type = uint64_t;
        static const char *name() { return "f64"; }
    };
    template <>
    struct Bits<int8_t> {
        using type = uint8_t;
        static const char *name() { return "i8"; }
    };
    template <>
    struct Bits<uint8_t> {
        using type = uint8_t;
        static const char *name() { return "u8"; }
    };
    template <>
    struct Bits<int16_t> {
        using type = uint16_t;
        static const char *name() { return "i16"; }
    };
    template <>
    struct Bits<uint16_t> {
        using type = uint16_t;
        static const char *name() { return "u16"; }
    };
    template <>
    struct Bits<int32_t> {
        using type = uint32_t;
        static const char *name() { return "i32"; }
    };
    template <>
    struct Bits<uint32_t> {
        using type = uint32_t;
        static const char *name() { return "u32"; }
    };
    template <>
    struct Bits<int64_t> {
        using type = uint64_t;
        static const char *name() { return "i64"; }
    };
    template <>
    struct Bits<uint64_t> {
        using type = uint64_t;
        static const char *name() { return "u64"; }
    };

    template <class T>
    typename Bits<T>::type bits_of(T v) {
        typename Bits<T>::type b;
        std::memcpy(&b, &v, sizeof(b));
        return b;
    }

    template <class T>
    T from_bits(typename Bits<T>::type b) {
        T v;
        std::memcpy(&v, &b, sizeof(v));
        return v;
    }

    template <class T>
    std::vector<typename Bits<T>::type> corpus_bits() {
        using U = typename Bits<T>::type;
        std::vector<U> edges;
        if constexpr (std::is_same_v<T, float>) {
            edges = {0x00000000u, 0x80000000u, 0x00000001u, 0x807fffffu, 0x00800000u, 0x80800000u, 0x3f800000u,
                     0xbf800000u, 0x3fc00000u, 0xbfc00000u, 0x40200000u, 0xc0200000u, 0x3f000000u, 0xbf000000u,
                     0x3eaaaaabu, 0xbeaaaaabu, 0x42f60000u, 0xc2f60000u, 0x477fff00u, 0xc77fff00u, 0x4b000000u,
                     0x4b800000u, 0x4f000000u, 0xcf000000u, 0x7f7fffffu, 0xff7fffffu, 0x7f800000u, 0xff800000u,
                     0x7fc00000u, 0xffc00001u, 0x7fa00001u, 0x34000000u};
        } else if constexpr (std::is_same_v<T, double>) {
            edges = {0x0000000000000000ull, 0x8000000000000000ull, 0x0000000000000001ull, 0x800fffffffffffffull,
                     0x0010000000000000ull, 0x8010000000000000ull, 0x3ff0000000000000ull, 0xbff0000000000000ull,
                     0x3ff8000000000000ull, 0xbff8000000000000ull, 0x4004000000000000ull, 0xc004000000000000ull,
                     0x3fe0000000000000ull, 0xbfe0000000000000ull, 0x3fd5555555555555ull, 0xbfd5555555555555ull,
                     0x405ec00000000000ull, 0xc05ec00000000000ull, 0x40efffe000000000ull, 0xc0efffe000000000ull,
                     0x4330000000000000ull, 0x4340000000000000ull, 0x41e0000000000000ull, 0xc1e0000000000000ull,
                     0x7fefffffffffffffull, 0xffefffffffffffff,    0x7ff0000000000000ull, 0xfff0000000000000ull,
                     0x7ff8000000000000ull, 0xfff8000000000001ull, 0x7ff4000000000001ull, 0x3cb0000000000000ull};
        } else if constexpr (std::is_same_v<T, int8_t>) {
            edges = {0u,    1u, 0xffu, 0x7fu, 0x80u, 0x7eu, 0x81u, 2u,    0xfeu, 0x40u,
                     0xc0u, 3u, 0xfdu, 0x55u, 0xaau, 0x0fu, 0xf0u, 0x08u, 0xf8u, 0x12u};
        } else if constexpr (std::is_same_v<T, uint8_t>) {
            edges = {0u,    1u,    2u,    3u,    0xffu, 0xfeu, 0x7fu, 0x80u, 0x10u, 0xf0u,
                     0x55u, 0xaau, 0x40u, 0xc0u, 0x12u, 0x0fu, 0x08u, 0x04u, 0xf8u, 0x01u};
        } else if constexpr (std::is_same_v<T, int16_t>) {
            edges = {0u,      1u,      0xffffu, 0x7fffu, 0x8000u, 0x7ffeu, 0x8001u, 2u,      0xfffeu, 0x4000u,
                     0xc000u, 0x0100u, 0xff00u, 0x5555u, 0xaaaau, 3u,      0x00ffu, 0xff01u, 0x1234u, 0xedccu};
        } else if constexpr (std::is_same_v<T, uint16_t>) {
            edges = {0u,      1u,      2u,      3u,      0xffffu, 0xfffeu, 0x7fffu, 0x8000u, 0x0100u, 0xff00u,
                     0x5555u, 0xaaaau, 0x4000u, 0xc000u, 0x1234u, 0x00ffu, 0x0800u, 0x0004u, 0xfff8u, 0x0001u};
        } else if constexpr (std::is_same_v<T, int32_t>) {
            edges = {0u,          1u,          0xffffffffu, 0x7fffffffu, 0x80000000u, 0x7ffffffeu, 0x80000001u,
                     2u,          0xfffffffeu, 0x40000000u, 0xc0000000u, 0x00010000u, 0xffff0000u, 0x55555555u,
                     0xaaaaaaaau, 0x7fff0000u, 0x80010000u, 3u,          0xfffffffdu, 0x12345678u};
        } else if constexpr (std::is_same_v<T, uint32_t>) {
            edges = {0u,          1u,          2u,          3u,          0xffffffffu, 0xfffffffeu, 0x7fffffffu,
                     0x80000000u, 0x00010000u, 0xffff0000u, 0x55555555u, 0xaaaaaaaau, 0x40000000u, 0xc0000000u,
                     0x12345678u, 0x7fff0000u, 0x80010000u, 4u,          0xffffffu,   0x1000000u};
        } else if constexpr (std::is_same_v<T, int64_t>) {
            edges = {0ull,
                     1ull,
                     0xffffffffffffffffull,
                     0x7fffffffffffffffull,
                     0x8000000000000000ull,
                     0x7ffffffffffffffeull,
                     0x8000000000000001ull,
                     2ull,
                     0xfffffffffffffffeull,
                     0x4000000000000000ull,
                     0xc000000000000000ull,
                     0x0000000100000000ull,
                     0xffffffff00000000ull,
                     0x5555555555555555ull,
                     0xaaaaaaaaaaaaaaaaull,
                     3ull,
                     0x00000000ffffffffull,
                     0xffffffff00000001ull,
                     0x0123456789abcdefull,
                     0xfedcba9876543210ull};
        } else {
            edges = {0ull,
                     1ull,
                     2ull,
                     3ull,
                     0xffffffffffffffffull,
                     0xfffffffffffffffeull,
                     0x7fffffffffffffffull,
                     0x8000000000000000ull,
                     0x0000000100000000ull,
                     0xffffffff00000000ull,
                     0x5555555555555555ull,
                     0xaaaaaaaaaaaaaaaaull,
                     0x4000000000000000ull,
                     0xc000000000000000ull,
                     0x0123456789abcdefull,
                     0xfedcba9876543210ull,
                     0x00000000ffffffffull,
                     0xffffffff00000001ull,
                     4ull,
                     0x100000000ull};
        }
        uint64_t       state = 0x243f6a8885a308d3ull ^ static_cast<uint64_t>(sizeof(T) * 0x9e37u);
        std::vector<U> out   = edges;
        while (out.size() < kScalars) {
            U r = static_cast<U>(sm64(state));
            if constexpr (std::is_same_v<T, float>)
                r = (r & 0x807fffffu) | 0x3f000000u;
            else if constexpr (std::is_same_v<T, double>)
                r = (r & 0x800fffffffffffffull) | 0x3fe0000000000000ull;
            out.push_back(r);
        }
        return out;
    }

    template <class T>
    std::string hexline(const T *buf, size_t n) {
        using U             = typename Bits<T>::type;
        constexpr bool is64 = sizeof(U) == 8;
        std::string    s;
        char           b[32];
        for (size_t i = 0; i < n; ++i) {
            U v = bits_of(buf[i]);
            if constexpr (is64)
                std::snprintf(b, sizeof(b), " %016llx", static_cast<unsigned long long>(v));
            else
                std::snprintf(b, sizeof(b), " %08x", static_cast<unsigned>(v));
            s += b;
        }
        return s;
    }

    template <class T, class B>
    void emit(std::ofstream &os, const char *op, const B &v) {
        using R = typename B::value_type;
        alignas(64) R buf[B::size];
        v.store_aligned(buf);
        os << op << ' ' << Bits<T>::name() << ' ' << B::size << hexline(buf, B::size) << '\n';
    }

    // xsimd 14.3.0 没有 batch 版 popcount, 逐 lane 用 detail 里的标量实现,
    // 输出格式与 emit 相同(计数按 T 的无符号位宽写出)。
    template <class T, class B>
    void emit_counts(std::ofstream &os, const char *op, const B &v) {
        alignas(64) T buf[B::size];
        v.store_aligned(buf);
        T counts[B::size];
        for (size_t i = 0; i < B::size; ++i)
            counts[i] = static_cast<T>(xsimd::detail::popcount(buf[i]));
        os << op << ' ' << Bits<T>::name() << ' ' << B::size << hexline(counts, B::size) << '\n';
    }

    template <class T>
    void emit_bool(std::ofstream &os, const char *op, const xsimd::batch_bool<T> &m) {
        os << op << ' ' << Bits<T>::name() << ' ' << xsimd::batch_bool<T>::size;
        for (size_t i = 0; i < xsimd::batch_bool<T>::size; ++i)
            os << ' ' << (m.get(i) ? 1 : 0);
        os << '\n';
    }

    template <class T>
    void emit_scalar(std::ofstream &os, const char *op, T v) {
        char b[32];
        using U = typename Bits<T>::type;
        if constexpr (sizeof(U) == 8)
            std::snprintf(b, sizeof(b), "%016llx", static_cast<unsigned long long>(bits_of(v)));
        else
            std::snprintf(b, sizeof(b), "%08x", static_cast<unsigned>(bits_of(v)));
        os << op << ' ' << Bits<T>::name() << " 1 " << b << '\n';
    }

    template <class U>
    void emit_line(std::ofstream &os, const char *op, const char *type, U in, U out) {
        char b[80];
        if constexpr (sizeof(U) == 8)
            std::snprintf(b, sizeof(b), "%s %s 1 %016llx %016llx\n", op, type,
                          static_cast<unsigned long long>(in), static_cast<unsigned long long>(out));
        else
            std::snprintf(b, sizeof(b), "%s %s 1 %08x %08x\n", op, type,
                          static_cast<unsigned>(in), static_cast<unsigned>(out));
        os << b;
    }

    // Go 侧的逐标量参考值: 每行 `<op> <type> 1 <in-hex> <out-hex>`，op 为 exp / log / exp2 / log2 / log10 / floor / ceil / trunc / nearbyint。
    // 只给 float / double 用; 与批量路径只差「一次算一个 lane」, 逐元素结果相同。
    template <class T>
    void dump_go_math(std::ofstream &os, const std::vector<T> &scalars) {
        for (size_t i = 0; i < scalars.size(); ++i) {
            T in = scalars[i];
            emit_line(os, "exp", Bits<T>::name(), bits_of(in), bits_of(xsimd::exp(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "log", Bits<T>::name(), bits_of(in), bits_of(xsimd::log(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "exp2", Bits<T>::name(), bits_of(in), bits_of(xsimd::exp2(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "log2", Bits<T>::name(), bits_of(in), bits_of(xsimd::log2(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "log10", Bits<T>::name(), bits_of(in), bits_of(xsimd::log10(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "floor", Bits<T>::name(), bits_of(in), bits_of(xsimd::floor(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "ceil", Bits<T>::name(), bits_of(in), bits_of(xsimd::ceil(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "trunc", Bits<T>::name(), bits_of(in), bits_of(xsimd::trunc(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "nearbyint", Bits<T>::name(), bits_of(in), bits_of(xsimd::nearbyint(xsimd::batch<T>(in)).get(0)));
        }
    }

    template <class T>
    void dump_hypot(std::ofstream &os, const std::vector<T> &scalars) {
        char b[96];
        for (size_t i = 0; i < scalars.size(); ++i) {
            T x = scalars[i];
            T y = scalars[(i * 7 + 3) % scalars.size()];
            T r = xsimd::hypot(xsimd::batch<T>(x), xsimd::batch<T>(y)).get(0);
            if constexpr (sizeof(T) == 8)
                std::snprintf(b, sizeof(b), "hypot %s 1 %016llx %016llx %016llx\n", Bits<T>::name(),
                              static_cast<unsigned long long>(bits_of(x)),
                              static_cast<unsigned long long>(bits_of(y)),
                              static_cast<unsigned long long>(bits_of(r)));
            else
                std::snprintf(b, sizeof(b), "hypot %s 1 %08x %08x %08x\n", Bits<T>::name(),
                              static_cast<unsigned>(bits_of(x)),
                              static_cast<unsigned>(bits_of(y)),
                              static_cast<unsigned>(bits_of(r)));
            os << b;
        }
    }

    // Go 侧的 pow 参考值: 每个底数与一组固定指数配对, 覆盖 ±0、负数底数、奇偶整数
    // 指数、半整数与非数指数。每行 `<op> <type> 1 <base> <exp> <out>`。
    template <class T>
    void dump_pow(std::ofstream &os, const std::vector<T> &bases) {
        using U        = typename Bits<T>::type;
        const T exps[] = {T(0.0), T(-0.0), T(1.0), T(-1.0), T(2.0), T(3.0), T(0.5), T(-0.5), T(123.0),
                          std::numeric_limits<T>::infinity(), -std::numeric_limits<T>::infinity(),
                          std::numeric_limits<T>::quiet_NaN()};
        char    b[96];
        for (size_t i = 0; i < bases.size(); ++i) {
            for (T e : exps) {
                T x = bases[i];
                T r = xsimd::pow(xsimd::batch<T>(x), xsimd::batch<T>(e)).get(0);
                if constexpr (sizeof(U) == 8)
                    std::snprintf(b, sizeof(b), "pow %s 1 %016llx %016llx %016llx\n", Bits<T>::name(),
                                  static_cast<unsigned long long>(bits_of(x)),
                                  static_cast<unsigned long long>(bits_of(e)),
                                  static_cast<unsigned long long>(bits_of(r)));
                else
                    std::snprintf(b, sizeof(b), "pow %s 1 %08x %08x %08x\n", Bits<T>::name(),
                                  static_cast<unsigned>(bits_of(x)), static_cast<unsigned>(bits_of(e)),
                                  static_cast<unsigned>(bits_of(r)));
                os << b;
            }
        }
    }

    // Go 侧补充的逐标量参考值: 格式同 dump_go_math, 单独成段追加在参考文件尾部。
    template <class T>
    void dump_go_math_extra(std::ofstream &os, const std::vector<T> &scalars) {
        for (size_t i = 0; i < scalars.size(); ++i) {
            T in = scalars[i];
            emit_line(os, "exp10", Bits<T>::name(), bits_of(in), bits_of(xsimd::exp10(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "expm1", Bits<T>::name(), bits_of(in), bits_of(xsimd::expm1(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "log1p", Bits<T>::name(), bits_of(in), bits_of(xsimd::log1p(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "cbrt", Bits<T>::name(), bits_of(in), bits_of(xsimd::cbrt(xsimd::batch<T>(in)).get(0)));
            emit_line(os, "round", Bits<T>::name(), bits_of(in), bits_of(xsimd::round(xsimd::batch<T>(in)).get(0)));
        }
    }

    // Go 侧的归约参考值: 每个整批一行 `<op> <type> 1 <out>`, 只有结果一个位模式。
    template <class T>
    void dump_go_reduce(std::ofstream &os, const std::vector<T> &scalars) {
        using B            = xsimd::batch<T>;
        constexpr size_t N = B::size;
        for (size_t i = 0; i + N <= scalars.size(); i += N) {
            B v = B::load_unaligned(scalars.data() + i);
            emit_scalar(os, "reduce_min", xsimd::reduce_min(v));
            emit_scalar(os, "reduce_max", xsimd::reduce_max(v));
        }
    }

    template <class T, size_t N>
    void run_type(std::ofstream &os, const std::vector<T> &scalars) {
        using B            = xsimd::batch<T>;
        constexpr size_t M = kScalars / N;
        std::vector<B>   vs;
        for (size_t i = 0; i < M; ++i)
            vs.push_back(B::load_unaligned(scalars.data() + i * N));

        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "neg", -vs[i]);
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "incr", xsimd::incr(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "decr", xsimd::decr(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "abs", xsimd::abs(vs[i]));

        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "add", xsimd::add(vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "sub", xsimd::sub(vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "mul", xsimd::mul(vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i) {
            auto d = vs[(i * 5 + 3) % M];
            if constexpr (std::is_integral_v<T>)
                d = xsimd::select(d == T(0), B(T(1)), d);
            emit<T>(os, "div", xsimd::div(vs[i], d));
        }
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "min", xsimd::min(vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "max", xsimd::max(vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "select", xsimd::select(vs[i] < vs[(i * 5 + 3) % M], vs[i], vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "incr_if", xsimd::incr_if(vs[i], vs[i] < vs[(i * 5 + 3) % M]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "decr_if", xsimd::decr_if(vs[i], vs[i] < vs[(i * 5 + 3) % M]));

        for (size_t i = 0; i < M; ++i)
            emit<T>(
                os,
                "bitand",
                xsimd::bitwise_cast<T>(xsimd::bitwise_and(
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[i]),
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[(i * 5 + 3) % M]))));
        for (size_t i = 0; i < M; ++i)
            emit<T>(
                os,
                "bitor",
                xsimd::bitwise_cast<T>(xsimd::bitwise_or(
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[i]),
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[(i * 5 + 3) % M]))));
        for (size_t i = 0; i < M; ++i)
            emit<T>(
                os,
                "bitxor",
                xsimd::bitwise_cast<T>(xsimd::bitwise_xor(
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[i]),
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[(i * 5 + 3) % M]))));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os,
                    "bitnot",
                    xsimd::bitwise_cast<T>(xsimd::bitwise_not(
                        xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[i]))));
        for (size_t i = 0; i < M; ++i)
            emit<T>(
                os,
                "bitandnot",
                xsimd::bitwise_cast<T>(xsimd::bitwise_andnot(
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[i]),
                    xsimd::bitwise_cast<std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>>(vs[(i * 5 + 3) % M]))));

        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "eq", vs[i] == vs[(i * 5 + 3) % M]);
        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "neq", vs[i] != vs[(i * 5 + 3) % M]);
        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "lt", vs[i] < vs[(i * 5 + 3) % M]);
        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "le", vs[i] <= vs[(i * 5 + 3) % M]);
        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "gt", vs[i] > vs[(i * 5 + 3) % M]);
        for (size_t i = 0; i < M; ++i)
            emit_bool<T>(os, "ge", vs[i] >= vs[(i * 5 + 3) % M]);

        for (size_t i = 0; i < M; ++i)
            emit_scalar<T>(os, "reduce_add", xsimd::reduce_add(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit_scalar<T>(os, "reduce_mul", xsimd::reduce_mul(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit_scalar<T>(os, "reduce_min", xsimd::reduce_min(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit_scalar<T>(os, "reduce_max", xsimd::reduce_max(vs[i]));

        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "rotate_left3", xsimd::rotate_left<3>(vs[i]));
        for (size_t i = 0; i < M; ++i)
            emit<T>(os, "rotate_right3", xsimd::rotate_right<3>(vs[i]));

        if constexpr (sizeof(T) >= 4) {
            using I = std::conditional_t<sizeof(T) == 4, uint32_t, uint64_t>;
            std::vector<I> idx(N);
            for (size_t k = 0; k < N; ++k)
                idx[k] = static_cast<I>((k * 3 + 1) % N);
            auto iv = xsimd::batch<I>::load_unaligned(idx.data());
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "swizzle", xsimd::swizzle(vs[i], iv));
        }

        if constexpr (std::is_floating_point_v<T>) {
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sqrt", xsimd::sqrt(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "ceil", xsimd::ceil(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "floor", xsimd::floor(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "trunc", xsimd::trunc(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "round", xsimd::round(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "nearbyint", xsimd::nearbyint(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "rint", xsimd::rint(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sign", xsimd::sign(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "signnz", xsimd::signnz(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "copysign", xsimd::copysign(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "bitofsign", xsimd::bitofsign(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fma", xsimd::fma(vs[i], vs[(i * 5 + 3) % M], vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fms", xsimd::fms(vs[i], vs[(i * 5 + 3) % M], vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fnma", xsimd::fnma(vs[i], vs[(i * 5 + 3) % M], vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fnms", xsimd::fnms(vs[i], vs[(i * 5 + 3) % M], vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fmas", xsimd::fmas(vs[i], vs[(i * 5 + 3) % M], vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "hypot", xsimd::hypot(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fdim", xsimd::fdim(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "fmod", xsimd::fmod(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "remainder", xsimd::remainder(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "nextafter", xsimd::nextafter(vs[i], vs[(i * 5 + 3) % M]));
            {
                using I = std::conditional_t<sizeof(T) == 4, int32_t, int64_t>;
                std::vector<I> ev(N);
                for (size_t k = 0; k < N; ++k)
                    ev[k] = static_cast<I>((k * 5 + 1) % 21 - 10);
                auto eb = xsimd::batch<I>::load_unaligned(ev.data());
                for (size_t i = 0; i < M; ++i)
                    emit<T>(os, "ldexp", xsimd::ldexp(vs[i], eb));
                for (size_t i = 0; i < M; ++i) {
                    xsimd::batch<I> ex;
                    auto            frac = xsimd::frexp(vs[i], ex);
                    emit<T>(os, "frexp_frac", frac);
                    emit<T>(os, "frexp_exp", ex);
                }
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "exp", xsimd::exp(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "exp2", xsimd::exp2(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "log", xsimd::log(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "log2", xsimd::log2(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "log10", xsimd::log10(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "pow", xsimd::pow(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "cbrt", xsimd::cbrt(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "expm1", xsimd::expm1(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "log1p", xsimd::log1p(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "exp10", xsimd::exp10(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sin", xsimd::sin(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "cos", xsimd::cos(vs[i]));
            for (size_t i = 0; i < M; ++i) {
                auto sc = xsimd::sincos(vs[i]);
                emit<T>(os, "sincos_sin", sc.first);
                emit<T>(os, "sincos_cos", sc.second);
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "tan", xsimd::tan(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "asin", xsimd::asin(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "acos", xsimd::acos(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "atan", xsimd::atan(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "atan2", xsimd::atan2(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sinh", xsimd::sinh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "cosh", xsimd::cosh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "tanh", xsimd::tanh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "asinh", xsimd::asinh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "acosh", xsimd::acosh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "atanh", xsimd::atanh(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "erf", xsimd::erf(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "erfc", xsimd::erfc(vs[i]));
            for (size_t i = 0; i < M; ++i) {
                bool safe = true;
                if constexpr (sizeof(T) == 8) {
                    alignas(64) T buf[B::size];
                    vs[i].store_aligned(buf);
                    for (size_t k = 0; k < B::size; ++k)
                        if (buf[k] < T(-34.0))
                            safe = false;
                }
                if (safe)
                    emit<T>(os, "lgamma", xsimd::lgamma(vs[i]));
            }
            for (size_t i = 0; i < M; ++i) {
                bool          safe = true;
                alignas(64) T buf[B::size];
                vs[i].store_aligned(buf);
                const T huge = T(10000.0);
                for (size_t k = 0; k < B::size; ++k)
                    if (buf[k] > huge)
                        safe = false;
                if (safe)
                    emit<T>(os, "tgamma", xsimd::tgamma(vs[i]));
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "clip", xsimd::clip(vs[i], vs[(i * 5 + 3) % M], vs[(i * 7 + 1) % M]));
            for (size_t i = 0; i < M; ++i)
                emit_bool<T>(os, "isnan", xsimd::isnan(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit_bool<T>(os, "isinf", xsimd::isinf(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit_bool<T>(os, "isfinite", xsimd::isfinite(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit_bool<T>(os, "is_flint", xsimd::is_flint(vs[i]));
            auto castable = [](const B &v) {
                if constexpr (sizeof(T) != 8)
                    return true;
                else {
                    alignas(64) T buf[B::size];
                    v.store_aligned(buf);
                    for (size_t k = 0; k < B::size; ++k)
                        if (!(buf[k] == buf[k]) || buf[k] < T(-9223372036854775808.0) ||
                            buf[k] >= T(9223372036854775808.0))
                            return false;
                    return true;
                }
            };
            for (size_t i = 0; i < M; ++i)
                if (castable(vs[i]))
                    emit<T>(
                        os, "to_int", xsimd::batch_cast<std::conditional_t<sizeof(T) == 4, int32_t, int64_t>>(vs[i]));
            for (size_t i = 0; i < M; ++i)
                if (castable(vs[i]))
                    emit<T>(os, "to_float_int", xsimd::to_float(xsimd::to_int(vs[i])));
        } else {
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sadd", xsimd::sadd(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "ssub", xsimd::ssub(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "avg", xsimd::avg(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "avgr", xsimd::avgr(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "mul_hi", xsimd::mul_hi(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "mul_lo", xsimd::mul_lo(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i) {
                auto d = vs[(i * 5 + 3) % M];
                d      = xsimd::select(d == T(0), B(T(1)), d);
                emit<T>(os, "remainder", xsimd::remainder(vs[i], d));
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "nextafter", xsimd::nextafter(vs[i], vs[(i * 5 + 3) % M]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "sign", xsimd::sign(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "signnz", xsimd::signnz(vs[i]));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "bitofsign", xsimd::bitofsign(vs[i]));
            if constexpr (std::is_unsigned_v<T>) {
                for (size_t i = 0; i < M; ++i)
                    emit_counts<T>(os, "popcount", vs[i]);
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "rotl3", xsimd::rotl(vs[i], 3));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "rotr3", xsimd::rotr(vs[i], 3));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "shl3", xsimd::bitwise_lshift(vs[i], 3));
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "shr3", xsimd::bitwise_rshift(vs[i], 3));
            for (size_t i = 0; i < M; ++i)
                emit<T>(
                    os, "shlv", xsimd::bitwise_lshift(vs[i], vs[(i * 5 + 3) % M] & static_cast<T>(sizeof(T) * 8 - 1)));
            for (size_t i = 0; i < M; ++i)
                emit<T>(
                    os, "shrv", xsimd::bitwise_rshift(vs[i], vs[(i * 5 + 3) % M] & static_cast<T>(sizeof(T) * 8 - 1)));
            if constexpr (std::is_signed_v<T> && sizeof(T) >= 4) {
                for (size_t i = 0; i < M; ++i)
                    emit<T>(os, "to_float", xsimd::to_float(vs[i]));
            }
            for (size_t i = 0; i < M; ++i)
                emit<T>(os, "cast_same", xsimd::batch_cast<T>(vs[i]));
        }
    }
}  // namespace

int main(int argc, char **argv) {
    const char   *ref_path = argc > 1 ? argv[1] : "simd_xsimd_avx2.txt";
    std::ofstream ref(ref_path, std::ios::binary);

    // 可选的第二个输出: Go 用例的逐标量 exp 参考值。
    const char   *go_path = argc > 2 ? argv[2] : nullptr;
    std::ofstream go_ref;
    if (go_path)
        go_ref.open(go_path, std::ios::binary);

    {
        auto               bits = corpus_bits<float>();
        std::vector<float> v;
        for (auto b : bits)
            v.push_back(from_bits<float>(b));
        run_type<float, 8>(ref, v);
        if (go_path) {
            dump_go_math<float>(go_ref, v);
            dump_hypot<float>(go_ref, v);
            dump_pow<float>(go_ref, v);
            dump_go_math_extra<float>(go_ref, v);
            dump_go_reduce<float>(go_ref, v);
        }
    }
    {
        auto                bits = corpus_bits<double>();
        std::vector<double> v;
        for (auto b : bits)
            v.push_back(from_bits<double>(b));
        run_type<double, 4>(ref, v);
        if (go_path) {
            dump_go_math<double>(go_ref, v);
            dump_hypot<double>(go_ref, v);
            dump_pow<double>(go_ref, v);
            dump_go_math_extra<double>(go_ref, v);
            dump_go_reduce<double>(go_ref, v);
        }
    }
    {
        auto                 bits = corpus_bits<int32_t>();
        std::vector<int32_t> v;
        for (auto b : bits)
            v.push_back(from_bits<int32_t>(b));
        run_type<int32_t, 8>(ref, v);
    }
    {
        auto                  bits = corpus_bits<uint32_t>();
        std::vector<uint32_t> v;
        for (auto b : bits)
            v.push_back(from_bits<uint32_t>(b));
        run_type<uint32_t, 8>(ref, v);
    }
    {
        auto                 bits = corpus_bits<int64_t>();
        std::vector<int64_t> v;
        for (auto b : bits)
            v.push_back(from_bits<int64_t>(b));
        run_type<int64_t, 4>(ref, v);
    }
    {
        auto                  bits = corpus_bits<uint64_t>();
        std::vector<uint64_t> v;
        for (auto b : bits)
            v.push_back(from_bits<uint64_t>(b));
        run_type<uint64_t, 4>(ref, v);
    }
    {
        auto                bits = corpus_bits<int8_t>();
        std::vector<int8_t> v;
        for (auto b : bits)
            v.push_back(from_bits<int8_t>(b));
        run_type<int8_t, 32>(ref, v);
    }
    {
        auto                 bits = corpus_bits<uint8_t>();
        std::vector<uint8_t> v;
        for (auto b : bits)
            v.push_back(from_bits<uint8_t>(b));
        run_type<uint8_t, 32>(ref, v);
    }
    {
        auto                 bits = corpus_bits<int16_t>();
        std::vector<int16_t> v;
        for (auto b : bits)
            v.push_back(from_bits<int16_t>(b));
        run_type<int16_t, 16>(ref, v);
    }
    {
        auto                  bits = corpus_bits<uint16_t>();
        std::vector<uint16_t> v;
        for (auto b : bits)
            v.push_back(from_bits<uint16_t>(b));
        run_type<uint16_t, 16>(ref, v);
    }
    ref.flush();
    return ref ? 0 : 1;
}

#endif  // SIMD_XSIMD_REF_BUILD
