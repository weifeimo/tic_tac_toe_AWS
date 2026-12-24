"""Lambda 上では、秘密の値を SSM Parameter Store から読み込んで環境変数に入れる。

<NAME>_PARAM（パラメータ名）が設定されている場合だけ読み込む。
ローカルでは <NAME>_PARAM が無いので何もせず、.env の値がそのまま使われる。
"""
import os

SECRET_NAMES = ("SECRET_KEY", "SESSION_SECRET", "POSTGRES_PASSWORD")


def load_secrets(client=None):
    targets = {
        os.environ[f"{name}_PARAM"]: name
        for name in SECRET_NAMES
        if os.environ.get(f"{name}_PARAM")
    }
    if not targets:
        return

    if client is None:
        import boto3  # ローカルで不要なときは読み込まない
        client = boto3.client("ssm")

    response = client.get_parameters(Names=list(targets), WithDecryption=True)
    if response["InvalidParameters"]:
        raise RuntimeError(f"SSM parameters not found: {response['InvalidParameters']}")

    for parameter in response["Parameters"]:
        os.environ[targets[parameter["Name"]]] = parameter["Value"]