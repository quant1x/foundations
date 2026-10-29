# 香港(HK)有公开汇率页面的商业银行

字段口径见 [README.md](README.md)。核对日期 2026-10-29, 方法: 逐个 URL 探测状态码, 再在返回的
HTML 里查"匯率 / 汇率 / exchange rate"等关键词 —— **只收能落到具体汇率页面的银行**。

## 一、已验证

| 银行 | 汇率页 | 页面类型 | 验证 | 抓取提示 |
| --- | --- | --- | --- | --- |
| 恒生银行 | <https://www.hangseng.com/en-hk/personal/banking/rates/foreign-exchange-rates/> | 外币汇率表 | 200, 命中"exchange rate/foreign exchange" | 静态页面, 可直接解析; 中英文两版, 字段一致 |
| 汇丰香港 | <https://www.hsbc.com.hk/investments/products/foreign-exchange/currency-rate/> | 即时外币汇率 + 换算器 | 200, 命中"exchange rate/currency rate" | 页内为换算器, **优惠牌价需登录**, 公开页只宜作参考价 |

## 二、待核

| 银行 | 现象 |
| --- | --- |
| 中银香港 | 官网有牌价, 但试过的两个路径均 404, 未确认现行地址 |
| 渣打香港 | `sc.com/hk/rates/`、`/foreign-exchange/` 均 404 |
| 东亚银行 | `hkbea.com/html/en/exchange-rate.html` 404 |

## 三、口径

- 香港的银行牌价普遍分"现钞 / 现汇"与"一般客户 / 优越客户"两档, 公开页给的是一般客户价;
  比对时先确认档位。
- 本文件**不是持牌名录**; 认可机构名单见香港金融管理局的 Register of Authorized Institutions。
- 汇丰、恒生的页面以英文/繁体为主, 抓取时注意编码与货币对写法(如 `CNY` vs `RMB`)。
