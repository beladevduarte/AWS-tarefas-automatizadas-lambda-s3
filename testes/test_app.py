import hashlib

import pytest
from botocore.exceptions import ClientError

import app
from simular import evento_s3, simular


def enviar(s3, chave, conteudo, **extra):
    s3.put_object(Bucket="arquivos", Key=chave, Body=conteudo)
    return evento_s3("arquivos", chave, len(conteudo), **extra)


def test_registra_o_resumo_do_csv(s3, tabela):
    conteudo = b"produto,preco\nCaneca,39.90\nMochila,159.00\n"
    assert app.handler(enviar(s3, "entrada/vendas.csv", conteudo), None) == {"gravados": 1, "ignorados": 0}
    item = tabela.get_item(Key={"arquivo": "entrada/vendas.csv"})["Item"]
    assert (item["colunas"], item["linhas"], item["situacao"]) == (["produto", "preco"], 2, "ok")
    assert item["sha256"] == hashlib.sha256(conteudo).hexdigest()


def test_decodifica_o_nome_que_o_s3_envia_codificado(s3, tabela):
    s3.put_object(Bucket="arquivos", Key="entrada/relatório de março.txt", Body=b"oi")
    app.handler(evento_s3("arquivos", "entrada/relat%C3%B3rio+de+mar%C3%A7o.txt", 2), None)
    assert "Item" in tabela.get_item(Key={"arquivo": "entrada/relatório de março.txt"})


def test_evento_repetido_nao_grava_de_novo(s3, tabela):
    evento = enviar(s3, "entrada/a.txt", b"a", sequencer="0A")
    assert app.handler(evento, None)["gravados"] == 1
    assert app.handler(evento, None) == {"gravados": 0, "ignorados": 1}


def test_evento_atrasado_nao_apaga_o_mais_novo(s3, tabela):
    app.handler(enviar(s3, "entrada/a.txt", b"novo", sequencer="0B"), None)
    app.handler(enviar(s3, "entrada/a.txt", b"antigo!", sequencer="0A99"), None)
    assert tabela.get_item(Key={"arquivo": "entrada/a.txt"})["Item"]["bytes"] == 4


def test_le_a_versao_que_gerou_o_evento(s3, tabela):
    s3.put_bucket_versioning(Bucket="arquivos", VersioningConfiguration={"Status": "Enabled"})
    versao = s3.put_object(Bucket="arquivos", Key="entrada/a.txt", Body=b"primeira")["VersionId"]
    s3.put_object(Bucket="arquivos", Key="entrada/a.txt", Body=b"segunda")
    app.handler(evento_s3("arquivos", "entrada/a.txt", 8, versao=versao), None)
    item = tabela.get_item(Key={"arquivo": "entrada/a.txt"})["Item"]
    assert item["sha256"] == hashlib.sha256(b"primeira").hexdigest()


def test_arquivo_grande_e_registrado_sem_ser_lido(tabela):
    # O objeto nem existe: se a função tentasse ler, daria erro.
    app.handler(evento_s3("arquivos", "entrada/video.mp4", app.LIMITE_BYTES + 1), None)
    assert tabela.get_item(Key={"arquivo": "entrada/video.mp4"})["Item"]["situacao"] == "grande_demais"


def test_falha_inesperada_sobe_para_a_aws_tentar_de_novo(s3, tabela):
    with pytest.raises(ClientError):
        app.handler(evento_s3("arquivos", "entrada/sumiu.txt", 1), None)


def test_evento_de_teste_do_s3_nao_quebra(tabela):
    assert app.handler({"Event": "s3:TestEvent"}, None) == {"gravados": 0, "ignorados": 0}


@pytest.mark.parametrize(
    ("conteudo", "esperado"),
    [
        (b"", {"situacao": "vazio"}),
        (b"\xff\xfe\x00", {"situacao": "ilegivel"}),
        ("\ufeffnome;idade\nAna;30\n".encode(), {"situacao": "ok", "colunas": ["nome", "idade"], "linhas": 1}),
        (b'nome,obs\nAna,"linha 1\nlinha 2"\n', {"situacao": "ok", "linhas": 1}),
        (b"a,b\n1,2\n3\n", {"situacao": "irregular", "linhas": 2, "linhas_irregulares": 1}),
    ],
)
def test_resumo_de_csv(conteudo, esperado):
    assert app.resumir_csv(conteudo).items() >= esperado.items()


def test_simulacao_local():
    assert simular("exemplos/vendas.csv")["linhas"] == 3
