# 01 · 获取：抖音本地库

## 数据在哪

抖音 App 的私信数据在本机（Android）应用数据目录的 IM 数据库中，是一个 SQLCipher 加密的 SQLite 库。
这是**你自己设备上的数据库**；下面的做法只是在本地打开自己有权访问的存档，法律与平台条款风险见 `docs/12`。
把库文件复制到电脑上离线处理，全程只读打开。

> ⚠️ **WAL 三件套必须一起复制**：数据库文件和同名的 `-wal`、`-shm` 文件是一个整体。
> 只复制主文件会丢失尚未合并回主库的最新消息（实测中这正是「记录缺了一截」的常见原因）。
> 复制时三个文件一起拷，处理时也放在同一目录，不要改名、不要删 `-wal`/`-shm`。

## 在本地打开：SQLCipher v3 参数 + 公开的口令构造公式

该库使用 SQLCipher v3 参数。口令构造方式来自公开项目 [chinleez/aweme_db_decrypt](https://github.com/chinleez/aweme_db_decrypt) 的公式：

> ### 这条公式的来历（关键出处，复现者必读）
>
> 这个小项目（写此文档时 2★）原本是给**抖音极速版**（`com.ss.android.ugc.aweme.lite`）写的 IM 库打开工具，
> 公式实读自其公开源码 `cipher.rs`。本管线的实测经历值得原样记录，因为它决定了这条路为什么走得通：
>
> 1. 起初卡死：主 App（`com.ss.android.ugc.aweme`）的本地库是加密的、没有口令。
>    静态找密钥试了上千个候选 × 多组参数组合全灭，一度判定「密钥是随机的、此路不通」，
>    备选只剩运行时 hook 取密钥这类重路线。
> 2. 转机来自一次全网调研：GitHub 上同类导出工具清一色是网页 IM 接口路线（受服务端历史窗口限制），
>    只有这一个极速版小项目给出了 **UID 派生口令公式**，当时无任何第三方实测佐证。
> 3. 反转：拿这条「极速版公式」去试**主 App** 的库——先在一个小业务库上第一发打开，
>    随后 1 GB 量级的主库同公式一次打开（五十多万条、时间跨度三年多，远超服务端窗口）。
>    也就是说，**极速版与主 App 共用同一套 WCDB / SQLCipher v3 口令派生方式**，公式跨 App 通用。
> 4. 两个常见误解先排除：手机上**不需要装极速版**（实测设备上根本没有极速版）；
>    极速版也**不能**导入/绑定主 App 的记录——它登同号也只能从服务器同步有限历史。
>    公式解开的是主 App 自己躺在本地的那个库，与极速版 App 本身无关。
>
> 教训：候选全灭不等于密钥随机，可能只是**确切拼法不在候选集里**；冷门小项目的公开源码值得认真读完再下结论。

```text
key = "byte" + <uid> + "imwcdb" + <uid> + "dance"     # <uid> 换成你自己的账号 uid
PRAGMA cipher_page_size = 4096
PRAGMA kdf_iter = 64000
PRAGMA cipher_use_hmac = 1
PRAGMA cipher_hmac_algorithm = HMAC_SHA1
PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1
```

```python
import sqlcipher3
con = sqlcipher3.connect("file:im.db?mode=ro", uri=True)
cur = con.cursor()
cur.execute("PRAGMA key = 'byte<uid>imwcdb<uid>dance'")
for p in ["PRAGMA cipher_page_size = 4096", "PRAGMA kdf_iter = 64000",
          "PRAGMA cipher_use_hmac = 1", "PRAGMA cipher_hmac_algorithm = HMAC_SHA1",
          "PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1"]:
    cur.execute(p)
cur.execute("SELECT count(*) FROM msg")  # 能返回数字即打开成功
```

工程约束同 docs/02：口令只由本人 uid 按公开公式在本地构造，仓内不存真实值；
只读打开（`mode=ro`）、不联网、不批量扫描；参数不匹配就失败，不许循环猜测参数组合。

## 已测版本 → 参数映射

只写实测过的；没测过的不猜。

| 平台/组件 | 已测环境 | 参数组 | 状态 |
|---|---|---|---|
| 抖音 IM 本地库 | 2026-12 实测环境（源材料未记录 App 具体版本号，不在此编造） | SQLCipher v3：page_size 4096、kdf_iter 64000、HMAC-SHA1、PBKDF2_HMAC_SHA1，口令按上文公开公式构造 | ✅ 实测可打开 |
| 其他版本 / 其他参数组 | — | — | 未测；参数对不上时只会打开失败，不要盲猜参数组合 |

## 表结构要点

- `msg` 表：`conversation_id, sender, type, sub_type, content, ext, created_time`（毫秒时间戳）。
- 单聊 `conversation_id` 形如 `0:1:<uidA>:<uidB>`，可据此解析对方 uid。
- `content` 对文字/语音等类型是 JSON，文字在 `text` 字段。
- 先做一次全表类型普查（census）：按 `type` 分组计数 + 每类抽一条看结构，再写分类映射，不要凭猜测。

## 注意

- 服务端只保留有限历史时，本地库才是全量来源；先核对本地库的时间跨度与条数，再谈蒸馏。
- 语音消息的音频本体通常不在库里（只有元数据），内容层不可恢复时只做行为层统计（条数/时长/时段），并在报告中写明。
- 图片同理：未单独下载过的只计数。
