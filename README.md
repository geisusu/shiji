# 《史记》· 蒸馏通鉴

**shiji — 蒸馏通鉴**

> 太史公曰：三端合一，自他皆可成传。
> 本纪者，己也；列传者，人也；表者，506 人之对齐；书者，管线之制度。
>
> —— 署名：司马光（史记本是司马迁的，通鉴本是司马光的；此仓两书合一，署名从通鉴）

从三平台聊天记录蒸馏人物档案的可复现管线：**获取 → 对齐 → 提纯 → 统计 → 分层分块 → LLM 蒸馏 → 合成 → 评估**。

把抖音 / QQ / 微信三端的本地聊天数据库，统一成一种中间格式，对同一个人跨平台对齐，
先用代码算出确定性统计指纹，再用分层抽样把大语料切成小块交给 LLM 逐块提炼（每条特征必须带逐字原话证据），
最后合成为一份可直接用来 brief AI 的 `persona.md` + 一份全量实算的 `stats.md`。

> ⚠️ **隐私警告**：本仓只含方法与脱敏模板代码，**不含任何真实聊天记录、真实人名、账号 ID 或密钥**。
> 聊天记录是高度敏感的个人数据。只处理你自己合法持有的数据；公开任何蒸馏产物前，先取得对话另一方的同意，并再次做脱敏审计（见 `docs/12-privacy-and-ethics.md` 与 `PRIVACY_AUDIT.md`）。

> ⚠️ **法律与平台条款风险（自担）**：本项目只适用于**处理你本人作为一方当事人的聊天存档**，
> 做法是**在本地打开自己设备上的数据库**。即便数据是你自己的，这类读取在某些司法辖区可能有法律风险，
> 也可能违反平台用户协议（ToS），后果由使用者自行承担。本地打开类脚本放在 `src/acquisition/`，
> 与主管线解耦、**默认不自动执行**，文件头有显著风险标注；详见 `docs/12-privacy-and-ethics.md`。

## 能做什么

- 三端抽取：抖音 SQLCipher 本地库、QQ NTQQ 本地库、微信导出 CSV，统一为 `(ts, platform, who, category, text)` 行。
- 跨平台认人对齐：备注+昵称+账号全字段比对，辅以条数与时间跨度佐证，人工「待答表」兜底，疑似项清零才开蒸。
- 提纯：粘贴长文过滤、AI 生成文本剔除、系统消息/第三方行剔除、三端消息类型映射到统一分类。
- 统计层（代码实算，不经 LLM）：长度分布、标点、无标点率、语气词、高频词、轮次、回复延迟、深夜占比、发起率。
- 分层分块蒸馏：按 2 小时间隔切 episode，再按 时代（早/中/近）× 场景（情绪冲突/深夜/决策求助/日常）分层抽样，60 条/窗。
- 三级合成：块提炼 → 组内合并 → 全量合成；输出带「硬约束」（轮条数 p90、单条长度、无标点率），防止生成时「一口气连发长串」这类最常见的失真。
- 本人蒸馏扩展：Core（跨关系不变的底盘）+ Facets（对不同人的切面）+ 编年史 + 全类型清点，见 `docs/09-persona-output.md`。
- 评估：蒸馏前留出 holdout，蒸馏后做盲测续写评分与统计距离对照，见 `docs/10-evaluation.md`。

## 规模实测（仅聚合量级，无个人数据）

| 指标 | 量级 |
|---|---|
| 三平台消息总量 | 约 176 万条 |
| 对齐后联系人总数 | 506 人 |
| 完成蒸馏档案 | 37 人（门槛：身份已定且合计 ≥ 5,000 条） |
| 单人最高合计 | 约 16.9 万条 |
| 本人发送占比 | 约 32% |
| 单人 LLM 调用量级 | 数十次（块数公式见 `docs/07-chunking.md`） |

方法教训（来自同类开源项目调研与本次实测）：**摘要适合记事实，不适合记声音**——声音活在语气词、标点、分条和连发结构里，
恰好是普通摘要会删掉的东西。所以本管线把统计层与证据层做在 LLM 之前、之外，见 `docs/06-statistics.md`、`docs/08-distillation.md`。

## 管线图

```text
（可选、独立、默认不执行）src/acquisition/ 本地打开脚本 —— 只处理自己设备上的存档，风险自担
        |
[抖音本地库] [QQ NTQQ 本地库] [微信导出 CSV]
        \                |                /
         +---- extractors（类型映射/分类）----+
                         |
              contacts_master（人工对齐总表）
                         |
              提纯（粘贴/AI/系统/第三方剔除）
                         |
              +----------+-----------+
              |                      |
        统计层（代码实算）      分层分块（时代×场景）
              |                      |
              |               块提炼（LLM，逐字证据）
              |                      |
              |               组内合并（LLM，去重）
              +----------+-----------+
                         |
                    合成 persona.md
                    + 硬约束（由统计生成）
                         |
                    holdout 盲测评估
```

## 快速开始

```bash
git clone https://github.com/geisusu/shiji.git
cd shiji
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.json config.json   # 填你自己的本地路径（config.json 已被 .gitignore 忽略）
cp examples/specs.example.json specs.json
export LLM_API_KEY="your-key"         # 任何 OpenAI 兼容接口
export LLM_BASE_URL="https://your-provider.example/v1"
export LLM_MODEL="your-model"
python src/build_specs.py --master contacts_master.csv --out specs.json
python tests/smoke_test.py            # 先用虚构集验证管线基本逻辑
python src/pipeline.py --name "Example Person A"
# 增量补跑（新增一个平台的会话时）：
python src/incr.py --name "Example Person A" --supp-wechat conv_example_001
```

输出落在 `personas/<name>/`：`persona.md`、`stats.md`、`work/`（中间产物，可断点续跑）。

## 目录

- `SKILL.md` — 给 AI 助手（Muse 等）的薄入口：照此可复现全流程
- `docs/` — 12 篇方法文档：获取三端、对齐、提纯、统计、分块、蒸馏、产出、评估、关系网、隐私伦理
- `schema/` — 契约层：统一消息格式（JSON Schema）、微信 CSV 字段契约、三端 `type_mapping.yaml`
- `src/` — 通用版代码：`pipeline.py`、`build_specs.py`、`incr.py`；`src/acquisition/` 是可选独立的本地打开脚本（默认不执行）
- `tests/` — 虚构带答案数据集 + smoke test：`python tests/smoke_test.py`
- `scripts/redact_check.sh` — 发布前脱敏门禁：模式表从仓外路径读，**grep 0 命中才许 push**
- `examples/` — 虚构示例：`specs.example.json`、`persona.example.md`
- `PRIVACY_AUDIT.md` — 发布前脱敏审计的方法与本仓审计结果

## 参考与致谢

本管线站在几个公开工作的肩膀上，关键出处：

- **抖音本地库口令公式**：[chinleez/aweme_db_decrypt](https://github.com/chinleez/aweme_db_decrypt)——
  一个给**抖音极速版**写的小工具（2★），其公开源码 `cipher.rs` 给出的 UID 派生公式，
  实测**跨 App 打开了主 App 的全量本地库**，是整条抖音线的突破口。完整来历见 `docs/01` 开头的「公式的来历」。
- **蒸馏方法调研**：persona-forge（分块蒸馏+holdout 评估）、Mirrai（保真度量）、Distilly / ex-skill / yourself-skill（分层 persona 文档模板）、
  ChatLab（大体量聊天分析与统一格式）、WeClone 与 Weport 的方法总结（「摘要存不住声音」这一关键教训）。
  本仓的分层分块、逐字证据、统计先行、holdout 盲测等设计均受其启发，细节与取舍见 `docs/07`–`docs/10` 与 `REVIEW.md`。

## License

MIT
