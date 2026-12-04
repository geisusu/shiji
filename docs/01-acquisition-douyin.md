# 01 · 获取：抖音本地库

## 数据在哪

抖音 App 的私信数据在本机（Android）应用数据目录的 IM 数据库中，是一个 SQLCipher 加密的 SQLite 库。
这是**你自己设备上的数据库**；下面的做法只是在本地打开自己有权访问的存档，法律与平台条款风险见 `docs/12`。
把库文件复制到电脑上离线处理，全程只读打开。

> ⚠️ **WAL 三件套必须一起复制**：数据库文件和同名的 `-wal`、`-shm` 文件是一个整体。
> 只复制主文件会丢失尚未合并回主库的最新消息（实测中这正是「记录缺了一截」的常见原因）。
> 复制时三个文件一起拷，处理时也放在同一目录，不要改名、不要删 `-wal`/`-shm`。

## 在本地打开：SQLCipher v3 参数 + 公开的口令构造公式

该库使用 SQLCipher v3 参数。口令构造方式来自公开项目 `chinleez/aweme_db_decrypt` 的公式：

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
