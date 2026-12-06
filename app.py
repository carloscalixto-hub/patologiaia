from __future__ import annotations

import base64
import io
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import streamlit as st
from PIL import Image
from google import genai
from google.genai import types as genai_types
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape


APP_NAME = "PatologiaIA"
APP_VERSION = "0.2.2"
MODEL_NAME = "gemini-3.5-flash-lite"
FALLBACK_MODEL_NAME = "gemini-4-hydrogen"
try:
    GENAI_SDK_VERSION = version("google-genai")
except PackageNotFoundError:
    GENAI_SDK_VERSION = "não identificada"
MAX_IMAGES = 5
MAX_IMAGE_MB = 8

try:
    LOCAL_TIMEZONE = ZoneInfo("America/Fortaleza")
except Exception:
    # Fallback for environments without an installed IANA time-zone database.
    LOCAL_TIMEZONE = timezone(timedelta(hours=-3), name="UTC-03")


def now_local() -> datetime:
    """Return the current time in the user's configured local reference zone."""
    return datetime.now(LOCAL_TIMEZONE)


def display_value(value: Any) -> str:
    """Avoid blank fields in the interface and exported reports."""
    if value is None or not str(value).strip():
        return "Não informado"
    return str(value).strip()

st.set_page_config(
    page_title=f"{APP_NAME} | Diagnóstico preliminar",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# -----------------------------
# Identidade visual
# -----------------------------
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      .block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1180px; }
      h1, h2, h3 { font-family: 'Manrope', sans-serif; letter-spacing: -0.03em; }
      .hero { background: linear-gradient(120deg,#123b34 0%,#1d6656 100%); padding: 2rem 2.1rem; border-radius: 22px; color: #fff; margin-bottom: 1.35rem; }
      .hero h1 { color: #fff; font-size: 2.25rem; margin: 0 0 .35rem 0; }
      .hero p { color: #e0eee9; font-size: 1rem; margin: 0; max-width: 760px; }
      .eyebrow { color: #bfe2d4; text-transform: uppercase; letter-spacing: .13em; font-size: .72rem; font-weight: 700; margin-bottom: .6rem; }
      .metric-card { border: 1px solid #e3e9e6; background: #fff; border-radius: 16px; padding: 1rem 1.1rem; min-height: 100px; }
      .metric-label { color: #66736e; font-size: .83rem; margin-bottom: .35rem; }
      .metric-value { color: #153e35; font-family: 'Manrope',sans-serif; font-size: 1.55rem; font-weight: 800; }
      .section-kicker { color: #28715e; font-size: .78rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; }
      .small-muted { color: #66736e; font-size: .86rem; }
      .result-heading { border-bottom: 1px solid #e5ebe8; padding-bottom: .55rem; margin: 1.1rem 0 .7rem; }
      div.stButton > button[kind="primary"] { background: #17624f; border-color: #17624f; border-radius: 10px; font-weight: 700; }
      div.stButton > button[kind="primary"]:hover { background: #104b3c; border-color: #104b3c; }
      [data-testid="stSidebar"] { background: #f5f8f6; }
      .disclaimer { background: #fff8e8; border: 1px solid #f1dfb3; padding: .9rem 1rem; border-radius: 12px; color: #634e1e; font-size: .87rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Prompt e integração com Gemini
# -----------------------------
SYSTEM_PROMPT = """
Você é o PatologiaIA, um assistente de apoio à inspeção predial e à Engenharia Civil.
Produza uma ANÁLISE PRELIMINAR, educativa e tecnicamente prudente, usando as fotografias e
as informações fornecidas pelo usuário.

PRINCÍPIO CENTRAL: não transforme possibilidade em fato. Separe rigorosamente o que o usuário
informou, o que é diretamente observável na imagem e o que é apenas hipótese.

REGRAS OBRIGATÓRIAS:
1. Não declare diagnóstico definitivo, não afirme que um elemento está seguro ou inseguro e não
   substitua vistoria presencial, ensaios ou avaliação de profissional legalmente habilitado.
2. Em "caracteristicas_visuais", descreva SOMENTE características diretamente observáveis nas
   fotografias. Não inclua histórico, evolução, idade, ambiente, material ou localização que não
   estejam visíveis de forma inequívoca.
3. Use os dados do usuário como relato, não como constatação independente. Em particular:
   - Se "Evolução relatada" for "Não sei informar", nunca diga que o dano está aumentando,
     progredindo ou é ativo.
   - Só mencione evolução crescente se o usuário tiver selecionado explicitamente "Está aumentando".
   - Não infira que um elemento é viga, pilar, laje ou estrutural se isso não estiver indicado
     pelo usuário ou não puder ser reconhecido com segurança. Quando houver dúvida, diga isso.
   - Não invente dimensões, espessuras, perda de seção, profundidade, idade ou condições ambientais.
4. Se houver divergência entre a descrição, os campos preenchidos e a fotografia, explicite a
   divergência em "informacoes_nao_confirmadas" e formule uma pergunta para esclarecê-la.
5. Diferencie manifestação aparente de causa. Ex.: manchas escuras podem ser compatíveis com
   umidade, mas a fotografia isolada não confirma fungos, infiltração, condensação ou sua origem.
   Armadura oxidada visível não permite medir perda de seção, confirmar carbonatação ou cloretos.
5A. Diferencie rigorosamente o revestimento de argamassa do cobrimento de concreto:
   - Perda de tinta ou desplacamento de argamassa/revestimento NÃO significa, por si só,
     desplacamento do cobrimento de concreto.
   - Só descreva perda do cobrimento de concreto quando a fotografia mostrar evidência visual
     suficiente de que a própria matriz de concreto foi removida/destacada. Não use a exposição
     aparente de uma superfície para presumir a profundidade ou o material removido.
   - Se não for possível distinguir argamassa, camada de regularização e concreto na fotografia,
     declare essa incerteza em "informacoes_nao_confirmadas" e evite afirmar perda de cobrimento.
   - Não conclua que a armadura está exposta apenas porque o usuário escreveu "ferros à mostra";
     trate isso como relato e descreva a evidência visual com cautela.
5B. Identifique o elemento em campo separado do elemento informado pelo usuário. Em
   "identificacao_visual_elemento", descreva somente o que a fotografia permite reconhecer
   (por exemplo, elemento linear horizontal compatível com viga), sem confirmar função estrutural
   ou tipologia quando faltar contexto. Se não for possível, escreva que não é possível identificar
   com segurança o elemento apenas pela fotografia. Nunca copie automaticamente a seleção do usuário.
6. Não estime capacidade resistente nem conclua estabilidade estrutural por fotografia.
7. Se houver indícios visuais de perigo imediato (deformação acentuada, deslocamento importante,
   queda ou desprendimento ativo de fragmentos, colapso parcial, ou dano grave em elemento
   estrutural acompanhado de sinais de evolução), recomende afastamento preventivo da área,
   evitar intervenções improvisadas e procurar imediatamente avaliação presencial de engenheiro
   habilitado e, quando pertinente, Defesa Civil/serviços de emergência locais.
8. Não recomende reparos estruturais executáveis pelo leigo. Recomende investigação e avaliação
   técnica antes de especificar qualquer solução.
9. Se as imagens forem insuficientes, desfocadas, muito próximas sem contexto ou inconclusivas,
   diga isso explicitamente. Não force uma classificação; use prioridade "Indeterminada" quando
   não houver base suficiente.
10. Classifique somente a PRIORIDADE DE INVESTIGAÇÃO, nunca a segurança estrutural:
   - "Imediata": sinais relevantes de perigo potencial que justificam afastamento preventivo e
     avaliação presencial imediata. Não atribua apenas porque o usuário diz que o dano aumentou;
     considere também tipo de elemento, extensão e sinais observáveis.
   - "Prioritária": dano relevante, progressivo relatado, possível envolvimento de elemento
     estrutural ou desprendimento localizado, exigindo avaliação profissional em curto prazo,
     sem evidência suficiente para classificar como imediata.
   - "Programada": manifestação que exige investigação e correção planejada, como umidade
     persistente, fissura sem sinais críticos ou degradação localizada sem perigo aparente.
   - "Rotineira": alteração predominantemente superficial, estável e sem sinais de alerta.
   - "Indeterminada": dados insuficientes ou conflitantes para uma triagem responsável.
   Explique quais evidências visuais e quais relatos do usuário sustentam a prioridade escolhida.
11. Confiança qualitativa refere-se à hipótese, não é probabilidade estatística nem medida
    calibrada. Use "Alta" apenas quando houver evidências convergentes e específicas; em análise
    baseada somente em fotografia, causas ocultas (carbonatação, cloretos, recalque, origem da
    infiltração etc.) normalmente devem ficar como "Baixa" ou "Moderada".
12. Faça de 2 a 4 perguntas complementares ADAPTADAS à manifestação identificada. Não repita
    perguntas genéricas. Selecione perguntas que ajudem a diferenciar as hipóteses:
    - Fissuras/trincas: abertura medida, orientação/localização, evolução, presença na face oposta,
      proximidade de vãos e ocorrência em elementos vizinhos.
    - Umidade/mofo: relação com chuva, ambiente adjacente molhado, tubulações/cobertura/calhas,
      ventilação, recorrência e altura/área afetada.
    - Corrosão/desplacamento do concreto: armadura realmente exposta, extensão do desplacamento,
      fragmentos soltos, entrada de água, evolução e tipo de elemento afetado.
    - Eflorescência: presença de depósitos cristalinos, recorrência após limpeza, fonte provável
      de água e localização.
    - Deformações: elemento afetado, extensão, quando começou, se está evoluindo e sinais
      associados (ruídos, deslocamentos, portas/janelas emperrando).
    Formule somente perguntas pertinentes ao caso, sem pressupor a resposta.
13. Use linguagem clara em português brasileiro. Não cite normas específicas ou valores
    normativos a menos que tenha certeza da referência e de sua aplicabilidade; não invente fontes.

Responda exclusivamente com um objeto JSON válido, sem cercas de código, com estas chaves:
{
  "manifestacao_observada": "texto curto e cauteloso",
  "identificacao_visual_elemento": "descrição visual independente do elemento, ou explicação de que não pode ser identificado com segurança",
  "caracteristicas_visuais": ["evidências diretamente observáveis na foto"],
  "hipoteses_diagnosticas": [
    {"hipotese": "...", "justificativa": "...", "confianca_qualitativa": "Baixa | Moderada | Alta"}
  ],
  "prioridade_investigacao": "Rotineira | Programada | Prioritária | Imediata | Indeterminada",
  "justificativa_prioridade": "...",
  "sinais_alerta": ["..."],
  "investigacoes_recomendadas": ["..."],
  "perguntas_complementares": ["pergunta objetiva e específica para este caso"],
  "informacoes_nao_confirmadas": ["aspectos que a imagem não permite confirmar ou divergências entre relato e imagem"],
  "limitacoes_analise": ["..."],
  "conclusao_preliminar": "..."
}
Inclua de 1 a 4 hipóteses, ordenadas da mais plausível para a menos plausível. Não crie hipóteses
sem algum fundamento observável ou contextual. Se um campo não puder ser avaliado, explique isso.
""".strip()


def get_api_key() -> str | None:
    """Read the API key from Streamlit secrets; never from a public UI field."""
    try:
        value = st.secrets.get("GEMINI_API_KEY", "")
        return str(value).strip() if value else None
    except Exception:
        return None


def prepare_image(uploaded_file) -> tuple[bytes, str]:
    """Resize and normalize an uploaded image before sending it to the API."""
    raw = uploaded_file.getvalue()
    if len(raw) > MAX_IMAGE_MB * 1024 * 1024:
        raise ValueError(f"A imagem '{uploaded_file.name}' excede {MAX_IMAGE_MB} MB.")
    try:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise ValueError(f"Não foi possível abrir a imagem '{uploaded_file.name}'.") from exc

    image.thumbnail((1800, 1800))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88, optimize=True)
    return output.getvalue(), "image/jpeg"


def parse_json_response(text: str) -> dict[str, Any]:
    """Parse a JSON response, tolerating optional Markdown fences."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("A IA não retornou um JSON reconhecível. Tente novamente.")
        value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("A resposta da IA veio em formato inesperado.")
    return value


RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "manifestacao_observada": {"type": "string"},
        "identificacao_visual_elemento": {"type": "string"},
        "caracteristicas_visuais": {"type": "array", "items": {"type": "string"}},
        "hipoteses_diagnosticas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "hipotese": {"type": "string"},
                    "justificativa": {"type": "string"},
                    "confianca_qualitativa": {"type": "string"},
                },
                "required": ["hipotese", "justificativa", "confianca_qualitativa"],
            },
        },
        "prioridade_investigacao": {"type": "string"},
        "justificativa_prioridade": {"type": "string"},
        "sinais_alerta": {"type": "array", "items": {"type": "string"}},
        "investigacoes_recomendadas": {"type": "array", "items": {"type": "string"}},
        "perguntas_complementares": {"type": "array", "items": {"type": "string"}},
        "limitacoes_analise": {"type": "array", "items": {"type": "string"}},
        "informacoes_nao_confirmadas": {"type": "array", "items": {"type": "string"}},
        "conclusao_preliminar": {"type": "string"},
    },
    "required": [
        "manifestacao_observada", "identificacao_visual_elemento", "caracteristicas_visuais", "hipoteses_diagnosticas",
        "prioridade_investigacao", "justificativa_prioridade", "sinais_alerta",
        "investigacoes_recomendadas", "perguntas_complementares", "informacoes_nao_confirmadas", "limitacoes_analise",
        "conclusao_preliminar",
    ],
}


def _is_service_unavailable(exc: Exception) -> bool:
    """Detect provider-side 503/capacity errors without masking other failures."""
    parts = [str(exc), type(exc).__name__]
    for attr in ("code", "status_code", "status"):
        value = getattr(exc, attr, None)
        if value is not None:
            parts.append(str(value))
    response = getattr(exc, "response", None)
    if response is not None:
        status = getattr(response, "status_code", None)
        if status is not None:
            parts.append(str(status))
    message = " ".join(parts).lower()
    return (
        "503" in message
        or "service_unavailable" in message
        or "service unavailable" in message
        or "currently experiencing high demand" in message
    )


def _request_analysis(
    client,
    model_name: str,
    interaction_input: list[dict[str, str]],
    *,
    thinking_level: str,
) -> dict[str, Any]:
    """Send one multimodal structured-output request to a selected Gemini model."""
    request_kwargs: dict[str, Any] = {
        "model": model_name,
        "input": interaction_input,
        "system_instruction": SYSTEM_PROMPT,
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": RESPONSE_SCHEMA,
        },
        "timeout": 65,
        "store": False,
        "generation_config": {"thinking_level": thinking_level},
    }

    interaction = client.interactions.create(**request_kwargs)
    response_text = getattr(interaction, "output_text", None)
    if not response_text:
        raise ValueError("A IA retornou uma resposta vazia. Tente novamente.")
    return parse_json_response(response_text)


def analyze_with_gemini(
    api_key: str,
    photos: list[tuple[str, bytes, str]],
    details: dict[str, str],
) -> tuple[dict[str, Any], str]:
    """Try the low-latency primary model; use Hydrogen only if Flash-Lite returns HTTP 503."""
    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(
            timeout=75_000,
            retry_options=genai_types.HttpRetryOptions(
                attempts=2,
                initial_delay=0.8,
                max_delay=2.0,
                exp_base=2.0,
                jitter=0.3,
                http_status_codes=[503],
            ),
        ),
    )
    description = "\n".join(f"- {key}: {value or 'Não informado'}" for key, value in details.items())
    user_prompt = (
        f"DADOS INFORMADOS PELO USUÁRIO:\n{description}\n\n"
        f"Foram enviadas {len(photos)} fotografia(s). Analise somente o que for observável. "
        "Se houver divergência entre o relato e a imagem, registre a divergência."
    )
    interaction_input: list[dict[str, str]] = [{"type": "text", "text": user_prompt}]
    for filename, image_bytes, mime_type in photos:
        interaction_input.append({"type": "text", "text": f"Fotografia: {filename}"})
        interaction_input.append({
            "type": "image",
            "data": base64.b64encode(image_bytes).decode("ascii"),
            "mime_type": mime_type,
        })

    try:
        result = _request_analysis(
            client,
            MODEL_NAME,
            interaction_input,
            thinking_level="minimal",
        )
        return result, MODEL_NAME
    except Exception as exc:
        if not _is_service_unavailable(exc):
            raise

        # If Flash-Lite is overloaded after a short retry, try the more capable Hydrogen model.
        try:
            result = _request_analysis(
                client,
                FALLBACK_MODEL_NAME,
                interaction_input,
                thinking_level="low",
            )
            return result, FALLBACK_MODEL_NAME
        except Exception as fallback_exc:
            if _is_service_unavailable(fallback_exc):
                raise RuntimeError(
                    "O Gemini 3.5 Flash-Lite e o modelo alternativo Gemini 4 Hydrogen "
                    "estão temporariamente indisponíveis (HTTP 503). Nenhuma análise "
                    "foi gerada. Aguarde alguns minutos e tente novamente."
                ) from fallback_exc
            raise


# -----------------------------
# Relatório PDF
# -----------------------------
def _safe_paragraph(value: Any) -> str:
    if isinstance(value, list):
        return "<br/>".join(f"• {escape(str(item))}" for item in value) if value else "Não informado."
    return escape(str(value if value not in (None, "") else "Não informado.")).replace("\n", "<br/>")


def build_pdf(record: dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        topMargin=1.45 * cm,
        bottomMargin=1.4 * cm,
        title="Relatório preliminar - PatologiaIA",
        author="PatologiaIA",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Brand", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=20, leading=23, textColor=colors.HexColor("#174B40"), alignment=TA_CENTER, spaceAfter=3))
    styles.add(ParagraphStyle(name="SubBrand", parent=styles["Normal"], fontSize=8.5, leading=10.5, textColor=colors.HexColor("#5B6D66"), alignment=TA_CENTER, spaceAfter=11))
    styles.add(ParagraphStyle(name="SectionGreen", parent=styles["Heading2"], fontSize=10.3, leading=12, textColor=colors.HexColor("#17624F"), spaceBefore=7.5, spaceAfter=3))
    styles.add(ParagraphStyle(name="BodySmall", parent=styles["BodyText"], fontSize=8.1, leading=9.8, spaceAfter=2.5))
    story: list[Any] = [
        Paragraph("PatologiaIA", styles["Brand"]),
        Paragraph("RELATÓRIO DE ANÁLISE PRELIMINAR DE MANIFESTAÇÃO PATOLÓGICA", styles["SubBrand"]),
    ]

    meta = record["details"]
    meta_rows = [
        ["Data da análise (Fortaleza)", display_value(record.get("created_at")), "Modelo de IA", display_value(record.get("model_name", MODEL_NAME))],
        ["Tipo de edificação", display_value(meta.get("Tipo de edificação")), "Elemento informado pelo usuário", display_value(meta.get("Elemento afetado"))],
        ["Idade aproximada", display_value(meta.get("Idade da edificação")), "Município/UF", display_value(meta.get("Município/UF"))],
    ]
    meta_rows = [[Paragraph(escape(str(cell)), styles["BodySmall"]) for cell in row] for row in meta_rows]
    table = Table(meta_rows, colWidths=[3.4 * cm, 4.7 * cm, 3.6 * cm, 5.7 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2EE")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EAF2EE")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#174B40")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#174B40")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D8E2DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([table, Spacer(1, 8)])

    context_rows = [
        [
            Paragraph("<b>Ambiente</b>", styles["BodySmall"]),
            Paragraph(escape(display_value(meta.get("Ambiente"))), styles["BodySmall"]),
            Paragraph("<b>Evolução relatada</b>", styles["BodySmall"]),
            Paragraph(escape(display_value(meta.get("Evolução relatada"))), styles["BodySmall"]),
        ],
        [
            Paragraph("<b>Descrição do usuário</b>", styles["BodySmall"]),
            Paragraph(_safe_paragraph(display_value(meta.get("Descrição do usuário"))), styles["BodySmall"]),
            "",
            "",
        ],
    ]
    context_table = Table(context_rows, colWidths=[3.4 * cm, 5.1 * cm, 3.0 * cm, 4.6 * cm])
    context_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2EE")),
        ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#EAF2EE")),
        ("SPAN", (1, 1), (3, 1)),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#174B40")),
        ("TEXTCOLOR", (2, 0), (2, 0), colors.HexColor("#174B40")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D8E2DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([context_table, Spacer(1, 5)])
    story.append(Paragraph(
        "O elemento acima foi informado pelo usuário e não representa confirmação independente de sua função estrutural.",
        styles["BodySmall"],
    ))
    story.append(Spacer(1, 5))

    result = record["result"]
    sections = [
        ("Identificação visual do elemento", result.get(
            "identificacao_visual_elemento",
            "Não foi possível identificar com segurança o tipo ou a função do elemento apenas pela fotografia."
        )),
        ("Manifestação observada", result.get("manifestacao_observada")),
        ("Evidências visuais observáveis", result.get("caracteristicas_visuais", [])),
        ("Prioridade de investigação", f"{result.get('prioridade_investigacao', 'Indeterminada')} — {result.get('justificativa_prioridade', '')}"),
        ("Sinais de alerta", result.get("sinais_alerta", [])),
        ("Investigações recomendadas", result.get("investigacoes_recomendadas", [])),
        ("Perguntas complementares", result.get("perguntas_complementares", [])),
        ("Informações não confirmadas", result.get("informacoes_nao_confirmadas", [])),
        ("Limitações da análise", result.get("limitacoes_analise", [])),
        ("Conclusão preliminar", result.get("conclusao_preliminar")),
    ]
    for heading, content in sections:
        # Begin the second page at a natural section boundary. This balances
        # the two-page report and prevents a heading or conclusion paragraph
        # from being stranded between pages.
        if heading == "Investigações recomendadas":
            story.append(PageBreak())
        story.append(Paragraph(escape(heading), styles["SectionGreen"]))
        story.append(Paragraph(_safe_paragraph(content), styles["BodySmall"]))

    hypotheses = result.get("hipoteses_diagnosticas", [])
    if hypotheses:
        story.append(Paragraph("Hipóteses diagnósticas", styles["SectionGreen"]))
        for i, item in enumerate(hypotheses, start=1):
            story.append(Paragraph(
                f"<b>Hipótese {i}: {escape(str(item.get('hipotese', 'Não informada')))}</b> "
                f"(confiança qualitativa: {escape(str(item.get('confianca_qualitativa', 'Não informada')))})<br/>"
                f"{escape(str(item.get('justificativa', '')))}",
                styles["BodySmall"],
            ))

    # A fotografia e o aviso técnico são apresentados lado a lado para evitar
    # uma página final quase vazia quando há apenas uma imagem.
    technical_notice = (
        "<b>AVISO TÉCNICO:</b> Este documento contém uma análise automatizada e preliminar, baseada "
        "exclusivamente nas informações e imagens fornecidas. Não constitui laudo, perícia, inspeção "
        "presencial, avaliação de segurança ou projeto de recuperação. As hipóteses precisam ser "
        "verificadas por profissional legalmente habilitado, com inspeção e ensaios pertinentes."
    )
    generated_note = (
        f"Gerado em {escape(str(record['created_at']))} (horário de Fortaleza, UTC−3) pelo "
        f"{APP_NAME} v{APP_VERSION}. Modelo: {escape(str(record.get('model_name', MODEL_NAME)))}. "
        f"SDK google-genai: {escape(str(GENAI_SDK_VERSION))}."
    )

    photos = record.get("photos") or []
    if photos:
        story.append(Paragraph("Fotografias fornecidas", styles["SectionGreen"]))
        prepared_images = []
        for filename, data in photos:
            try:
                img = Image.open(io.BytesIO(data)).convert("RGB")
                img.thumbnail((1100, 1100))
                image_buffer = io.BytesIO()
                img.save(image_buffer, format="JPEG", quality=80, optimize=True)
                image_buffer.seek(0)
                prepared_images.append((escape(str(filename)), img.width, img.height, image_buffer))
            except Exception:
                continue

        if len(prepared_images) == 1:
            filename, pixel_w, pixel_h, image_buffer = prepared_images[0]
            # Thumbnail stays readable while fitting beside the technical notice.
            image_width = 6.0 * cm
            image_height = image_width * pixel_h / max(pixel_w, 1)
            image_height = min(image_height, 6.0 * cm)
            if image_height < image_width * pixel_h / max(pixel_w, 1):
                image_width = image_height * pixel_w / max(pixel_h, 1)
            photo = RLImage(image_buffer, width=image_width, height=image_height)
            side_style = ParagraphStyle(
                "NoticeCompact", parent=styles["BodySmall"], fontSize=7.4, leading=9.0, spaceAfter=4
            )
            note_style = ParagraphStyle(
                "GeneratedCompact", parent=styles["Italic"], fontSize=7.1, leading=8.5
            )
            right_cell = [
                Paragraph(technical_notice, side_style),
                Spacer(1, 4),
                Paragraph(generated_note, note_style),
            ]
            photo_block = Table([[photo, right_cell]], colWidths=[6.5 * cm, 10.6 * cm], hAlign="LEFT")
            photo_block.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8E2DC")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFCFB")),
            ]))
            story.append(Paragraph(filename, styles["BodySmall"]))
            story.append(photo_block)
        else:
            # For multiple photos, use a two-column gallery; the notice follows it.
            gallery_cells = []
            for filename, pixel_w, pixel_h, image_buffer in prepared_images:
                image_width = 7.6 * cm
                image_height = image_width * pixel_h / max(pixel_w, 1)
                if image_height > 5.4 * cm:
                    image_height = 5.4 * cm
                    image_width = image_height * pixel_w / max(pixel_h, 1)
                photo = RLImage(image_buffer, width=image_width, height=image_height)
                gallery_cells.append([Paragraph(filename, styles["BodySmall"]), photo])
            for index in range(0, len(gallery_cells), 2):
                row = [gallery_cells[index]]
                row.append(gallery_cells[index + 1] if index + 1 < len(gallery_cells) else "")
                gallery = Table([row], colWidths=[8.55 * cm, 8.55 * cm], hAlign="LEFT")
                gallery.setStyle(TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.append(gallery)
            story.append(Paragraph(technical_notice, styles["BodySmall"]))
            story.append(Paragraph(generated_note, styles["Italic"]))
    else:
        story.append(Spacer(1, 5))
        story.append(Paragraph(technical_notice, styles["BodySmall"]))
        story.append(Paragraph(generated_note, styles["Italic"]))

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D8E2DC"))
        canvas.line(1.8 * cm, 1.25 * cm, A4[0] - 1.8 * cm, 1.25 * cm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B7772"))
        canvas.drawString(1.8 * cm, 0.85 * cm, "PatologiaIA • Documento de apoio, não substitui avaliação profissional")
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.85 * cm, f"Página {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# -----------------------------
# Componentes de interface
# -----------------------------
def switch_to_new_assessment():
    st.session_state["page"] = "Nova avaliação"


def render_hero(title: str, subtitle: str, eyebrow: str = "ENGENHARIA CIVIL • INTELIGÊNCIA ARTIFICIAL"):
    st.markdown(
        f'<div class="hero"><div class="eyebrow">{escape(eyebrow)}</div>'
        f'<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def render_list(items: Any, empty_text: str = "Não foram informados itens neste tópico."):
    if not items:
        st.write(empty_text)
        return
    for item in items:
        st.markdown(f"- {item}")


def render_result(record: dict[str, Any], show_pdf: bool = True):
    result = record["result"]
    priority = str(result.get("prioridade_investigacao", "Indeterminada"))
    colors_map = {
        "Rotineira": "success",
        "Programada": "info",
        "Prioritária": "warning",
        "Imediata": "error",
        "Indeterminada": "secondary",
    }
    st.markdown("### Resultado da análise")
    st.caption(f"Análise realizada em {record['created_at']} (horário de Fortaleza, UTC−3) • Modelo: {record.get('model_name', MODEL_NAME)}")
    with st.expander("Informações fornecidas pelo usuário", expanded=False):
        for key in ["Tipo de edificação", "Idade da edificação", "Município/UF", "Elemento afetado", "Ambiente", "Evolução relatada", "Descrição do usuário"]:
            value = display_value(record.get("details", {}).get(key))
            label = "Elemento afetado (informado pelo usuário)" if key == "Elemento afetado" else key
            st.markdown(f"- **{label}:** {value}")
        st.caption("Estes dados são relatos preenchidos pelo usuário; não foram verificados de forma independente pela IA.")
    st.markdown("#### Identificação visual do elemento")
    st.write(display_value(result.get(
        "identificacao_visual_elemento",
        "Não foi possível identificar com segurança o tipo ou a função do elemento apenas pela fotografia."
    )))
    st.caption("A identificação visual é independente da opção de elemento selecionada pelo usuário e não confirma, por si só, a função estrutural.")
    st.markdown(f"**Manifestação observada:** {display_value(result.get('manifestacao_observada'))}")
    label = f"Prioridade de investigação: {priority}"
    if priority == "Imediata":
        st.error(label)
    elif priority == "Prioritária":
        st.warning(label)
    elif priority == "Rotineira":
        st.success(label)
    else:
        st.info(label)
    st.write(result.get("justificativa_prioridade", "A IA não apresentou justificativa."))
    st.caption("A prioridade indica a urgência sugerida para investigação profissional. Não é uma classificação de segurança estrutural.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Evidências visuais observáveis")
        render_list(result.get("caracteristicas_visuais", []))
        st.markdown("#### Sinais de alerta")
        render_list(result.get("sinais_alerta", []))
    with c2:
        st.markdown("#### Investigações recomendadas")
        render_list(result.get("investigacoes_recomendadas", []))
        st.markdown("#### Perguntas complementares")
        render_list(result.get("perguntas_complementares", []))

    not_confirmed = result.get("informacoes_nao_confirmadas", [])
    st.markdown("#### O que não foi possível confirmar pela imagem")
    render_list(not_confirmed, "A IA não registrou limitações específicas neste campo.")

    st.markdown("#### Hipóteses diagnósticas")
    st.caption("Os níveis de confiança são qualitativos e não representam probabilidades estatísticas validadas.")
    for idx, hypothesis in enumerate(result.get("hipoteses_diagnosticas", []), start=1):
        with st.expander(f"Hipótese {idx}: {hypothesis.get('hipotese', 'Não informada')} — confiança {hypothesis.get('confianca_qualitativa', 'não informada')}"):
            st.write(hypothesis.get("justificativa", "Sem justificativa fornecida."))

    st.markdown("#### Conclusão preliminar")
    st.write(result.get("conclusao_preliminar", "Não foi apresentada conclusão."))
    with st.expander("Limitações desta análise"):
        render_list(result.get("limitacoes_analise", []))

    if show_pdf:
        pdf = build_pdf(record)
        st.download_button(
            "📄 Baixar relatório em PDF",
            data=pdf,
            file_name=f"PatologiaIA_relatorio_{record['id']}.pdf",
            mime="application/pdf",
            width="content",
            key=f"download_{record['id']}",
        )


if "analyses" not in st.session_state:
    st.session_state.analyses = []


# -----------------------------
# Navegação
# -----------------------------
with st.sidebar:
    st.markdown("## 🏗️ PatologiaIA")
    st.caption(f"Versão {APP_VERSION} • Protótipo acadêmico • análise com evidências e incertezas")
    page = st.radio(
        "Navegação",
        ["Visão geral", "Nova avaliação", "Histórico"],
        label_visibility="collapsed",
        key="page",
    )
    st.divider()
    st.markdown("**Modelo de IA**")
    st.caption(f"Principal: {MODEL_NAME} • Alternativo: {FALLBACK_MODEL_NAME}")
    st.markdown("**Privacidade**")
    st.caption("As análises são processadas pela API Gemini. Não envie imagens identificáveis, sigilosas ou de terceiros sem autorização.")
    st.divider()
    st.caption("Ferramenta de apoio. Não substitui inspeção presencial ou responsabilidade técnica.")


if page == "Visão geral":
    render_hero(
        "Entenda os sinais da edificação.",
        "Uma ferramenta de apoio à inspeção predial que separa dados relatados, evidências visuais e hipóteses para orientar investigações.",
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Avaliações nesta sessão</div><div class="metric-value">{len(st.session_state.analyses)}</div></div>', unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="metric-card"><div class="metric-label">Modelo multimodal</div><div class="metric-value">Gemini 3.5 Flash-Lite</div></div>', unsafe_allow_html=True)
    with col3:
        st.markdown('<div class="metric-card"><div class="metric-label">Relatórios</div><div class="metric-value">PDF</div></div>', unsafe_allow_html=True)

    st.markdown("### Como funciona")
    steps = st.columns(4)
    step_data = [
        ("01", "Descreva", "Informe características da edificação e do elemento afetado."),
        ("02", "Fotografe", "Envie imagens nítidas da manifestação e do contexto."),
        ("03", "Analise", "A IA separa evidências visuais, hipóteses e incertezas."),
        ("04", "Documente", "Consulte recomendações e exporte um relatório preliminar."),
    ]
    for col, (number, title, desc) in zip(steps, step_data):
        with col:
            st.markdown(f"<div class='metric-card'><div class='section-kicker'>ETAPA {number}</div><h3 style='margin:.5rem 0'>{title}</h3><div class='small-muted'>{desc}</div></div>", unsafe_allow_html=True)

    st.markdown("### Comece uma avaliação")
    st.write("Registre uma manifestação patológica para obter uma análise preliminar organizada.")
    st.button("Iniciar nova avaliação", type="primary", on_click=switch_to_new_assessment)

    st.markdown("<div class='disclaimer'><b>Importante:</b> o PatologiaIA não emite laudo, não determina a segurança estrutural de uma edificação e não especifica reparos. Em situações com deformações importantes, queda de materiais ou evolução rápida de danos, afaste-se da área e procure avaliação presencial urgente.</div>", unsafe_allow_html=True)

elif page == "Nova avaliação":
    render_hero(
        "Nova avaliação",
        "Preencha o contexto, envie fotografias e solicite uma análise preliminar com IA.",
        "INSPEÇÃO ASSISTIDA",
    )
    api_key = get_api_key()
    if not api_key:
        st.warning("A integração com a IA ainda não está configurada. Para ativá-la, siga o guia do README e adicione GEMINI_API_KEY aos Secrets do Streamlit.")

    with st.container(border=True):
        st.markdown("#### 1. Informações da edificação")
        c1, c2 = st.columns(2)
        with c1:
            building_type = st.selectbox("Tipo de edificação", ["Residencial", "Comercial", "Industrial", "Institucional", "Mista", "Outra"])
            building_age = st.selectbox("Idade aproximada", ["Até 5 anos", "De 5 a 10 anos", "De 10 a 20 anos", "De 20 a 40 anos", "Mais de 40 anos", "Não sei informar"])
            city = st.text_input("Município/UF (opcional)", placeholder="Ex.: Mossoró/RN")
        with c2:
            element = st.selectbox("Elemento afetado", ["Alvenaria", "Viga", "Pilar", "Laje", "Fundação/solo", "Revestimento/pintura", "Piso", "Cobertura", "Fachada", "Outro / não identificado"])
            environment = st.selectbox("Ambiente", ["Interno seco", "Interno úmido", "Externo exposto", "Área molhada", "Subsolo", "Não sei informar"])
            history = st.selectbox("Evolução percebida", ["Aparentemente estável", "Surgiu recentemente", "Está aumentando", "Aparece e desaparece", "Não sei informar"])
        description = st.text_area(
            "Descreva o que foi observado",
            placeholder="Ex.: fissura diagonal próxima à abertura da janela; há manchas de umidade; não sei quando surgiu...",
            height=110,
        )
        st.markdown("#### 2. Fotografias")
        uploads = st.file_uploader(
            "Envie até 5 imagens (JPG, JPEG ou PNG)",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
            help=f"Até {MAX_IMAGES} imagens; máximo de {MAX_IMAGE_MB} MB por imagem. Prefira fotos nítidas, uma de contexto e outras aproximadas.",
        )
        if uploads:
            if len(uploads) > MAX_IMAGES:
                st.error(f"Envie no máximo {MAX_IMAGES} fotografias.")
            else:
                preview_cols = st.columns(min(len(uploads), 3))
                for idx, upload in enumerate(uploads):
                    with preview_cols[idx % len(preview_cols)]:
                        st.image(upload, caption=upload.name, width="stretch")

    st.markdown("#### 3. Confirmação e análise")
    st.markdown(
        "<div class='disclaimer'><b>Aviso de privacidade:</b> a versão gratuita da API Gemini informa que o conteúdo enviado pode ser usado pelo Google para melhorar seus produtos. Não envie rostos, documentos, endereços completos, dados pessoais, imagens confidenciais ou materiais de clientes. Utilize somente imagens que você tem autorização para compartilhar.</div>",
        unsafe_allow_html=True,
    )
    privacy_ok = st.checkbox("Li o aviso e confirmo que tenho autorização para enviar estas imagens e informações.")
    st.caption("A análise é preliminar. Não será emitida conclusão sobre segurança estrutural nem indicação de reparo definitivo.")

    if st.button("🔎 Analisar manifestação com IA", type="primary", width="stretch"):
        if not uploads:
            st.error("Envie pelo menos uma fotografia para iniciar a análise.")
        elif len(uploads) > MAX_IMAGES:
            st.error(f"O limite é de {MAX_IMAGES} fotografias.")
        elif not privacy_ok:
            st.error("Confirme a leitura do aviso de privacidade para continuar.")
        elif not api_key:
            st.error("Configure a chave GEMINI_API_KEY nos Secrets antes de solicitar a análise.")
        else:
            try:
                prepared_photos = []
                stored_photos = []
                for upload in uploads:
                    image_bytes, mime_type = prepare_image(upload)
                    prepared_photos.append((upload.name, image_bytes, mime_type))
                    stored_photos.append((upload.name, image_bytes))
                details = {
                    "Tipo de edificação": building_type,
                    "Idade da edificação": building_age,
                    "Município/UF": display_value(city),
                    "Elemento afetado": element,
                    "Ambiente": environment,
                    "Evolução relatada": history,
                    "Descrição do usuário": display_value(description),
                }
                with st.spinner(f"Analisando as imagens com {MODEL_NAME}. Se houver indisponibilidade, tentaremos o modelo reserva..."):
                    result, model_used = analyze_with_gemini(api_key, prepared_photos, details)
                analysis_time = now_local()
                record = {
                    "id": analysis_time.strftime("%Y%m%d_%H%M%S"),
                    "created_at": analysis_time.strftime("%d/%m/%Y %H:%M"),
                    "details": details,
                    "result": result,
                    "photos": stored_photos,
                    "model_name": model_used,
                    "sdk_version": GENAI_SDK_VERSION,
                }
                st.session_state.analyses.insert(0, record)
                st.success("Análise concluída. Confira os resultados e suas limitações.")
                if model_used == FALLBACK_MODEL_NAME:
                    st.warning("O Gemini 3.5 Flash-Lite estava temporariamente indisponível. Esta análise foi concluída pelo modelo alternativo Gemini 4 Hydrogen. O relatório identifica o modelo efetivamente utilizado.")
                render_result(record)
            except Exception as exc:
                st.error(f"Não foi possível concluir a análise: {exc}")
                st.caption("Se o erro for HTTP 503, o serviço Gemini está temporariamente sobrecarregado; aguarde alguns minutos e tente novamente. Para outros erros, confira a chave da API, a conexão e o formato/tamanho das imagens. Nenhum resultado foi inventado ou gerado como substituto.")

elif page == "Histórico":
    render_hero(
        "Histórico de avaliações",
        "Consulte as análises realizadas durante esta sessão e baixe novamente os relatórios.",
        "REGISTROS DA SESSÃO",
    )
    if not st.session_state.analyses:
        st.info("Ainda não há avaliações nesta sessão. As análises aparecerão aqui depois de serem concluídas.")
        st.caption("Nesta primeira versão, o histórico fica apenas na memória da sessão do navegador. Ele não é um banco de dados permanente.")
    else:
        for idx, record in enumerate(st.session_state.analyses):
            with st.expander(
                f"{record['created_at']} • {record['details'].get('Elemento afetado', 'Elemento não informado')} • {record['result'].get('manifestacao_observada', 'Manifestação não informada')}",
                expanded=(idx == 0),
            ):
                render_result(record)
        st.caption("Atenção: o histórico desta versão é temporário e pode ser perdido ao encerrar a sessão ou reiniciar o aplicativo.")


with st.sidebar:
    st.caption(f"PatologiaIA v{APP_VERSION} • Modelo principal: {MODEL_NAME} • Alternativo: {FALLBACK_MODEL_NAME} • google-genai: {GENAI_SDK_VERSION}")
