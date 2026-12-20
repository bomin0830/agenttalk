"""Web Push 보내기(표준 라이브러리만: cryptography·pywebpush 없이).
VAPID(RFC 8292, ES256 JWT) + 내용 암호화(RFC 8291, aes128gcm). P-256 타원곡선·AES-128-GCM 을 직접 계산한다(글 한 개 크기라 느려도 됨).
키: state/vapid.json(권한 600, git 제외) — 처음 부를 때 만든다. 구독: state/push-subs.json.
"""
import base64, hashlib, hmac, json, os, secrets, struct, sys, threading, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
VAPID_FILE = os.path.join(HERE, "state", "vapid.json")
SUBS_FILE = os.path.join(HERE, "state", "push-subs.json")
VAPID_SUB = "mailto:agenttalk@example.com"  # 푸시 서비스에 남는 연락처 칸(실제 주소 쓰지 않음)
_lock = threading.Lock()
MAX_SUBS = 20

# ---- P-256 -------------------------------------------------------------------------------
P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
A = P - 3
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
     0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    (x1, y1), (x2, y2) = p1, p2
    if x1 == x2:
        if (y1 + y2) % P == 0:
            return None
        l = (3 * x1 * x1 + A) * pow(2 * y1, -1, P) % P
    else:
        l = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (l * l - x1 - x2) % P
    return x3, (l * (x1 - x3) - y1) % P


def _mul(k, pt):
    r = None
    while k:
        if k & 1:
            r = _add(r, pt)
        pt = _add(pt, pt)
        k >>= 1
    return r


def _enc_pt(pt):
    return b"\x04" + pt[0].to_bytes(32, "big") + pt[1].to_bytes(32, "big")


def _dec_pt(b):
    if len(b) != 65 or b[0] != 4:
        raise ValueError("bad point")
    x, y = int.from_bytes(b[1:33], "big"), int.from_bytes(b[33:], "big")
    if not (0 <= x < P and 0 <= y < P) or (y * y - (x * x * x + A * x + B)) % P:
        raise ValueError("point not on curve")
    return x, y


def _keypair():
    d = secrets.randbelow(N - 1) + 1
    return d, _enc_pt(_mul(d, G))


def _sign(d, msg):
    """ES256: r||s 64바이트."""
    z = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    while True:
        k = secrets.randbelow(N - 1) + 1
        r = _mul(k, G)[0] % N
        s = pow(k, -1, N) * (z + r * d) % N
        if r and s:
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


# ---- AES-128-GCM ---------------------------------------------------------------------------
def _sbox():
    s, p, q = [0] * 256, 1, 1
    while True:
        p = p ^ ((p << 1) & 0xff) ^ (0x1b if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xff
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) & 0xff ^ ((q << 2) | (q >> 6)) & 0xff ^ ((q << 3) | (q >> 5)) & 0xff ^ ((q << 4) | (q >> 4)) & 0xff
        s[p] = (x ^ 0x63) & 0xff
        if p == 1:
            break
    s[0] = 0x63
    return s


SBOX = _sbox()
_xt = lambda a: ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else a << 1


def _expand(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rc = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rc
            rc = _xt(rc)
        w.append([a ^ b for a, b in zip(w[i - 4], t)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def _aes(rk, block):
    s = [a ^ b for a, b in zip(block, rk[0])]
    for r in range(1, 11):
        s = [SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]  # ShiftRows(열 우선 배치)
        if r != 10:
            m = []
            for c in range(4):
                a = s[c * 4:c * 4 + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                m += [a[i] ^ t ^ _xt(a[i] ^ a[(i + 1) % 4]) for i in range(4)]
            s = m
        s = [a ^ b for a, b in zip(s, rk[r])]
    return bytes(s)


def _gmul(x, y):
    z, v = 0, y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        v = (v >> 1) ^ (0xe1 << 120) if v & 1 else v >> 1
    return z


def aes128gcm_encrypt(key, nonce, pt):
    """AAD 없음. 암호문||태그(16)."""
    rk = _expand(key)
    h = int.from_bytes(_aes(rk, bytes(16)), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    out = bytearray()
    for i in range(0, len(pt), 16):
        ks = _aes(rk, nonce + struct.pack(">I", 2 + i // 16))
        out += bytes(a ^ b for a, b in zip(pt[i:i + 16], ks))
    g = 0
    padded = bytes(out) + bytes(-len(out) % 16)
    for i in range(0, len(padded), 16):
        g = _gmul(g ^ int.from_bytes(padded[i:i + 16], "big"), h)
    g = _gmul(g ^ (len(out) * 8), h)  # len(A)=0 || len(C)
    tag = bytes(a ^ b for a, b in zip(g.to_bytes(16, "big"), _aes(rk, j0)))
    return bytes(out) + tag


# ---- RFC 8291 -------------------------------------------------------------------------------
def _hkdf(salt, ikm, info, n):
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    return hmac.new(prk, info + b"\x01", hashlib.sha256).digest()[:n]


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def encrypt(payload, ua_pub_b64, auth_b64):
    ua_pub, auth = unb64u(ua_pub_b64), unb64u(auth_b64)
    d, as_pub = _keypair()
    shared = _mul(d, _dec_pt(ua_pub))[0].to_bytes(32, "big")
    ikm = _hkdf(auth, shared, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    salt = secrets.token_bytes(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    return salt + struct.pack(">I", 4096) + bytes([65]) + as_pub + aes128gcm_encrypt(cek, nonce, payload + b"\x02")


# ---- VAPID 키·구독 저장 ----------------------------------------------------------------------
def vapid():
    """{d: int, pub: b64url}. 없으면 만들어 600 으로 저장. 비밀값은 출력하지 않는다."""
    with _lock:
        if os.path.isfile(VAPID_FILE):
            with open(VAPID_FILE) as f:
                j = json.load(f)
            return {"d": int(j["d"], 16), "pub": j["pub"]}
        d, pub = _keypair()
        os.makedirs(os.path.dirname(VAPID_FILE), exist_ok=True)
        fd = os.open(VAPID_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"d": format(d, "064x"), "pub": b64u(pub)}, f)
        return {"d": d, "pub": b64u(pub)}


def public_key():
    return vapid()["pub"]


def _subs():
    try:
        with open(SUBS_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _write_subs(subs):
    tmp = SUBS_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(subs, f)
    os.replace(tmp, SUBS_FILE)


def add_sub(sub):
    """브라우저 PushSubscription.toJSON() 을 저장(같은 endpoint 는 덮어씀)."""
    if not isinstance(sub, dict) or not isinstance(sub.get("keys"), dict) or not isinstance(sub.get("endpoint"), str) \
            or not all(isinstance(sub["keys"].get(x), str) for x in ("p256dh", "auth")):
        raise ValueError("bad_sub")
    ep, keys = sub["endpoint"], sub["keys"]
    if urllib.parse.urlsplit(ep).scheme != "https" or len(ep) > 2000:
        raise ValueError("bad_endpoint")
    _dec_pt(unb64u(keys.get("p256dh") or ""))
    if len(unb64u(keys.get("auth") or "")) != 16:
        raise ValueError("bad_auth")
    with _lock:
        subs = [s for s in _subs() if s["endpoint"] != ep][-(MAX_SUBS - 1):]  # 많으면 오래된 구독부터 버림
        subs.append({"endpoint": ep, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}, "at": int(time.time())})
        _write_subs(subs)


def _drop(endpoints):
    with _lock:
        _write_subs([s for s in _subs() if s["endpoint"] not in endpoints])


def _jwt(aud, v):
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    body = b64u(json.dumps({"aud": aud, "exp": int(time.time()) + 12 * 3600, "sub": VAPID_SUB}).encode())
    msg = f"{head}.{body}".encode()
    return f"{head}.{body}.{b64u(_sign(v['d'], msg))}"


def send_one(sub, data, ttl=86400):
    """HTTP 상태 코드를 돌려준다(연결 실패는 0)."""
    v = vapid()
    u = urllib.parse.urlsplit(sub["endpoint"])
    body = encrypt(json.dumps(data, ensure_ascii=False).encode(), sub["keys"]["p256dh"], sub["keys"]["auth"])
    req = urllib.request.Request(sub["endpoint"], data=body, method="POST", headers={
        "Authorization": f"vapid t={_jwt(f'{u.scheme}://{u.netloc}', v)}, k={v['pub']}",
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(ttl), "Urgency": "high"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


def send_all(data):
    """저장된 모든 구독에 보내고 404·410 은 지운다. 결과 [(host, status)]."""
    out, gone = [], set()
    for s in _subs():
        st = send_one(s, data)
        out.append((urllib.parse.urlsplit(s["endpoint"]).netloc, st))
        if st in (404, 410):
            gone.add(s["endpoint"])
    if gone:
        _drop(gone)
    sys.stderr.write(f"{time.strftime('%m-%d %H:%M:%S')} push {data.get('tag')}: " + (", ".join(f"{h} {st}" for h, st in out) or "구독 없음") + "\n")
    return out
