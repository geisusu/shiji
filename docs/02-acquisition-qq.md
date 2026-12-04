# 02 · 获取：QQ（NTQQ）本地库

## 数据在哪

新版 QQ（NTQQ）的本地消息库 `nt_msg.db` 与资料库 `profile_info.db` 在应用数据目录中，
文件带一个 1024 字节的明文头（内含 `QQ_NT DB` 标记），其后是 SQLCipher 风格的分页加密正文。

## 解密配方（`src/qq_decrypt.py` 已实现）

```text
body        = file[1024:]
rand        = header[ offset("QQ_NT DB") + 14 : +22 ]        # 8 个可打印字符
passphrase  = md5_hex( md5_hex(uid) + rand )                  # 32 字符 ASCII
page_key    = PBKDF2-HMAC-SHA512(passphrase, salt16, 4000 次, 32 字节)
page layout = 4096 字节/页, reserve 48: 密文 = page[..4048]（第 1 页从 16 开始）, IV = page[4048:4064]
明文页      = AES-256-CBC 解密(密文) + 48 个零字节；第 1 页前 16 字节换回 "SQLite format 3\0"
```

WAL 处理：若存在 `-wal` 文件，按 `-shm` 索引头里的 `mxFrame` 决定有效帧数，
逐帧用同一 key 解密后按页号覆盖回主库副本（盐值不一致即停）。全程在副本上操作，不动原文件。

```bash
python src/qq_decrypt.py <your_uid> nt_msg.db nt_msg_plain.db
```

## 表结构要点（字段以数字编号命名）

- 私聊消息表：发送者、对方标识、时间戳（秒，过滤掉异常小的脏值）、消息元素 blob。
- 消息元素是 protobuf 风格的变长编码：需手写 varint/field 解析，按元素类型取文字或判类别
  （文字/图片/文件/语音/视频/表情等），解析器见 `src/pipeline.py` 的 `qq_parse_elements`。
- 资料表提供每个联系人的 备注 / 昵称 / 账号，是跨平台对齐的关键字段（见 `docs/04`）。
- 群聊与私聊分表处理；群聊里要区分本人、目标人物与第三方发言者。

## 名单生成

先从资料表 + 消息表聚合出一份 roster（每人：备注、昵称、条数、时间跨度），作为对齐输入，不要直接在原始库上做对齐判断。
