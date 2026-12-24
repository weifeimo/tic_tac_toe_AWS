from passwords import hash_password, verify_password

# Node.js（現在の auth.ts と同じ設定）で作った "Passw0rd!" のハッシュ
NODE_V1 = "scrypt$v1$000102030405060708090a0b0c0d0e0f$87787df8586389adfda895887861e5114fe423bc14d7d784fd7d513ee1094fbf11e932b45c7535478eeab46af1b004b764f6dffe3659d3bebe9a14bb1fe1ca82"
NODE_LEGACY = "000102030405060708090a0b0c0d0e0f:1d826524ed8b6dfe7ed2c2705b5aa4ae4fcec661ca1321119c04399e3614f18f2d58cfb48298afb8d2e250f2a89d87e41f353e602190106a688f46a4f3143546"


def test_new_hash_can_be_verified():
    stored = hash_password("Passw0rd!")
    assert stored.startswith("scrypt$v1$")
    assert verify_password("Passw0rd!", stored) == (True, False)


def test_wrong_password_is_rejected():
    assert verify_password("wrong", hash_password("Passw0rd!")) == (False, False)


def test_node_v1_hash():
    assert verify_password("Passw0rd!", NODE_V1) == (True, False)


def test_node_legacy_hash_needs_rehash():
    assert verify_password("Passw0rd!", NODE_LEGACY) == (True, True)


def test_broken_values_are_rejected():
    for stored in ["", "abc", "zz:zz", "scrypt$v9$00$00"]:
        assert verify_password("Passw0rd!", stored) == (False, False)