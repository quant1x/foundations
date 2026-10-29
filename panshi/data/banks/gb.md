# 英国(GB)有公开汇率页面的商业银行

字段口径见 [README.md](README.md)。核对日期 2026-10-29, 方法同上: 探测状态码 + 关键词命中。

## 一、已验证

| 银行 | 汇率页 | 页面类型 | 验证 | 抓取提示 |
| --- | --- | --- | --- | --- |
| Barclays | <https://www.barclays.co.uk/travel/> | 旅行外汇(travel money) | 200, 命中"exchange rate" | 页面为旅行换汇入口, 牌价随行就市, 非逐日基准 |
| Lloyds | <https://www.lloydsbank.com/travel/currency-exchange-rates.html> | 旅行外汇牌价 | 200, 关键词未命中(前端渲染) | 需渲染或抓接口; 与 Barclays 同属零售价 |
| NatWest | <https://www.natwest.com/life-moments/travel.html> | 旅行外汇入口 | 200, 命中"travel money" | 实际牌价在子页, 需再跟一层 |

## 二、待核

| 银行 | 现象 |
| --- | --- |
| HSBC UK | `hsbc.co.uk/foreign-exchange/` 与 `/travel/foreign-exchange/` 均 404 |
| Santander UK | `santander.co.uk/.../foreign-exchange-rates` 404 |

## 三、口径

- 英国四大行的公开页面都是**旅行外汇零售价**(含手续费与点差), 不是批发价; 做估值时不可当基准。
- 逐日基准取 **英格兰银行(BoE)每日即期汇率**(工作日发布), 与 ECB、美联储 H.10 同属一类。
- 本文件**不是持牌名录**; 吸收存款机构看 PRA 授权名单与 FCA Financial Services Register。
- 换汇页面随促销改版频繁, 抓取失败时先回本文件核对路径。
