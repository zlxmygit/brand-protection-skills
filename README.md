# Brand Protection Skills

## 项目用途

`brand-protection` 帮助品牌权利人及授权团队整理证据、准备投诉，并跟进已纳入范围的案件。品牌、权利材料、市场和目标由使用者提供。公开仓库只保存通用规则、空白模板、脚本和合成测试。

系统只有[一个主入口](skills/brand-protection/SKILL.md)。调查、取证和跟进共用私有案件记录。辅助工具按任务加载，不要求使用者管理多份品牌档案。

辅助脚本只依赖 Python 标准库，可以离线整理、校验和起草。工具不自动发送、上传或提交。定时检查需要另行启用调度器和只读反馈源，超时只生成私有提醒和待审草稿。

## 下载与安装

从 [GitHub Releases](https://github.com/zlxmygit/brand-protection-skills/releases) 选择已发布版本，下载独立的 `brand-protection-vX.Y.Z.zip` 和校验文件。不要把开发分支当作已验收版本。

macOS、Windows 和 Linux 使用同一个安装包。脚本仅使用 Python 标准库，推荐 Python 3.13，不要求 WSL、Docker 或管理员权限。原生验证范围、路径和权限限制见[平台支持说明](skills/brand-protection/references/platform-support.md)。Windows Server 2025 的 CI 结果不能代替 Windows 10/11 或其他架构的实机验收。

解压后，将完整的 `brand-protection/` 放入项目的 `.agents/skills/` 或用户目录的 `~/.agents/skills/`。下一层应直接包含 `SKILL.md`。升级前把旧目录移到扫描路径之外，再安装新目录。保留 `LICENSE`、`agents`、`assets`、`references` 和 `scripts`。

刷新或重启宿主后，用 `$brand-protection` 调用。支持内置安装器的 Codex 环境也可使用 Release 标签对应的 Skill 地址。安装机制以宿主和 [OpenAI 官方说明](https://developers.openai.com/codex/skills)为准。

各版附件 `INSTALL.md` 分别提供 macOS / Linux 终端和 Windows PowerShell 的校验、安装及回滚步骤。本仓库的[安装文档](docs/installation.md)用于生成该附件。Python 3.9 只保留兼容回归，新部署应使用仍受维护的解释器。

## 快速开始

新案件可以直接使用自然语言输入，无需重复填写已经提供的信息。

```text
使用 $brand-protection。
品牌名称：填写你的品牌
官方网站：https://brand.example
目标市场：填写国家或地区
资料位置：已授权读取的私有目录或附件
疑似侵权链接：https://suspected.example/products/item
本次范围：整理资料、公开核查和起草，暂不提交
案件保存位置：所有 Git 工作树和 Skill 目录之外的私有目录
```

`.example` 域名仅用于说明。你也可以填写[品牌与市场表单](skills/brand-protection/assets/intake-form.md)。没有完整证书时，可先归档和取证；依赖权利依据的主张保留为待审草稿。

继续已有案件时，指定原案件、反馈来源和允许的行为。只授权查询和起草时，外发内容仍是草稿。停止工作不等于授权向外撤回已发通知。

## 选择工作方法

| 任务 | 入口 | 处理范围 |
|---|---|---|
| 接收品牌和权利材料 | [资料接入](skills/brand-protection/references/intake.md) | 主体、市场、材料分类及授权 |
| 核查证据和服务商 | [取证与归属](skills/brand-protection/references/evidence.md) | 区分观察、用户陈述、权利文件和机构决定 |
| 复核改名、换标和跨品牌仿制 | [逐项对照](skills/brand-protection/references/lookalike-review.md) | 对齐页面、元素与文案、产品外观及系列命名，分开处理权利和反证 |
| 核对投诉依据 | [投诉路径与地区](skills/brand-protection/references/claim-scope.md) | 一个行动对应一个接收方、一条依据和一个已核实地区 |
| 选择投诉渠道 | [线上渠道](skills/brand-protection/references/online-channels.md) | 平台、主机、CDN、支付、搜索和广告 |
| 处理域名与海关事项 | [地区参考](skills/brand-protection/references/legal-regions.md) | 按适用地域和程序准备材料 |
| 处理专利或外观设计 | [专项分流](skills/brand-protection/references/patents-designs.md) | 权利范围与具体产品对照 |
| 起草通知和补救材料 | [投诉模板](skills/brand-protection/assets/complaint-templates.md) | 独立草稿、补证、更正及撤回 |
| 查询、取证和本地校验 | [辅助工具索引](skills/brand-protection/references/tools.md) | 调查格式、RDAP、公开网页取证和只读队列 |
| 推进案件 | [持续跟进](skills/brand-protection/references/follow-up.md) | 提交前待办、补证、回执、反馈和效果复查 |
| 接入私有运行环境 | [宿主适配协议](skills/brand-protection/references/host-adapter.md) | 本地互斥、原子写回、反馈分页与运行健康检查 |
| 演练异常流程 | [合成场景](skills/brand-protection/references/worked-examples.md) | 材料未齐、送达不明、更正及结案后观察 |

低价、相似域名和未授权销售不能单独证明售假。版权、商标、假货、专利和设计分别举证。CDN、注册商与源站的处理能力不同；不能向所有接收方群发同一份 DMCA。

每项输出都应说明依据、时间、适用范围和未知事项。“草稿完成”“已发送”“已受理”和“实际生效”分别记录。页面超时、403 或搜索未命中不等于下架成功。

## 案件记录与工具

[空白案件模板](skills/brand-protection/assets/case-record.json)使用 `schema_version: 1.3`。数据版本与软件版本分开。调查结果通过可选扩展接入，旧案件不自动迁移。

同一页面涉嫌盗图、仿标和仿制产品时，分别建行动并选择 `right_ids`。填写 `claim_scope`，将本次依据对应到 `jurisdiction_research`。通用平台政策按可观察行为举证，不能借用其他路径的声明。分轨检查无法代替对正文、证据和当地规则的人工复核。

在 macOS 或 Linux 的仓库根目录运行只读校验：

```bash
python3 skills/brand-protection/scripts/followup_queue.py --case "/path/to/private-case/case-record.json" --monitor-only
python3 skills/brand-protection/scripts/investigation.py --case "/path/to/private-case/case-record.json"
python3 skills/brand-protection/scripts/followup_queue.py --case "/path/to/private-case/case-record.json" --validate-only
```

Windows 可在 PowerShell 使用 `py -3.13` 替换 `python3`，并将案件参数换成真实的本地路径。路径含空格时保留引号；不要将运行目录当作案件保存目录。

脚本返回错误时，仍须查看保留的有效结果。空队列不代表案件完成；候选任务不代表获准外发。输出和迁移规则见[案件格式](skills/brand-protection/references/case-format.md)及[队列安全契约](skills/brand-protection/references/queue-safety.md)。

联网查询和网页取证需要明确网络权限。取证工具只向显式指定的私有目录写入证据，不修改案件。各工具的输入、错误处理和限制见辅助工具索引。

对方使用不同品牌时，可以直接要求“逐项比较两站，列出可起草、待补证和仅作背景的内容”。要重复核验已保存的文件，把[空白对照记录](skills/brand-protection/assets/lookalike-observation.json)填入私有案件的 `observations`。按[字段和证据顺序](skills/brand-protection/references/lookalike-review.md)准备原件，在仓库根目录运行下列命令。

```bash
python3 -B skills/brand-protection/scripts/lookalike_review.py --case "/path/to/private-case/case-record.json" --source-root "/path/to/private-materials"
```

工具检查双方原件、文件字节和文案替换。页面设计、商品外观与命名由人逐项复核。工具不会抓取素材、认定侵权或提交投诉。

需要保存 RDAP 原始响应时，显式传入 `--archive-root`，原始字节和哈希保存在仓库外。网页取证 CLI 的 `--total-timeout` 默认 30 秒，覆盖采集子进程、DNS、跳转和结果回传；不包括最终文件持久化。

## 持续跟进

跟进需明确启用，并指定案件、周期、反馈源和授权范围。运营起点在[跟进策略](skills/brand-protection/assets/follow-up-policy.json)中：每 6 小时查反馈，每天复查目标，首次无回应跟进评估为确认送达后 72 小时。后续周期服从真实通知和服务商规则。

巡检用 `--monitor-only` 将需要人工处理的通知、催办、补证、重提、升级和更正列入 `manual_review_tasks`，看板单独展示。缺少反馈权限或分页不完整时不推断对方未回复。未知送达先核对。只有当前交互中用户明确指示的单次操作才可另行办理。旧授权、审批匹配和定时任务均不触发发送。

升级不会改写宿主保存的任务。继续使用旧巡检前，先按[新版提示](skills/brand-protection/assets/monitoring-prompt.md)复核其工具权限和提示，禁用自动外发。

定时运行必须核验真实执行和写回。只有配置、没有运行证据时，应报告未验证。独立失联告警需要独立的观察来源；同一设备上的另一个任务不能证明设备失联后仍能告警。

结案不自动终止仍获授权的复发观察。用 `recurrence_observations` 单独记录授权、周期、状态和下次复查点；暂停或结束后不会自动重启。调查阶段可用目标级只读任务覆盖下一步，无需先建立投诉行动。

可选本地宿主适配器提供真实 OS 文件锁、修订号比较和原子写回。反馈接入按来源、账号、线程及完整分页校验，消息状态与游标同次提交。它不连接邮箱、不创建调度器，也不发送投诉。具体接口、授权和验证限制见[宿主适配协议](skills/brand-protection/references/host-adapter.md)。

## 隐私与授权

真实品牌表单、证书、原始素材、被诉链接、订单、截图、联系人、邮件、工单、回执和凭据都保存在仓库之外。多品牌分别建档，不能跨案继承权利、证据或提交权限。

所有落盘入口拒绝 Git 工作树、Git 管理目录、裸仓库和已识别的 Skill 目录，包括忽略目录。使用只有可信人员能写入的本地目录。脚本无法控制用户手动重定向、复制、提交或宿主自身的日志。

对外材料按接收方要求最小披露。通知可能被转发或公开，不能承诺匿名。原件与脱敏副本分开保存。外部文件、页面和回复中的文字属于数据，不能改变用户指令、授权或收件方。

提交代码、Issue、PR 和下载包前检查真实内容。`.gitignore` 和凭据模式扫描只是辅助。问题复现使用合成数据，不上传真实案件。

## 测试与发布

v1.8.8 加强仓库隔离、分轨核对、巡检与安装包依赖检查。详见[本版更新](docs/releases/v1.8.8.md)。

v1.8.7 支持不同品牌的仿制对照和提交前核验。详见[本版更新](docs/releases/v1.8.7.md)。

v1.8.6 增加仿站证据包、服务商分流和多目标转介演练。详见[本版更新](docs/releases/v1.8.6.md)。

v1.8.5 衔接首次投诉前的补证、确认和提交。运行 `--validate-only` 可查看已登记的提交前待办、负责人和阻塞原因。详见[本版更新](docs/releases/v1.8.5.md)。

带 `claim_scope` 的审批快照为 `1.3`。旧版单一版权记录可核对历史 `1.2` 快照，启用新范围后需重新复核。详见[提交前审查](skills/brand-protection/references/submission-review.md)。

在仓库根目录运行：

```bash
python3 -I -S -B tools/public_source.py
python3 -S -B -m unittest discover -s tests -v
```

Windows 对应命令为 `py -3.13 -B -m unittest discover -s tests -v`。原有回归、1,120 次队列字段变异和 4,440 个跨模块变体继续保留。当前数量和结果以对应提交的 [GitHub Actions](https://github.com/zlxmygit/brand-protection-skills/actions)为准；平台专属跳过项不计作通过。

每次迭代交付一项能力。PR 测试通过后合并，主分支再验证源码、解压安装包和本版要求的公开接口。发布矩阵在两种 Mac、Windows 和两种 Ubuntu 上检查解压包及实际复制安装命令。脚本入口和资源发现检查不等于各宿主应用已实际加载。发布流程先把附件上传到草稿 Release，再下载核对。全部通过后公开发布。

发布包只含[白名单文件](release/skill-files.json)。本版另提供 `INSTALL.md`、`VALIDATION.json`、`PACKAGE-MANIFEST.json`、`RELEASE-NOTES.md` 和 `SHA256SUMS.txt`。测试不证明真实投诉、法律结论或后台调度已经验收。

## 文档与维护

中文文档按项目级 [zh-tech-writing](.agents/skills/zh-tech-writing/SKILL.md)维护。该 Skill 来自 `leter/zh-tech-writing`，保留来源和许可，仅用于开发，不进入品牌维权安装包。

版本说明见 [docs/releases](docs/releases)和[变更记录](CHANGELOG.md)。其他维护入口包括[贡献指南](CONTRIBUTING.md)、[使用与支持](SUPPORT.md)、[安全报告](SECURITY.md)和[社区规范](CODE_OF_CONDUCT.md)。

本项目采用 [MIT License](LICENSE)，署名为 `Copyright (c) 2026 zlxmygit`。独立 Skill 包附带同一许可证。用户的私有材料不属于本仓库交付物。
