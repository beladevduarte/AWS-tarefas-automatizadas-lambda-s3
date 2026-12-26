# Automação com AWS Lambda e S3

[![testes](https://github.com/beladevduarte/AWS-tarefas-automatizadas-lambda-s3/actions/workflows/testes.yml/badge.svg)](https://github.com/beladevduarte/AWS-tarefas-automatizadas-lambda-s3/actions/workflows/testes.yml)

Cada arquivo enviado a um bucket do S3 aciona uma função Lambda, que registra no DynamoDB o tamanho, a assinatura SHA-256 e, se for CSV, as colunas e a quantidade de linhas.

```mermaid
flowchart LR
  A[Envio para entrada/] --> B[(S3)]
  B -->|evento| C[Lambda]
  C -->|lê a versão enviada| B
  C -->|grava se for mais novo| D[(DynamoDB)]
  C -.->|falhou 3 vezes| E[[Fila de falhas]]
```

Toda a infraestrutura está em um modelo do CloudFormation. Os testes rodam em um simulador na memória, sem conta da AWS.

## Testar no seu computador

Com Python 3.11 ou mais novo:

```bash
pip install -r requirements-dev.txt
python simular.py exemplos/vendas.csv
pytest
```

A simulação mostra o registro que iria para o DynamoDB:

```json
{
  "arquivo": "entrada/vendas.csv",
  "situacao": "ok",
  "colunas": ["produto", "quantidade", "preco"],
  "linhas": 3,
  "linhas_irregulares": 0
}
```

O registro completo também traz bucket, tamanho, SHA-256, ordem do evento e horário.

## O que pode dar errado, e o que a função faz

| Situação | Tratamento |
| --- | --- |
| O S3 entrega o mesmo evento duas vezes | A segunda gravação é ignorada |
| Os eventos chegam fora de ordem | O mais antigo não substitui o mais novo |
| O arquivo é trocado antes de ser lido | A função lê a versão que gerou o evento |
| O nome tem espaço ou acento | O nome é decodificado antes da leitura |
| O arquivo passa de 10 MB | É registrado como `grande_demais`, sem ser lido |
| O CSV está vazio, ilegível ou com colunas faltando | A situação fica no registro |
| A AWS falha no meio do caminho | Há mais duas tentativas; depois, o evento vai para a fila de falhas |

## Segurança

- O bucket não aceita acesso público nem conexão sem HTTPS, e os arquivos são criptografados.
- A função só pode ler a pasta `entrada/`, gravar nesta tabela, enviar para esta fila e escrever nos próprios logs. Um teste quebra se alguém ampliar essa lista.
- Nenhuma credencial fica no código.

## Publicar na AWS

Precisa da [AWS CLI](https://aws.amazon.com/cli/) configurada e de um bucket para guardar o pacote. Pode gerar cobrança, geralmente pequena para poucos arquivos.

```bash
aws cloudformation package --template-file template.yaml --s3-bucket SEU-BUCKET --output-template-file empacotado.yaml
aws cloudformation deploy --template-file empacotado.yaml --stack-name registro-de-arquivos --capabilities CAPABILITY_IAM
```

O nome da pilha entra no nome do bucket: use letras minúsculas, números e hífen, com até 40 caracteres.

Ao apagar a pilha, o bucket e a tabela **continuam existindo**, para não perder dados. Apague os dois à mão se não precisar mais deles.

## Limites

- Esta versão foi testada no simulador e pelo verificador `cfn-lint`, mas ainda não em uma conta real.
- O simulador não confere permissões do IAM nem dispara a função sozinho: os testes montam o evento e chamam a função. Gatilho, versões e bloqueio público são conferidos só no modelo.
- Um arquivo apagado do bucket continua registrado na tabela.

## Origem

O projeto começou em outubro de 2025, em um desafio da DIO sobre Lambda e S3, com um README que explicava a ideia. Em dezembro de 2026, ganhou a função completa, a infraestrutura e os testes. O modelo antigo do README usava um recurso que não existe no CloudFormation e foi refeito.

## Licença

Todos os direitos reservados. O código está público para leitura e avaliação; para reutilizar, peça autorização. Veja o arquivo [LICENSE](LICENSE).
