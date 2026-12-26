"""Registra no DynamoDB os dados de cada arquivo enviado ao S3."""

import csv
import hashlib
import io
import json
import logging
import os
from datetime import UTC, datetime
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

LIMITE_BYTES = 10 * 1024 * 1024
log = logging.getLogger()
log.setLevel(logging.INFO)


def ordem(sequencer):
    """O S3 compara sequencers como hexadecimal completado com zeros à direita."""
    return sequencer.upper().ljust(40, "0")


def resumir_csv(conteudo):
    """Conta linhas e colunas. Devolve um aviso quando o CSV não pode ser lido."""
    try:
        texto = conteudo.decode("utf-8-sig")
        primeira = texto.split("\n", 1)[0]
        separador = ";" if primeira.count(";") > primeira.count(",") else ","
        linhas = [linha for linha in csv.reader(io.StringIO(texto, newline=""), delimiter=separador) if linha]
    except (UnicodeDecodeError, csv.Error):
        return {"situacao": "ilegivel"}
    if not linhas:
        return {"situacao": "vazio"}
    irregulares = sum(len(linha) != len(linhas[0]) for linha in linhas[1:])
    return {
        "situacao": "irregular" if irregulares else "ok",
        "colunas": linhas[0],
        "linhas": len(linhas) - 1,
        "linhas_irregulares": irregulares,
    }


def descrever(s3, registro):
    bucket = registro["s3"]["bucket"]["name"]
    objeto = registro["s3"]["object"]
    chave = unquote_plus(objeto["key"])
    item = {
        "arquivo": chave,
        "bucket": bucket,
        "ordem": ordem(objeto["sequencer"]),
        "bytes": objeto["size"],
        "processado_em": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if objeto["size"] > LIMITE_BYTES:
        return item | {"situacao": "grande_demais"}

    versao = {"VersionId": objeto["versionId"]} if objeto.get("versionId") else {}
    conteudo = s3.get_object(Bucket=bucket, Key=chave, **versao)["Body"].read()
    item |= {"sha256": hashlib.sha256(conteudo).hexdigest(), "situacao": "ok"}
    if chave.lower().endswith(".csv"):
        item |= resumir_csv(conteudo)
    return item


def salvar(tabela, item):
    """Grava só se o evento for mais novo que o registrado. Devolve False se não for."""
    try:
        tabela.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(arquivo) OR ordem < :ordem",
            ExpressionAttributeValues={":ordem": item["ordem"]},
        )
    except ClientError as erro:
        if erro.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise
    return True


def handler(evento, _contexto):
    s3 = boto3.client("s3")
    tabela = boto3.resource("dynamodb").Table(os.environ["TABELA"])
    gravados = ignorados = 0
    # Um erro inesperado sobe: a AWS tenta de novo e, se insistir, manda para a fila de falhas.
    for registro in evento.get("Records", []):
        item = descrever(s3, registro)
        novo = salvar(tabela, item)
        gravados += novo
        ignorados += not novo
        resumo = {"arquivo": item["arquivo"], "situacao": item["situacao"], "gravado": novo}
        log.info(json.dumps(resumo, ensure_ascii=False))
    return {"gravados": gravados, "ignorados": ignorados}
