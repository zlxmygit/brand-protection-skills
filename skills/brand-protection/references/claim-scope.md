# 一项行动只核对一条依据

同一页面可以包含多个问题。分别建立行动，按接收方、地区和具体主张选择证据。公共事实和反证可以引用同一份原件。另一项行动的权利、声明、签名、费用和披露授权不能随之带入。

例如，商品页疑似复制照片、近似使用标志并仿制产品外观。为照片准备作品与页面位置对照，为标志核对权利及混淆证据，为外观核对设计图和当地保护范围。未证实售假或欺诈时保留线索。只缺其中一项材料，继续准备其他有据的行动。

## 填写步骤

1. 在仓库外的私有案件中核实主体、具体地区和官方程序。将适用地区放进 `markets`。用户只给出宽泛市场时，先保留原话并继续调查。不要用全球或大区标签代替结论。
2. 在行动中填写 `claim_scope` 的三项内容。按下表选择 `track` 和 `basis_type`，用 `jurisdiction` 指向本次核对的地区。每次只选一种依据。对未收录的程序保留独立草稿，先核对当地官方规则。
3. 明确列出 `right_ids`。同一行动可选多件同类权利。每条权利的 `territory` 用单个地区或地区列表明确覆盖本次地区。按权利原文核对登记、状态、许可和保护范围。跨区效力需单独核实。
4. 填写 `legal_or_policy_basis` 的实际依据、`claim_evidence_ids` 的主张证据、`requested_remedy` 的具体措施。正文只陈述本项主张，逐条审阅事实、正反证、附件和披露范围。共用证据不会自动成为对外附件。
5. 在 `jurisdiction_research` 为该地区保留唯一一条核查记录。填入 `jurisdiction`、选择理由、范围来源、`official_sources` 的公开 HTTPS 链接、带时区的 `checked_at`、`supported_routes` 中已核实的依据代码及缺口。真实核对后才能标记 `status` 为 `verified`。引用的依据文件应通过 `evidence_ids` 关联。

| 主张 `track` | 可选依据 `basis_type` | 本次选用的 `rights.type` |
|---|---|---|
| `copyright` | `copyright` 或 `dmca` | `copyright` |
| `trademark` | `trademark` | `trademark` |
| `counterfeit` | `counterfeit` | `trademark`，另需商品真伪证据 |
| `trade_dress` | `trade_dress` | `trade_dress` |
| `design` | `design` | `design` 或 `design_patent`，分开建行动 |
| `patent` | `patent` | `patent` |
| `domain_dispute` | `udrp` 或 `urs` | `trademark`，按各自门槛和救济另审 |
| `customs` | `customs` | 当地程序明确接受的一类权利，另核备案和货运信息 |
| `policy` | `platform_policy`、`impersonation`、`fraud`、`phishing`、`product_safety` 或 `dns_abuse` | 明确填 `right_ids: []`，以可核实行为和适用规则举证 |

`route` 记录程序或投递方式。可填主张或依据代码，也可在代码后加 `_form`。通用投递方式可填 `email`、`form`、`web_form`、`portal` 或 `ticket`。通用方式不决定法律依据。只有使用内置版权配置时才填写对应的 `channel_review` 和作品映射，行动的请求措施应与该角色可办理的事项完全一致。

域名争议的 `requested_remedy` 使用明确的措施代码。[UDRP](https://www.icann.org/resources/pages/policy-2024-02-21-en) 对应 `transfer_domain` 或 `cancel_domain`。[URS](https://newgtlds.icann.org/sites/default/files/procedure-21feb24-en.pdf) 对应 `suspend_domain`。两项规则核对于 2026-12-22。其他域名程序单独查证。海关备案和扣留分别用 `customs_recordation` 和 `detain_goods` 表示，先查目标地区是否受理。

## 合成示例

以下片段只演示如何把作品与同页的其他问题分开。正式记录还要填写案件、主体、来源和证据。

```json
{
  "route": "copyright_form",
  "claim_scope": {"track": "copyright", "basis_type": "dmca", "jurisdiction": "US"},
  "right_ids": ["work-1"],
  "legal_or_policy_basis": "DMCA, 17 U.S.C. § 512",
  "claim_evidence_ids": ["comparison-1"]
}
```

这里的 `US` 表示核对美国程序，不能从网站语言、域名或目标消费者位置推定适用。其他地区按当地规则另建行动。参阅[美国版权局第 512 条说明](https://www.copyright.gov/512/)、[美国专利商标局权利类型说明](https://www.uspto.gov/trademarks/basics/trademark-patent-copyright)和 [WIPO 域名争议指南](https://www.wipo.int/amc/en/domains/guide/)。这些入口核对于 2026-12-22。具体市场、海关和其他域名程序另见[地区参考](legal-regions.md)。

## 校验结果

[提交前审查](submission-review.md)和[渠道检查](channel-check.md)共用范围检查。缺少所选权利、不同类别混入、依据与路径冲突、适用地区未核实或请求越过内置渠道边界时，先拆分或补证。不得为通过检查更换标签或删除反证。

`record_consistent` 只说明结构和引用相符。工具能提示部分明确矛盾的中英文标签，无法核实官方链接的真实性、判定自由文本的全部含义或代替专业审查。逐句核对最终正文和附件。旧版权行动显示 `legacy_review_required` 时，先补齐本次范围并重新核对审批。任何结果都不授权外发。
