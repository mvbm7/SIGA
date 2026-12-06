# SIGA

Sistema de Gestão Patrimonial.

## Demonstração local

Com Python, Node.js, npm e PostgreSQL disponíveis, execute:

```bash
./scripts/siga preparar
./scripts/siga isolado
```

O script solicita as senhas das contas fictícias e inicia a interface em http://127.0.0.1:5173/.

## Análise inteligente com Ollama

Com o serviço Ollama ativo e `llama3.2:latest` instalado, inicie uma nova demonstração:

```bash
SIGA_OLLAMA_URL=http://127.0.0.1:11434 \
SIGA_OLLAMA_MODELO=llama3.2:latest \
./scripts/siga isolado
```

Abra **Análise inteligente** após entrar. O SIGA calcula os indicadores e o modelo seleciona destaques entre os resultados. A pergunta e os rótulos internos permanecem no SIGA.

Para outra instalação, configure `SIGA_OLLAMA_URL` e `SIGA_OLLAMA_MODELO` no ambiente do backend. O acesso remoto usa HTTPS. Caso o proxy exija autenticação Bearer, defina `SIGA_OLLAMA_TOKEN` no ambiente local. Com o Ollama indisponível, os indicadores calculados continuam disponíveis.
