// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! `#[cron_cache]` —— 把 `panshi::cache` 的按键缓存包装成属性宏。
//!
//! ```ignore
//! use panshi_macros::cron_cache;
//!
//! #[cron_cache("0 9 * * 1-5", tz = "Asia/Shanghai", maxsize = 128)]
//! fn open_quotes() -> Vec<String> { ... }
//! // 调试 / 用例可注入时钟:
//! #[cron_cache("0 9 * * 1-5", debug_clock = my_clock)]
//! fn other() -> u32 { ... }
//! ```
//!
//! 展开结果: 原函数改名为 `__cron_cache_<name>`, 同名包装函数持有一个
//! `OnceLock<CronCache<(参数类型...,), 返回类型>>`, 失效口径与函数形态的
//! `panshi::cache::cron_cache` 完全一致 —— 写入时刻之后的下一个触发点失效。
//!
//! 编译期约束(不满足直接报错):
//!
//! - 只支持**非泛型、同步的自由函数**; `async fn`、泛型、带接收者的方法会被拒绝;
//! - 参数必须是简单标识符, 类型需 owned 且实现 `Hash + Eq + Clone`(引用不能进静态缓存);
//! - 返回值需 `Clone` 且为具名类型(`impl Trait` 不能进静态缓存)。

use proc_macro::TokenStream;

use proc_macro2::{Span, TokenStream as TokenStream2};
use quote::{format_ident, quote};
use syn::{
    Error, FnArg, Ident, ItemFn, LitInt, LitStr, Pat, ReturnType, Token, Type,
    parse::{Parse, ParseStream},
    parse_macro_input,
};

/// 属性参数: 表达式必填, `tz` / `maxsize` / `debug_clock` 可选。
struct CronCacheArgs {
    expr: LitStr,
    tz: Option<LitStr>,
    maxsize: Option<LitInt>,
    debug_clock: Option<syn::Path>,
}

impl Parse for CronCacheArgs {
    fn parse(input: ParseStream) -> syn::Result<Self> {
        let expr: LitStr = input.parse()?;
        let mut tz = None;
        let mut maxsize = None;
        let mut debug_clock = None;
        while !input.is_empty() {
            input.parse::<Token![,]>()?;
            if input.is_empty() {
                break;
            }
            let key: Ident = input.parse()?;
            input.parse::<Token![=]>()?;
            match key.to_string().as_str() {
                "tz" => tz = Some(input.parse()?),
                "maxsize" => maxsize = Some(input.parse()?),
                "debug_clock" => debug_clock = Some(input.parse()?),
                other => {
                    return Err(Error::new(
                        key.span(),
                        format!("未知参数 `{other}`: cron_cache 只支持 tz / maxsize / debug_clock"),
                    ));
                }
            }
        }
        Ok(Self {
            expr,
            tz,
            maxsize,
            debug_clock,
        })
    }
}

/// 宏入口: 解析属性与函数项, 出错时转成 `compile_error!` 输出。
pub(crate) fn expand_entry(attr: TokenStream, item: TokenStream) -> TokenStream {
    let args = parse_macro_input!(attr as CronCacheArgs);
    let func = parse_macro_input!(item as ItemFn);
    match expand(args, func) {
        Ok(tokens) => tokens.into(),
        Err(error) => error.to_compile_error().into(),
    }
}

/// 把自由函数改写成带 cron 缓存的外壳: 参数元组作键, 原函数体挪进同名内部函数。
fn expand(args: CronCacheArgs, func: ItemFn) -> syn::Result<TokenStream2> {
    let ItemFn {
        attrs,
        vis,
        sig,
        block,
        ..
    } = func;

    if let Some(asyncness) = sig.asyncness {
        return Err(Error::new_spanned(
            asyncness,
            "cron_cache 暂不支持 async fn",
        ));
    }
    if !sig.generics.params.is_empty() {
        return Err(Error::new_spanned(
            &sig.generics,
            "cron_cache 不支持泛型函数: 每个单态化都需要独立缓存",
        ));
    }

    let mut names = Vec::new();
    let mut types = Vec::new();
    for input in &sig.inputs {
        let FnArg::Typed(typed) = input else {
            return Err(Error::new_spanned(
                input,
                "cron_cache 只支持自由函数, 不支持带接收者的方法",
            ));
        };
        let Pat::Ident(pat) = &*typed.pat else {
            return Err(Error::new_spanned(&typed.pat, "参数必须是简单标识符"));
        };
        if pat.mutability.is_some() || pat.by_ref.is_some() || pat.subpat.is_some() {
            return Err(Error::new_spanned(
                &typed.pat,
                "参数不支持 mut / ref / 子模式",
            ));
        }
        if let Type::Reference(reference) = &*typed.ty {
            return Err(Error::new_spanned(
                reference,
                "参数类型需 owned(引用无法放进静态缓存): 请改传 String、数值等拥有所有权的类型",
            ));
        }
        names.push(pat.ident.clone());
        types.push((*typed.ty).clone());
    }

    let ret = match &sig.output {
        ReturnType::Default => quote!(()),
        ReturnType::Type(_, ty) => {
            if let Type::ImplTrait(impl_trait) = &**ty {
                return Err(Error::new_spanned(
                    impl_trait,
                    "返回类型需具名(impl Trait 不能作为静态缓存的取值类型)",
                ));
            }
            quote!(#ty)
        }
    };

    let name = &sig.ident;
    let inner = format_ident!("__cron_cache_{name}");
    let key_ty = if names.is_empty() {
        quote!(())
    } else {
        quote!((#(#types,)*))
    };
    let key_expr = if names.is_empty() {
        quote!(())
    } else {
        quote!((#(#names.clone(),)*))
    };

    let expr = &args.expr;
    let tz_lit = args
        .tz
        .clone()
        .unwrap_or_else(|| LitStr::new("UTC", Span::call_site()));
    let tz = quote!(::panshi::cache::cron::parse_tz(#tz_lit).expect("cron_cache 时区名非法"));
    let maxsize = match &args.maxsize {
        Some(lit) => {
            let value = lit.base10_parse::<usize>()?;
            quote!(::core::option::Option::Some(#value))
        }
        None => quote!(::core::option::Option::Some(128usize)),
    };
    let build_cache = match &args.debug_clock {
        Some(clock) => quote! {
            ::panshi::cache::store::CronCache::with_clock(
                schedule,
                #maxsize,
                ::std::boxed::Box::new(#clock),
            )
        },
        None => quote! {
            ::panshi::cache::store::CronCache::new(schedule, #maxsize)
        },
    };

    let mut inner_sig = sig.clone();
    inner_sig.ident = inner.clone();

    Ok(quote! {
        #(#attrs)*
        #vis #sig {
            static CACHE: ::std::sync::OnceLock<
                ::panshi::cache::store::CronCache<#key_ty, #ret>
            > = ::std::sync::OnceLock::new();
            let cache = CACHE.get_or_init(|| {
                let schedule = ::panshi::cache::cron::CronSchedule::parse(#expr, #tz)
                    .expect("cron_cache 表达式非法");
                #build_cache
            });
            cache.get_or_insert_with(#key_expr, || #inner(#(#names),*))
        }

        #inner_sig #block
    })
}
