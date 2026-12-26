"""Cria a pilha no simulador e passa um arquivo por ela."""

from pathlib import Path

import boto3
import pytest
from cfnlint.decode import cfn_yaml

import app
from simular import evento_s3

TEXTO = Path("template.yaml").read_text(encoding="utf-8")
RECURSOS = cfn_yaml.loads(TEXTO)["Resources"]
BUCKET = RECURSOS["Entrada"]["Properties"]


@pytest.fixture
def pilha():
    # O simulador não empacota pastas; aqui importa a infraestrutura, e o código é chamado direto.
    texto = TEXTO.replace("Code: src/", 'Code: {ZipFile: "def handler(e, c): pass"}')
    cf = boto3.client("cloudformation")
    cf.create_stack(StackName="lab", TemplateBody=texto, Capabilities=["CAPABILITY_IAM"])
    descricao = cf.describe_stacks(StackName="lab")["Stacks"][0]
    assert descricao["StackStatus"] == "CREATE_COMPLETE"
    return {s["OutputKey"]: s["OutputValue"] for s in descricao["Outputs"]}


def test_a_pilha_sobe_e_registra_um_arquivo(pilha, monkeypatch):
    monkeypatch.setenv("TABELA", pilha["Tabela"])
    boto3.client("s3").put_object(Bucket=pilha["Bucket"], Key="entrada/a.csv", Body=b"x,y\n1,2\n")
    app.handler(evento_s3(pilha["Bucket"], "entrada/a.csv", 8), None)
    item = boto3.resource("dynamodb").Table(pilha["Tabela"]).get_item(Key={"arquivo": "entrada/a.csv"})["Item"]
    assert item["linhas"] == 1


# O simulador ignora as opções abaixo ao criar o bucket, então elas são conferidas no modelo.
def test_o_upload_na_pasta_entrada_aciona_a_funcao():
    (regra,) = BUCKET["NotificationConfiguration"]["LambdaConfigurations"]
    assert regra["Function"] == {"Fn::GetAtt": ["Funcao", "Arn"]}
    assert regra["Filter"]["S3Key"]["Rules"] == [{"Name": "prefix", "Value": "entrada/"}]


def test_o_bucket_e_privado_criptografado_e_guarda_versoes():
    bloqueio = BUCKET["PublicAccessBlockConfiguration"]
    assert len(bloqueio) == 4 and all(bloqueio.values())
    assert BUCKET["VersioningConfiguration"]["Status"] == "Enabled"
    assert BUCKET["BucketEncryption"]


def test_permissoes_apontam_para_o_nome_do_bucket():
    nome = BUCKET["BucketName"]["Fn::Sub"]
    assert RECURSOS["PermissaoS3"]["Properties"]["SourceArn"]["Fn::Sub"].endswith(f":::{nome}")
    leitura = RECURSOS["Papel"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"][0]
    assert leitura["Resource"]["Fn::Sub"].endswith(f":::{nome}/entrada/*")


def test_a_funcao_so_tem_as_permissoes_que_usa():
    regras = RECURSOS["Papel"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    acoes = {a for r in regras for a in ([r["Action"]] if isinstance(r["Action"], str) else r["Action"])}
    assert acoes == {
        "s3:GetObject",
        "s3:GetObjectVersion",
        "dynamodb:PutItem",
        "sqs:SendMessage",
        "logs:CreateLogStream",
        "logs:PutLogEvents",
    }
    assert all(r["Resource"] != "*" for r in regras)


def test_o_handler_do_template_existe():
    modulo, funcao = RECURSOS["Funcao"]["Properties"]["Handler"].split(".")
    assert modulo == app.__name__ and callable(getattr(app, funcao))
