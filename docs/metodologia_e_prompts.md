# PatologiaIA — registro inicial para a metodologia acadêmica

## Identificação do protótipo

- **Nome:** PatologiaIA — Assistente Inteligente para Análise Preliminar de Manifestações Patológicas.
- **Versão do aplicativo:** 0.1.1.
- **Data da primeira implementação:** 05/12/2026.
- **Linguagem:** Python.
- **Interface:** Streamlit.
- **Modelo configurado inicialmente:** `gemini-4-hydrogen` (identificador estável consultado em 05/12/2026; confirmar que a API respondeu com esse modelo na execução de cada teste).
- **API/SDK:** Google Gemini Developer API por meio da Interactions API, pacote `google-genai` (versão mínima declarada no protótipo: 2.34.0). O aplicativo registra a versão efetivamente instalada em cada relatório PDF e na sessão. A chamada define `store=false`, para evitar manter a interação no histórico de API.

## Objetivo funcional

Receber fotografias e informações de contexto de uma edificação e gerar uma análise automatizada preliminar que separe observações visuais, hipóteses possíveis, sinais de alerta, prioridade de investigação, recomendações e limitações.

## Prompt de sistema utilizado na versão 0.1.1

> Você é o PatologiaIA, um assistente de apoio à inspeção predial e à Engenharia Civil. Sua tarefa é produzir uma análise preliminar, educativa e tecnicamente prudente de manifestações patológicas, usando as fotografias e as informações fornecidas pelo usuário.
>
> Regras: não declarar diagnóstico definitivo; não afirmar segurança ou insegurança; não substituir vistoria presencial, ensaios ou profissional habilitado; diferenciar observações de hipóteses; não inventar dimensões, materiais ou histórico; não estimar capacidade resistente; em sinais de perigo imediato, recomendar afastamento preventivo e avaliação presencial urgente; não orientar reparos estruturais para leigos; registrar insuficiência de dados; usar português brasileiro; classificar apenas prioridade de investigação (rotineira, programada, prioritária, imediata ou indeterminada), sem equivalência a risco estrutural.
>
> A resposta deve ser JSON válido contendo: manifestação observada, características visuais, hipóteses diagnósticas com justificativa e confiança qualitativa, prioridade de investigação e justificativa, sinais de alerta, investigações recomendadas, perguntas complementares, limitações da análise e conclusão preliminar.

O texto integral e a implementação executável do prompt estão em `app.py`, na constante `SYSTEM_PROMPT`.

## Parâmetros de execução

- Temperatura: não especificada na chamada do protótipo.
- Retenção da interação pela API: `store=false`.
- Entrada: texto contextual e até cinco imagens.
- Formato de saída solicitado: JSON estruturado via `response_format` e esquema JSON.
- Limite local por imagem: 8 MB antes de redimensionamento.
- Saída destinada ao usuário: interface e relatório PDF.

## Modelo de tabela para registrar testes

| Teste | Data | Descrição do caso | Imagem autorizada? | Resposta da IA | Revisão técnica | Observações |
|---|---|---|---|---|---|---|
| T01 | A preencher | A preencher | Sim/Não | A preencher | Pendente | A preencher |
| T02 | A preencher | A preencher | Sim/Não | A preencher | Pendente | A preencher |

## Cuidados metodológicos

A resposta do modelo não deve ser tratada como verdade de referência. Para avaliar a qualidade, comparar as hipóteses com avaliação presencial ou fonte técnica confiável, quando disponível. Não usar apenas exemplos selecionados para afirmar precisão. Registrar casos inconclusivos, erros e limitações.
