#!/usr/bin/env python3
"""Decrypt Android NTQQ SQLCipher db (nt_msg.db / profile_info.db).

Recipe (verified against an NTQQ nt_msg.db (page 1)):
  body = file[1024:]  (1024-byte plaintext QQ_NT header)
  rand = header[QQ_NT DB offset +14 : +22]  (8 printable chars)
  passphrase = md5(md5(uid) + rand) as ASCII hex string (32 chars)
  page_key = PBKDF2-HMAC-SHA512(passphrase_ascii, salt16, 4000, 32)
  page layout 4096, reserve 48: ct = page[..4048] (page1: page[16:4048]),
  iv = page[4048:4064]; plaintext page = dec(ct) + 48 zero bytes,
  page1 first 16 bytes replaced by 'SQLite format 3\\0'.
WAL: frames decrypted with same key and overlaid per shm mxFrame.
"""
import hashlib, struct, sys, os
from Crypto.Cipher import AES

PAGE = 4096
USABLE = 4048

def derive_key(head1024: bytes, uid: str) -> bytes:
    i = head1024.find(b"QQ_NT DB")
    assert i >= 0, "QQ_NT DB marker not found"
    rand = head1024[i + 14:i + 22].decode()
    uid_hash = hashlib.md5(uid.encode()).hexdigest()
    passphrase = hashlib.md5((uid_hash + rand).encode()).hexdigest().encode()
    return passphrase

def decrypt_page(enckey: bytes, slot: bytes, first: bool) -> bytes:
    iv = slot[4048:4064]
    ct = slot[16:4048] if first else slot[0:4048]
    dec = AES.new(enckey, AES.MODE_CBC, iv).decrypt(ct)
    if first:
        return b"SQLite format 3\x00" + dec + b"\x00" * 48
    return dec + b"\x00" * 48

def decrypt_db(src: str, dst: str, uid: str):
    raw = open(src, "rb").read()
    head, body = raw[:1024], raw[1024:]
    passphrase = derive_key(head, uid)
    npages = len(body) // PAGE
    assert len(body) % PAGE == 0, f"body not multiple of page: {len(body)}"
    salt = body[0:16]
    enckey = hashlib.pbkdf2_hmac("sha512", passphrase, salt, 4000, 32)
    out = bytearray()
    for p in range(npages):
        slot = body[p * PAGE:(p + 1) * PAGE]
        out += decrypt_page(enckey, slot, p == 0)
    open(dst, "wb").write(out)
    print(f"{src}: decrypted {npages} pages -> {dst}")
    return enckey, npages

def overlay_wal(dbpath: str, walpath: str, shmpath: str, enckey: bytes):
    wal = open(walpath, "rb").read()
    if len(wal) < 32:
        print("wal too small, skip"); return
    magic, fmt, pgsz = struct.unpack(">III", wal[0:12])
    wsalt = wal[16:24]
    nframes = (len(wal) - 32) // (24 + PAGE)
    mx = nframes
    if shmpath and os.path.exists(shmpath):
        shm = open(shmpath, "rb").read(48)
        # wal-index header, little-endian native layout
        iversion, _unused, _ichange = struct.unpack("<III", shm[0:12])
        szpage = struct.unpack("<H", shm[14:16])[0]
        mxframe, npage = struct.unpack("<II", shm[16:24])
        shmsalt = shm[32:40]
        print(f"shm: version={iversion} szPage={szpage} mxFrame={mxframe} nPage={npage} salt_match={shmsalt == wsalt}")
        if 0 < mxframe <= nframes:
            mx = mxframe
    print(f"wal: magic={magic:#x} frames_in_file={nframes} applying={mx}")
    f = open(dbpath, "r+b")
    for fr in range(mx):
        off = 32 + fr * (24 + PAGE)
        fh = wal[off:off + 24]
        pageno, _commit = struct.unpack(">II", fh[0:8])
        fsalt = fh[8:16]
        slot = wal[off + 24:off + 24 + PAGE]
        if fsalt != wsalt:
            print(f"  frame {fr}: salt mismatch, stopping")
            break
        plain = decrypt_page(enckey, slot, pageno == 1)
        f.seek((pageno - 1) * PAGE)
        f.write(plain)
    f.close()
    print("wal overlay done")

if __name__ == "__main__":
    uid = sys.argv[1]
    src = sys.argv[2]
    dst = sys.argv[3]
    enckey, _ = decrypt_db(src, dst, uid)
    wal = src + "-wal"
    shm = src + "-shm"
    if os.path.exists(wal) and os.path.getsize(wal) > 0:
        overlay_wal(dst, wal, shm, enckey)
