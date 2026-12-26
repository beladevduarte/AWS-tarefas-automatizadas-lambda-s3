"""Roda o fluxo inteiro na memória, sem conta da AWS: python simular.py exemplos/vendas.csv"""

import json
import logging
import os
import sys
from pathlib import Path

import boto3
from moto import mock_aws


def evento_s3(bucket, chave, tamanho, sequencer="0A", versao=None):
    objeto = {"key": chave, "size": tamanho, "sequencer": sequencer}
    if versao:
        objeto["versionId"] = versao
    return {"Records": [{"s3": {"bucket": {"name": bucket}, "object": objeto}}]}


def criar_tabela(nome):
    return boto3.resource("dynamodb").create_table(
        TableName=nome,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "arquivo", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "arquivo", "KeyType": "HASH"}],
    )


@mock_aws
def simular(caminho):
    from src import app

    os.environ["TABELA"] = "registros"
    conteudo = Path(caminho).read_bytes()
    chave = f"entrada/{Path(caminho).name}"
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="simulacao")
    s3.put_object(Bucket="simulacao", Key=chave, Body=conteudo)
    tabela = criar_tabela("registros")
    app.handler(evento_s3("simulacao", chave, len(conteudo)), None)
    return tabela.get_item(Key={"arquivo": chave})["Item"]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python simular.py <arquivo>")
    os.environ.update(AWS_ACCESS_KEY_ID="simulacao", AWS_SECRET_ACCESS_KEY="simulacao", AWS_DEFAULT_REGION="us-east-1")
    logging.basicConfig(level=logging.WARNING)
    print(json.dumps(simular(sys.argv[1]), indent=2, ensure_ascii=False, default=int))
