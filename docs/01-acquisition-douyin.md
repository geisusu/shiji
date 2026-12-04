# 01 · 获取：抖音本地库

## 数据在哪

抖音 App 的私信数据在本机（Android）应用数据目录的 IM 数据库中，是一个 SQLCipher 加密的 SQLite 库。
把库文件（含 `-wal`/`-shm` 若有）复制到电脑上离线处理，全程只读打开。

## 解密：SQLCipher v3 + 公开公式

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
cur.execute("SELECT count(*) FROM msg")  # 能返回数字即解密成功
```

## 表结构要点

- `msg` 表：`conversation_id, sender, type, sub_type, content, ext, created_time`（毫秒时间戳）。
- 单聊 `conversation_id` 形如 `0:1:<uidA>:<uidB>`，可据此解析对方 uid。
- `content` 对文字/语音等类型是 JSON，文字在 `text` 字段。
- 先做一次全表类型普查（census）：按 `type` 分组计数 + 每类抽一条看结构，再写分类映射，不要凭猜测。

## 注意

- 服务端只保留有限历史时，本地库才是全量来源；先核对本地库的时间跨度与条数，再谈蒸馏。
- 语音消息的音频本体通常不在库里（只有元数据），内容层不可恢复时只做行为层统计（条数/时长/时段），并在报告中写明。
- 图片同理：未单独下载过的只计数。
