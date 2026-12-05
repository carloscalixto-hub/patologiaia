# PatologiaIA — protótipo de aplicação web

**Versão:** 0.1.1  
**Data de desenvolvimento inicial:** 05/12/2026
**Atualização técnica:** 05/12/2026 (v0.1.1)  
**Finalidade:** ferramenta acadêmica de apoio à inspeção e ao diagnóstico preliminar de manifestações patológicas em edificações.

O PatologiaIA permite cadastrar informações básicas de uma edificação, enviar fotografias, solicitar uma análise multimodal ao Gemini e exportar um relatório preliminar em PDF.

> **Limite de uso:** este aplicativo não emite laudo, não realiza inspeção presencial, não determina segurança estrutural e não substitui engenheiro legalmente habilitado. As hipóteses geradas precisam ser verificadas no local. Não utilize o sistema para decidir ocupação, interdição ou reparo estrutural.

## 1. Tecnologias

- Python
- Streamlit — interface web
- Google Gemini Developer API — Interactions API (`google-genai`) — análise de texto e imagens
- ReportLab — geração de relatórios PDF
- Pillow — preparação das imagens
- GitHub + Streamlit Community Cloud — hospedagem e publicação

**Modelo configurado no protótipo:** `gemini-4-hydrogen`. A documentação oficial lista o modelo como compatível com texto e imagem. A tabela de preços consultada em 05/12/2026 indica entrada e saída gratuitas na modalidade Standard, sujeitas a cotas e limites que podem mudar.**

## 2. Estrutura dos arquivos

```text
patologiaia/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/
│   ├── config.toml
│   └── secrets.toml.example
└── docs/
    └── metodologia_e_prompts.md
```

## 3. Executar localmente

É necessário ter Python 3.10 ou superior.

1. Descompacte o projeto.
2. Abra o terminal na pasta `patologiaia`.
3. Crie e ative um ambiente virtual:

   **Windows (PowerShell):**
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS/Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. Instale as dependências:
   ```bash
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
5. Crie o arquivo `.streamlit/secrets.toml` com este conteúdo:
   ```toml
   GEMINI_API_KEY = "SUA_CHAVE_DA_API"
   ```
6. Inicie o aplicativo:
   ```bash
   streamlit run app.py
   ```
7. Abra o endereço local informado pelo Streamlit (normalmente `http://localhost:8501`).

O arquivo `secrets.toml` está no `.gitignore`: não o envie ao GitHub.

## 4. Obter a chave da API Gemini

1. Acesse [Google AI Studio](https://aistudio.google.com/).
2. Entre com sua conta Google.
3. Crie uma chave de API na área de API keys.
4. Copie a chave e guarde-a em local privado.
5. Configure-a localmente em `.streamlit/secrets.toml` ou, na nuvem, na área **Secrets** do Streamlit Community Cloud.

Não envie a chave pelo chat, não a coloque diretamente em `app.py` e não a publique no GitHub.

## 5. Publicar online gratuitamente (Streamlit Community Cloud)

A publicação exige ações na conta do proprietário; o projeto não cria contas nem acessa credenciais pessoais.

1. Crie/acesse uma conta no [GitHub](https://github.com/).
2. Crie um repositório chamado `patologiaia`.
3. Envie os arquivos desta pasta para a raiz do repositório. **Não envie** `secrets.toml` nem qualquer chave de API.
4. Crie/acesse uma conta em [Streamlit Community Cloud](https://share.streamlit.io/) usando o GitHub.
5. Escolha **Create app**, selecione o repositório, a branch principal e `app.py` como arquivo principal.
6. Antes ou depois da publicação, abra as configurações do aplicativo e adicione em **Secrets**:
   ```toml
   GEMINI_API_KEY = "SUA_CHAVE_DA_API"
   ```
7. Salve os Secrets e reinicie/reimplante o aplicativo, se solicitado.
8. O Streamlit fornecerá um endereço público `*.streamlit.app`.

A hospedagem gratuita pode ter recursos, limites de uso, suspensão por inatividade e condições que podem mudar. Consulte a documentação atual do Streamlit.

## 6. Privacidade e uso da API gratuita

A página de preços/termos do Gemini informa que, na modalidade sem custo, o conteúdo enviado pode ser usado pelo Google para melhorar seus produtos. A opção `store=false` evita a retenção da interação como histórico da API, mas não muda as condições de uso de dados aplicáveis à modalidade gratuita. Por isso, o aplicativo mostra um aviso antes da análise. Não envie fotografias com rostos, placas, documentos, endereços completos, dados pessoais, dados de clientes ou conteúdo confidencial. Obtenha autorização para as imagens utilizadas.

A chave da API fica no servidor (Secrets) e não é inserida no código HTML do navegador. Mesmo assim, a API está sujeita às políticas, cotas e limites do provedor.

## 7. Funcionalidades da versão 0.1.1

- Visão geral e navegação por páginas.
- Cadastro simplificado de contexto da edificação.
- Envio de até 5 imagens JPG/JPEG/PNG, até 8 MB por arquivo.
- Redimensionamento das imagens antes do envio à API.
- Análise multimodal por IA via Interactions API, com saída JSON estruturada e prompt de cautela técnica. A chamada usa `store=false` para não manter o registro da interação nos servidores da API.
- Identificação de características observáveis e hipóteses diagnósticas.
- Priorização da investigação (não é classificação de risco estrutural).
- Recomendações de investigação e perguntas complementares.
- Exportação de relatório PDF com fotos e ressalvas.
- Histórico temporário durante a sessão.

## 8. Limitações conhecidas e próximas melhorias

Esta versão ainda não utiliza banco de dados. O histórico fica na memória da sessão e pode desaparecer ao encerrar a sessão ou reiniciar o aplicativo. Não há login, controle de acesso, persistência, armazenamento seguro de imagens nem validação técnica por profissional. A qualidade das hipóteses depende das fotografias, das informações fornecidas e do modelo. O modelo pode errar ou não reconhecer uma manifestação.

Próximas evoluções possíveis:

- banco de dados e gestão de usuários;
- comparação temporal de fotografias;
- checklist de inspeção por sistema construtivo;
- biblioteca de manifestações e mecanismos de degradação com fontes técnicas verificáveis;
- revisão humana e registro de responsável técnico;
- avaliação de desempenho por conjunto de casos de teste.

## 9. Registro acadêmico

Para o relatório da disciplina, registre a data de cada sessão de uso, modelo efetivamente chamado, versão da biblioteca `google-genai`, prompts, alterações no código, imagens de teste autorizadas, resultados e limitações observadas. Não apresente respostas simuladas como análises realizadas pela IA.
