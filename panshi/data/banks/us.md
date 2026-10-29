# 美国(US)有公开汇率页面的商业银行

字段口径见 [README.md](README.md)。核对日期 2026-10-29, 方法同上: 探测状态码 + 关键词命中。

## 一、已验证

| 银行 | 汇率页 | 页面类型 | 验证 | 抓取提示 |
| --- | --- | --- | --- | --- |
| Wells Fargo | <https://www.wellsfargo.com/foreign-exchange/> | 外币兑换牌价 | 200, 命中"exchange rate/foreign exchange" | 公开页给的是零售兑换价, 与同业拆借价差距明显 |
| Bank of America | <https://www.bankofamerica.com/foreign-exchange/foreign-currency-exchange/> | 外币兑换牌价 | 200, 命中"exchange rate/foreign exchange" | 同上, 页内含汇率表与手续费说明 |

## 二、待核

| 银行 | 现象 |
| --- | --- |
| Citibank | `citi.com` 首页可达, 但企业/个人外汇牌价页未定位; 公开渠道以客户登录后报价为主 |
| HSBC USA | `us.hsbc.com/foreign-exchange/` 404 |
| JPMorgan Chase | 未找到公开牌价页, 对公客户经交易平台报价 |

## 三、口径

- **美国商业银行普遍不发布"官方逐日牌价"**: 公开的是零售兑换价(含点差与手续费), 与
  美联储 H.10、ECB 参考汇率这类基准价差几个百分点。做估值或对账不要拿银行零售价当基准。
- 逐日基准应取: 美联储 H.10(工作日 12:00 ET 发布)、ECB 参考汇率(工作日 16:00 CET)。
- 本文件**不是持牌名录**; 国民银行看 OCC 名录, 州成员 / 非成员看 FDIC BankFind。
