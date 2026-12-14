import hashlib
import hmac
import secrets

KEY_LENGTH = 64
CURRENT_VERSION = "v1"
# auth.ts の SCRYPT_PARAMS_BY_VERSION と一致
PARAMS = {"v1": {"n": 2**17, "r": 8, "p": 1, "maxmem": 256 * 1024 * 1024}}
# 古いフォーマット用の Node.js 参数
LEGACY = {"n": 2**14, "r": 8, "p": 1}


def _scrypt(password, salt, params):
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, dklen=KEY_LENGTH, **params
    )


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, PARAMS[CURRENT_VERSION])
    return f"scrypt${CURRENT_VERSION}${salt.hex()}${digest.hex()}"



def verify_password(password, stored):
    parts = stored.split("$")

    # ①フォーマットチェック
    if len(parts) == 4 and parts[0] == "scrypt" and parts[1] in PARAMS:
        # 新しいフォーマット：scrypt$バージョン$salt$hash
        _, version, salt_hex, hash_hex = parts
        params = PARAMS[version]
        needs_rehash = version != CURRENT_VERSION
    elif len(parts) == 1 and stored.count(":") == 1:
        # 古いフォーマット：salt:hash
        salt_hex, hash_hex = stored.split(":")
        params = LEGACY
        needs_rehash = True
    else:
        return False, False

    # ② hex → bytes，長さチェック
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False, False

    if len(salt) != 16 or len(expected) != KEY_LENGTH:
        return False, False

    # ③ 計算と比較
    valid = hmac.compare_digest(_scrypt(password, salt, params), expected)
    return valid, valid and needs_rehash