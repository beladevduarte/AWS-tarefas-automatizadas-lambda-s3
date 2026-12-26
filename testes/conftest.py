import boto3
import pytest
from moto import mock_aws

from simular import criar_tabela


@pytest.fixture(autouse=True)
def aws(monkeypatch):
    """Credenciais falsas em todos os testes: nenhum deles alcança uma conta real."""
    for nome in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(nome, "teste")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("TABELA", "registros")
    with mock_aws():
        yield


@pytest.fixture
def s3():
    cliente = boto3.client("s3")
    cliente.create_bucket(Bucket="arquivos")
    return cliente


@pytest.fixture
def tabela():
    return criar_tabela("registros")
