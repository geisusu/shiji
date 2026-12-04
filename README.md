# 《史记》· 蒸馏通鉴

**shiji — 把三端聊天记录蒸馏成人物档案**

把你在抖音 / QQ / 微信里的聊天记录，在本地整理成两份产物：一份带逐字证据的人物档案 `persona.md`（供 AI 了解或模仿这个人），
一份由代码全量实算的统计报表 `stats.md`。蒸别人是列传，蒸自己是本纪——而且自己蒸得最细（见「成果展示」）。

> 太史公曰：三端合一，自他皆可成传。
> 本纪记己，列传记人，表对齐身份，书记管线。
>
> —— 署名：司马光（戏拟：《史记》是司马迁的、《资治通鉴》是司马光的；此仓两书合一，署名从通鉴）

全流程可复现：**获取 → 对齐 → 提纯 → 统计 → 分层分块 → LLM 蒸馏 → 合成 → 评估**。
做法是把三端的本地聊天数据库统一成一种中间格式，对同一个人跨平台对齐，先用代码算出统计指纹，
再用分层抽样把大语料切成小块交给 LLM 逐块提炼——每条特征必须带逐字原话证据。

> ⚠️ **隐私警告**：本仓只有方法与脱敏模板，**不含真实记录、人名、账号 ID 或密钥**。
> 聊天记录是高度敏感的个人数据。只处理你自己合法持有的数据；公开任何蒸馏产物前，先取得对话另一方的同意，并再次做脱敏审计（见 `docs/12-privacy-and-ethics.md` 与 `PRIVACY_AUDIT.md`）。

> ⚠️ **法律与平台条款风险（自担）**：本项目只适用于**处理你本人作为一方当事人的聊天存档**，
> 做法是**在本地打开自己设备上的数据库**。即便数据是你自己的，这类读取在某些司法辖区可能有法律风险，
> 也可能违反平台用户协议（ToS），后果由使用者自行承担。本地打开类脚本放在 `src/acquisition/`，
> 与主管线解耦、**默认不自动执行**，文件头有显著风险标注；详见 `docs/12-privacy-and-ethics.md`。

## 能做什么

- 三端抽取：抖音 SQLCipher 本地库、QQ NTQQ 本地库、微信导出 CSV，统一为 `(ts, platform, who, category, text)` 行。
- 扩端路线：借 immortal-skill 的 12+ 平台清单补覆盖——Telegram / Email / X / Discord 为第一档（有真实数据），
  WhatsApp / Facebook / Instagram 归档为第二档，飞书 / 钉钉走官方 API 同列第二档（职业语境来源），Slack / iMessage 只登记接口不建提取器；
  统一格式与后段管线不动，映射未实测不登记，见 `docs/15-multi-platform.md`。schema 的 `plat` 枚举已扩容。
- 跨平台认人对齐：备注+昵称+账号全字段比对，辅以条数与时间跨度佐证，人工「待答表」兜底，疑似项清零才开蒸。
- 提纯：粘贴长文过滤、AI 生成文本剔除、系统消息/第三方行剔除、三端消息类型映射到统一分类。
- 统计层（代码实算，不经 LLM）：长度分布、标点、无标点率、语气词、高频词、轮次、回复延迟、深夜占比、发起率。
- 分层分块蒸馏：按 2 小时间隔切 episode，再按 时代（早/中/近）× 场景（情绪冲突/深夜/决策求助/日常）分层抽样，60 条/窗。
- 三级合成：块提炼 → 组内合并 → 全量合成；输出带「硬约束」（轮条数 p90、单条长度、无标点率），防止生成时「一口气连发长串」这类最常见的失真。
- 本人蒸馏扩展：Core（跨关系不变的基底）+ Facets（对不同人的行为切面）+ 编年史 + 全类型清点，见 `docs/09-persona-output.md`。
- 数字人回复：档案 + 运行时（认人 → 装配对应 Facet → 检索共同记忆 → 生成 → 代码级保真自检 → 按真实延迟节奏发送），
  默认只出草稿、盲测达标才升半自动，承诺/花钱类话题永不代回，见 `docs/14-digital-reply.md`。
- 评估：蒸馏前留出 holdout，蒸馏后做盲测续写评分与统计距离对照，见 `docs/10-evaluation.md`。

## 成果展示

**本纪样例（本人蒸馏成果的虚构化公开版）**：数据主人的本人蒸馏全套——`persona_core / facets / stats / timeline / blindtest`——
经隐私处理（他人全部代号化、健康与身份信息删除、986 个真实标识模式审计 0 命中）后公开展示；
其中总纲与编年史另经**虚构化处理**（引文改写、时间偏移、事件泛化），只保留结构与风格特征、不对应真实经历细节。
在 [`examples/showcase/`](examples/showcase/) 里逐份可读，处理方法见其中的 `REDACTION.md`。
这是全仓最厚的一份产出，也是下面「本纪最厚」一节的实物。

产出结构长这样（摘自 `examples/persona.example.md`，**全部虚构**，仅示结构）：

```markdown
## 说话风格
- [说话风格] 单条短、多分条。证据：「来了」（05-01）
- [口头禅语气] 常用语气词收尾。证据：「行吧」（05-01）

## 硬约束（生成时必须遵守）
- 每轮发言条数：常态 2 条左右，上限 4 条（真实轮次条数 p90），禁止一口气连发长串。
- 无标点率 90%：按此比例省略句末标点。
```

统计层长这样（`stats.md` 一行，数字虚构）：

```text
| 微信 | 18,000 | 9,000 / 54,000 | 6.0 | 0.90 | 0.12 | 4,800 / 30,000 | 6.2 | 0.88 |
（列：平台 | 总条数 | 对方文字条/字 | 对方均长 | 对方无标点率 | 对方深夜占比 | 本人文字条/字 | 本人均长 | 本人无标点率）
```

### 本纪最厚：蒸自己，蒸得极细

这套方法用在数据主人本人身上时，样本是其在**所有关系**中的发言，产出也是全仓最厚的一份——把自己完全数字化，大致是一张「数字生命卡」：

- **梗与口头禅谱系**：自己的梗、语气词、口头禅哪年出现、哪年消失，全有统计与原话可查；
- **时间维度**：作息节律、深夜占比、逐年变化连成一条曲线，看得见自己这些年是怎么过的；
- **关系切面（Facets）**：对每个人的不同面孔分别成档——谁找谁多、谁回得快、深夜长聊的对象是谁；
- **盲区发现**：数据会挖出自己都没注意到的习惯（示例：某人实算后才发现自己九成消息不带句号、且凌晨 1–3 点的发言量是白天的两倍——数字为示例口径）；
- **AI 评分与建议**：盲测不只给画像，还打分并指出最不像的地方，给针对性修正建议。

### 实测规模（仅聚合量级，无个人数据）

| 指标 | 量级 |
|---|---|
| 三平台消息总量 | 约 176 万条 |
| 对齐后联系人总数 | 506 人 |
| 完成蒸馏档案 | 37 人（门槛：身份已定且合计 ≥ 5,000 条） |
| 单人最高合计 | 约 16.9 万条 |
| 本人发送占比 | 约 32% |
| 本人档案（本纪） | 1 份：Core + Facets + 编年史 + 盲测 |
| 单人 LLM 调用量级 | 数十次（块数公式见 `docs/07-chunking.md`） |

### 细在哪：不止一年，是本机全量

通用蒸馏（访谈整理、平台导出、官方归档）有三道天花板，本仓逐条越过：

- **时间不止一年**：平台的接口与导出工具通常只给近一年记录（本次实测：某平台网页版导出
  只给最近约一年，老会话在同一切点齐断）。本仓不走服务器——**直接读本机数据库**：
  服务器不再保留的、App 界面里翻不到的，只要本机库里还在，就能读出来。
  三端合并后的实际跨度是数年量级，而不是导出窗口的一年。
- **粒度到单条消息**：访谈/笔记式蒸馏的粒度是「一篇笔记、一次对话」；
  本仓的粒度是单条消息——时间戳、回复延迟、分条条数、标点与无标点率，
  全部由代码逐条实算，不经 LLM 转述，摘要会删掉的声音细节正是这里的主数据。
- **同一个人跨平台是一个人**：三端身份对齐（506 人）后再蒸，
  同一个人在不同平台的切面互相对照；单平台、单人自述式的蒸馏没有这一层。
- **每条结论可回溯**：特征挂逐字原话证据、AI 推断与原话分级存放，
  不是「AI 觉得你像这样」的一份印象摘要。

一句话：**别人蒸的是你愿意交出去的那部分，本仓蒸的是本机留下的全部。**

### 保真度，如实标注

盲测口径：留出真实上下文（holdout），让模型以目标人物身份续写，与真实回复并排按四维各 5 分打分（见 `docs/10`）。
实测分数不高：**本人盲测 2.3/5，首位联系人样板份 2.8/5**。
结论如实写：档案本身可用，但拿 persona 直接生成回复仍不够像，必须再叠上文的硬约束——
这正是本仓把证据与硬约束做成硬门槛、而不只给一份摘要的原因。

实测教训：**摘要能记事实，记不住声音**——语气词、标点、分条、连发节奏才是声音，普通摘要恰好会删掉。
所以统计层与证据层做在 LLM 之前、之外，见 `docs/06-statistics.md`、`docs/08-distillation.md`。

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

## 可用的模型（接入与选型）

管线走 **OpenAI 兼容接口**：填 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 三个值即可接入——
Qwen（百炼）、DeepSeek、豆包（火山方舟）、StepFun step-5、MiniMax、Kimi、GLM、Gemini、GPT、Claude 等都可。
`src/` 是普通 Python，照 `docs/` 一步步手动跑也完全可以；想让 AI agent 代跑时，根目录 `SKILL.md`
适用于任何支持 Agent Skills 格式的 agent。

按环节的实测分工（本次 37 人蒸馏 + 本人档案的实际用法，供选型参考）：

| 环节 | 首选 | 次选 / 说明 |
|---|---|---|
| 蒸馏主力（块提炼 / 合并 / 合成） | Qwen Plus（量大、价低、中文好） | DeepSeek Flash、豆包 |
| 规划与难题（方案设计、冲突合并） | DeepSeek Pro | — |
| 二审 / 挑错（独立复核、找茬） | StepFun step-5 | — |
| 代码改造（改管线、写脚本） | MiniMax M4（长上下文、切小步派活） | — |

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
- `docs/` — 15 篇方法文档：获取三端、对齐、提纯、统计、分块、蒸馏、产出、评估、关系网、隐私伦理、知识库落点、数字人回复、扩端
- `schema/` — 契约层：统一消息格式（JSON Schema）、微信 CSV 字段契约、三端 `type_mapping.yaml`
- `src/` — 通用版代码：`pipeline.py`、`build_specs.py`、`incr.py`；`src/acquisition/` 是可选独立的本地打开脚本（默认不执行）
- `tests/` — 虚构带答案数据集 + smoke test：`python tests/smoke_test.py`
- `scripts/redact_check.sh` — 发布前脱敏门禁：模式表从仓外路径读，**grep 0 命中才许 push**
- `examples/` — 虚构示例：`specs.example.json`、`persona.example.md`
- `PRIVACY_AUDIT.md` — 发布前脱敏审计的方法与本仓审计结果

## 姊妹项目 · 合璧

- [muse-phone-control](https://github.com/geisusu/muse-phone-control)：让 Muse 接管手机——
  手与眼，经 adb / Intent / 视觉层操控手机、平板、电脑三端设备。
- 本仓《史记》· 蒸馏通鉴：把手机里的聊天变成数字生命——脑与记忆，三端记录蒸馏成本纪与列传。

一个负责够得着，一个负责记得住；合起来，是「能操作、能理解、能记住你」的个人 agent 全套——**数字生命的雏形**。

## 参考与致谢

关键出处：

- **抖音本地库口令公式**：[chinleez/aweme_db_decrypt](https://github.com/chinleez/aweme_db_decrypt)——
  一个给**抖音极速版**写的小工具（2★），其公开源码 `cipher.rs` 给出的 UID 派生公式，
  实测**跨 App 打开了主 App 的全量本地库**，是整条抖音线的突破口。完整来历见 `docs/01` 开头的「公式的来历」。
- **蒸馏方法本体（本仓蒸馏法的主要来源）**：[persona-forge（zmairc/dsh-plugin）](https://github.com/zmairc/dsh-plugin)——
  本仓的蒸馏方式就是在 GitHub 调研后选定它的管线设计作骨架的：**确定性风格统计（代码实算）+ 60 条/块 LLM 逐块提炼 +
  每条特征挂逐字原话证据 + 跨时段采样防风格漂移 + 留 holdout 做保真评估**。本仓在此之上做了三端适配
  （时代×场景分层抽样、粘贴长文过滤、AI 文本剔除、硬约束自动生成），方法对照与取舍见 `docs/08` 的「方法来源」。
- **评估与模板**：[Mirrai](https://github.com/Ch1rpys/Mirrai)（保真度量：留出原话对打、n-gram 与长度分布距离）、
  [Distilly](https://github.com/titanwings/distilly) / [ex-skill](https://github.com/therealXiaomanChu/ex-skill) /
  [yourself-skill](https://github.com/notdog1998/yourself-skill)（分层 persona 文档模板与 Correction 层）。
- **产出落点（知识库骨架）**：[distill-myself](https://github.com/hogolic/distill-myself)——
  PARA +「我自己」单独成轴 + 两份规则文档让 AI 长期维护的第二大脑方案；
  本仓借它作蒸馏成品的存储与维护骨架（它管往后记，本仓管往回挖），映射与取舍见 `docs/13`。
  同类框架 [immortal-skill](https://github.com/agenmod/immortal-skill)（多平台导出式蒸馏 + 授权/防蒸馏）
  只作对照：其平台导出路线的时间与粒度上限，正是本仓本机直读要越过的，见上文「细在哪」。
- **分析与教训**：[ChatLab](https://github.com/hellodigua/ChatLab)（大体量聊天分析与统一格式）、
  [WeClone](https://github.com/xming521/WeClone) 与 Weport 的方法总结（「摘要存不住声音」这一关键教训：
  语气活在语气词、标点、断句与连发习惯里，恰是摘要会删掉的——本仓「统计先行、证据逐字」正源于此）。

## License

MIT
