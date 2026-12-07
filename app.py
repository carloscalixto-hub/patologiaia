from __future__ import annotations

import base64
import io
import json
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from html import escape
from importlib.metadata import PackageNotFoundError, version
from typing import Any
from unicodedata import normalize as unicode_normalize
from zoneinfo import ZoneInfo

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
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

APP_NAME = "PatologiaIA"
APP_VERSION = "0.4.1"
PRIMARY_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-4-hydrogen"
MAX_IMAGES = 5
MAX_IMAGE_MB = 8
MAX_IMAGE_EDGE = 1700

try:
    SDK_VERSION = version("google-genai")
except PackageNotFoundError:
    SDK_VERSION = "não identificada"

try:
    LOCAL_TZ = ZoneInfo("America/Fortaleza")
except Exception:
    LOCAL_TZ = timezone(timedelta(hours=-3), name="UTC-03")


def now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def timestamp_local(value: datetime | None = None) -> str:
    return (value or now_local()).strftime("%d/%m/%Y %H:%M")


def display_value(value: Any) -> str:
    if value is None or not str(value).strip():
        return "Não informado"
    return str(value).strip()


# -----------------------------------------------------------------------------
# Base técnica local (resumos autorais, com referências públicas)
# Revisão documental: 06/12/2026. Não reproduz o texto integral de normas pagas.
# -----------------------------------------------------------------------------
KNOWLEDGE_BASE_REVIEWED = "06/12/2026"

TECHNICAL_SOURCES: dict[str, dict[str, str]] = {
    "ABNT_NBR_16747_2020": {
        "title": "ABNT NBR 16747:2020 — Inspeção predial: diretrizes, conceitos, terminologia e procedimento (versão corrigida: 2020)",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 16747:2020 — Inspeção predial: diretrizes, conceitos, terminologia e procedimento. Versão corrigida: 2020.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência normativa para consulta no catálogo oficial. O aplicativo não reproduz o texto normativo.",
        "kind": "Norma técnica — consultar texto integral e situação no catálogo ABNT.",
    },
    "ABNT_NBR_6118_2026": {
        "title": "ABNT NBR 6118:2026 — Projeto de estruturas de concreto",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 6118:2026 — Projeto de estruturas de concreto. Rio de Janeiro, 2026.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência normativa para projeto e avaliação por profissional habilitado. O aplicativo não reproduz requisitos, limites ou tabelas da norma.",
        "kind": "Norma técnica — consultar texto integral no catálogo ABNT.",
    },
    "ABNT_NBR_13752_2024": {
        "title": "ABNT NBR 13752:2024 — Perícias de engenharia na construção civil",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 13752:2024 — Perícias de engenharia na construção civil. Rio de Janeiro, 2024.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência normativa para perícias de engenharia; não transforma o resultado automatizado em perícia ou laudo.",
        "kind": "Norma técnica — consultar texto integral no catálogo ABNT.",
    },
    "ABNT_NBR_15575_1_2025": {
        "title": "ABNT NBR 15575-1:2025 — Edificações habitacionais — Desempenho — Parte 1: Requisitos gerais",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 15575-1:2025 — Edificações habitacionais — Desempenho — Parte 1: Requisitos gerais. Rio de Janeiro: ABNT, 2025.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência de desempenho para edificações habitacionais. Não fornece, por si só, diagnóstico da causa de uma manifestação observada em fotografia; consultar o texto integral e a aplicabilidade ao sistema em análise.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "ABNT_NBR_15575_3_2021": {
        "title": "ABNT NBR 15575-3:2021 — Edificações habitacionais — Desempenho — Parte 3: Requisitos para os sistemas de pisos",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 15575-3:2021 — Edificações habitacionais — Desempenho — Parte 3: Requisitos para os sistemas de pisos. Rio de Janeiro: ABNT, 2021.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência de desempenho de sistemas de pisos em edificações habitacionais. Não estabelece diagnóstico visual automático nem substitui projeto, inspeção ou ensaios.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "ABNT_NBR_15575_4_2025": {
        "title": "ABNT NBR 15575-4:2025 — Edificações habitacionais — Desempenho — Parte 4: Sistemas de vedações verticais internas e externas",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 15575-4:2025 — Edificações habitacionais — Desempenho — Parte 4: Sistemas de vedações verticais internas e externas. Rio de Janeiro: ABNT, 2025.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência de desempenho de vedações verticais em edificações habitacionais. A análise do PatologiaIA não verifica atendimento a requisitos normativos.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "ABNT_NBR_15575_5_2025": {
        "title": "ABNT NBR 15575-5:2025 — Edificações habitacionais — Desempenho — Parte 5: Sistemas de coberturas",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 15575-5:2025 — Edificações habitacionais — Desempenho — Parte 5: Sistemas de coberturas. Rio de Janeiro: ABNT, 2025.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência de desempenho dos sistemas de coberturas em edificações habitacionais. Não permite identificar a origem de uma infiltração sem investigação específica.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "ABNT_NBR_15575_6_2021": {
        "title": "ABNT NBR 15575-6:2021 — Edificações habitacionais — Desempenho — Parte 6: Sistemas hidrossanitários",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 15575-6:2021 — Edificações habitacionais — Desempenho — Parte 6: Sistemas hidrossanitários. Rio de Janeiro: ABNT, 2021.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência de desempenho de sistemas hidrossanitários em edificações habitacionais. Não confirma vazamentos a partir de manchas ou fotografias.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "ABNT_NBR_17170_2022": {
        "title": "ABNT NBR 17170:2022 — Edificações — Garantias — Prazos recomendados e diretrizes",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. ABNT NBR 17170:2022 — Edificações — Garantias — Prazos recomendados e diretrizes. Rio de Janeiro: ABNT, 2022.",
        "url": "https://www.abntcatalogo.com.br/",
        "scope": "Referência para diretrizes de garantias e registros de ocorrências durante períodos de garantia. Não deve ser utilizada pelo agente para decidir automaticamente se uma manifestação está coberta por garantia ou atribuir responsabilidade.",
        "kind": "Norma técnica listada no catálogo oficial da ABNT.",
    },
    "DNIT_IPR_709_2026": {
        "title": "Projeto de revisão do Manual de Inspeção de Pontes — Publicação IPR-709, 3ª edição (2026)",
        "citation": "BRASIL. Departamento Nacional de Infraestrutura de Transportes. Projeto de revisão do Manual de Inspeção de Pontes. 3. ed. (projeto disponibilizado em consulta pública). Brasília: DNIT/IPR, Publicação IPR-709, 2026.",
        "url": "https://brasilparticipativo.presidencia.gov.br/processes/consultapublicainspecaodepontes",
        "scope": "Documento de revisão de manual voltado a pontes. A página oficial consultada informa consulta pública encerrada em 09/05/2026, com análise das contribuições. A situação de publicação final deve ser confirmada no DNIT. Usar apenas como referência complementar, nunca como regra específica para edificações comuns.",
        "kind": "Projeto de revisão disponibilizado em consulta pública; status final a confirmar.",
    },
    "ABRACO_CORROSAO_2026": {
        "title": "Corrosão de armaduras em estruturas de concreto — avaliação, diagnóstico, causas, prevenção e controle",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE CORROSÃO. Corrosão de armaduras em estruturas de concreto: avaliação, diagnóstico, causas, prevenção e controle. ABRACO-RT-CAC-001-R01, versão 01/01/2025. A entidade informa que, desde abril de 2026, seus documentos passaram a ser denominados Recomendações Técnicas.",
        "url": "https://abraco.org.br/src/uploads/2026/03/ABRACO-RT-CAC-001.pdf",
        "scope": "Documento técnico de referência para mecanismos de corrosão, carbonatação, cloretos e métodos de investigação. A própria ABRACO ressalta que o uso requer conhecimento e experiência e deve ser realizado por profissionais competentes.",
        "kind": "Recomendação técnica pública — identificação ABRACO-RT-CAC-001-R01.",
    },
    "ACI_CRACKS_FAQ": {
        "title": "American Concrete Institute — Do we always need to repair cracked concrete?",
        "citation": "AMERICAN CONCRETE INSTITUTE. Technical Questions: Do we always need to repair cracked concrete? ACI, página técnica consultada em 06 dez. 2026.",
        "url": "https://www.concrete.org/frequentlyaskedquestions.aspx?faqid=809",
        "scope": "Explica que a relevância de fissuras depende do tipo de estrutura, da natureza da fissuração e das condições de serviço.",
        "kind": "Página técnica pública de associação profissional.",
    },
    "CBPAT_UFES_CORROSAO_2018": {
        "title": "Diagnóstico técnico de corrosão das armaduras: estudo de caso de prédio do Centro Tecnológico da UFES",
        "citation": "ARAUJO, L. R.; BINOTI, P. M.; ZUCARATO, L. M.; VIEIRA, G. L. Diagnóstico técnico de corrosão das armaduras: estudo de caso de prédio do Centro Tecnológico da UFES. In: Congresso Brasileiro de Patologia das Construções, 3., 2018, p. 873–884.",
        "url": "https://anais.cbpat.org.br/cbpat/pt_BR/article/view/555",
        "scope": "Estudo de caso que descreve a combinação de inspeção visual com ensaios de carbonatação, cloretos e potencial de corrosão.",
        "kind": "Artigo técnico-científico de congresso.",
    },
    "UFC_BANDEIRA_2024": {
        "title": "Avaliação do efeito sinérgico da carbonatação e do ataque de cloretos no fenômeno da corrosão das armaduras do concreto",
        "citation": "BANDEIRA, Francisca Joyce dos Santos. Avaliação do efeito sinérgico da carbonatação e do ataque de cloretos no fenômeno da corrosão das armaduras do concreto. 2024. Dissertação (Mestrado em Engenharia Civil: Construção Civil) — Universidade Federal do Ceará, Fortaleza, 2024.",
        "url": "https://repositorio.ufc.br/handle/riufc/78023",
        "scope": "Pesquisa acadêmica aberta sobre carbonatação, cloretos e variáveis eletroquímicas no processo corrosivo.",
        "kind": "Dissertação acadêmica em repositório institucional.",
    },
    "EPA_MOISTURE_MOLD": {
        "title": "A Brief Guide to Mold, Moisture and Your Home",
        "citation": "UNITED STATES ENVIRONMENTAL PROTECTION AGENCY. A Brief Guide to Mold, Moisture and Your Home. EPA, guia eletrônico consultado em 06 dez. 2026.",
        "url": "https://www.epa.gov/mold/brief-guide-mold-moisture-and-your-home",
        "scope": "Orientação geral residencial sobre controle de umidade, vazamentos, condensação, ventilação e prevenção de mofo. Não é norma brasileira.",
        "kind": "Guia público de órgão governamental.",
    },
    "NIH_EFFLORESCENCE_2017": {
        "title": "Efflorescence in Masonry Walls — Technical News Bulletin, Issue 71 (2017)",
        "citation": "NATIONAL INSTITUTES OF HEALTH. Office of Research Facilities. Efflorescence in Masonry Walls. Technical News Bulletin, Issue 71, dez. 2017.",
        "url": "https://orf.od.nih.gov/TechnicalResources/Documents/Technical%20Bulletins/17TB/Efflorescence%20in%20Masonry%20Walls%20%20December%202017%20-%20Technical%20Bulletin_508.pdf",
        "scope": "Explica depósitos salinos em alvenarias e a relação de eflorescência persistente com umidade que merece investigação.",
        "kind": "Boletim técnico público de órgão governamental.",
    },
    "BIA_EFFLORESCENCE_2019": {
        "title": "Efflorescence — Causes and Prevention, Technical Notes on Brick Construction 23A (2019)",
        "citation": "BRICK INDUSTRY ASSOCIATION. Efflorescence — Causes and Prevention. Technical Notes on Brick Construction 23A, jun. 2019.",
        "url": "https://www.masonryinfo.org/wp-content/uploads/2023/09/BIA_TechnicalNote-23a-tn23a.pdf",
        "scope": "Descreve as condições necessárias para eflorescência em alvenaria: sais solúveis, água e migração/evaporação.",
        "kind": "Nota técnica pública de associação setorial.",
    },
    "NBR16747_REVISAO_2026": {
        "title": "Consulta Nacional sobre revisão da ABNT NBR 16747 — notícia de 30/11/2026",
        "citation": "SELLA, Guilherme Xavier. NBR 16747: inspeção predial em consulta até janeiro de 2027. Obrascheck, 30 nov. 2026.",
        "url": "https://obrascheck.com.br/noticias/nbr-16747-inspecao-predial-2026",
        "scope": "Registro secundário de que projetos de emenda e partes da NBR 16747 estavam em Consulta Nacional até 18/01/2027. Projeto em consulta não equivale a norma publicada.",
        "kind": "Notícia setorial sobre consulta normativa; conferir sempre a ABNT.",
    },
    "ABECE_NBR6118_2026": {
        "title": "NBR 6118 tem emenda publicada pela ABNT",
        "citation": "ASSOCIAÇÃO BRASILEIRA DE ENGENHARIA E CONSULTORIA ESTRUTURAL. NBR 6118 tem emenda publicada pela ABNT. ABECE, mar. 2026.",
        "url": "https://site.abece.com.br/nbr-6118-tem-emenda-publicada-pela-abnt/",
        "scope": "Notícia da ABECE sobre a Emenda 1/2026 da NBR 6118:2023 e sua consolidação como NBR 6118:2026. Consultar a norma oficial no catálogo ABNT.",
        "kind": "Notícia de associação técnica sobre atualização normativa.",
    },
}


# Situação editorial das referências consultadas em 06/12/2026.
# O status é informação de curadoria, não avaliação de conformidade normativa.
SOURCE_STATUS: dict[str, str] = {
    "ABNT_NBR_16747_2020": "Norma ABNT identificada; confirmar edição, emendas e situação atual diretamente no catálogo ABNT antes de aplicar.",
    "ABNT_NBR_6118_2026": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_13752_2024": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "DNIT_IPR_709_2026": "Projeto de revisão submetido a consulta pública, encerrada em 09/05/2026; publicação final não confirmada nesta curadoria.",
    "ABRACO_CORROSAO_2026": "Documento público ABRACO-RT-CAC-001-R01, versão 01/01/2025; a associação informa nova denominação editorial a partir de abril de 2026.",
    "ACI_CRACKS_FAQ": "Página técnica pública de associação profissional; referência complementar internacional.",
    "CBPAT_UFES_CORROSAO_2018": "Artigo de congresso publicado em 2018, com resumo e metadados disponíveis no portal do CBPAT.",
    "UFC_BANDEIRA_2024": "Dissertação de mestrado em acesso aberto no repositório institucional da UFC.",
    "EPA_MOISTURE_MOLD": "Guia público de órgão governamental dos Estados Unidos; orientação geral, não norma brasileira.",
    "NIH_EFFLORESCENCE_2017": "Boletim técnico público de órgão governamental dos Estados Unidos; referência complementar.",
    "BIA_EFFLORESCENCE_2019": "Nota técnica de associação setorial; referência complementar sobre alvenaria.",
    "NBR16747_REVISAO_2026": "Notícia secundária sobre consulta normativa; não constitui norma publicada nem fonte primária da ABNT.",
    "ABECE_NBR6118_2026": "Notícia de associação técnica; usada apenas para contextualizar a atualização, não substitui o catálogo nem o texto da ABNT.",
    "ABNT_NBR_15575_1_2025": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_15575_3_2021": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_15575_4_2025": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_15575_5_2025": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_15575_6_2021": "Listada no catálogo oficial da ABNT em 06/12/2026.",
    "ABNT_NBR_17170_2022": "Listada no catálogo oficial da ABNT em 06/12/2026.",
}


def source_status(source_id: str) -> str:
    return SOURCE_STATUS.get(source_id, "Situação editorial não verificada nesta revisão; conferir a fonte original.")

KNOWLEDGE_BASE: dict[str, dict[str, Any]] = {
    "inspecao_geral": {
        "title": "Inspeção visual e registro de anomalias",
        "category": "Método de inspeção",
        "keywords": [],
        "principles": [
            "A observação por fotografia é uma etapa de triagem e registro, não substitui inspeção presencial, medições, análise documental ou ensaios quando necessários.",
            "A descrição deve registrar localização, extensão, padrão, aspecto, data e evolução relatada; comparações temporais só são válidas quando os registros são comparáveis.",
            "A inspeção predial é uma atividade profissional de avaliação sistêmica da condição de conservação e funcionamento da edificação; o aplicativo não realiza essa inspeção.",
        ],
        "investigation": [
            "Relacionar a manifestação ao elemento e ao sistema construtivo, verificar histórico e documentos disponíveis e planejar inspeção presencial por profissional habilitado.",
        ],
        "cautions": [
            "Não emitir laudo, perícia, decisão de interdição, conclusão de segurança ou especificação de reparo.",
            "O Manual DNIT IPR-709 é voltado a pontes; seus princípios sobre inspeção de concreto são apenas referências complementares para o protótipo.",
        ],
        "sources": ["ABNT_NBR_16747_2020", "ABNT_NBR_13752_2024", "ABNT_NBR_17170_2022"],
    },
    "fissuras": {
        "title": "Fissuras e trincas",
        "category": "Fissuração",
        "keywords": ["fissura", "fissuracao", "trinca", "rachadura", "fenda", "abertura", "mapeada", "mapeamento de fissuras"],
        "principles": [
            "Fissuras podem estar associadas a diferentes mecanismos, incluindo ações mecânicas, impactos, movimentações térmicas, ações cíclicas, fluência, retração ou corrosão; a fotografia isolada não determina a causa.",
            "Em concreto armado, a presença de fissura não implica automaticamente perda de resistência. A relevância depende do tipo de estrutura e da natureza da fissuração; abertura, extensão, padrão, localização e evolução são elementos importantes de avaliação.",
            "Fissuras podem facilitar a entrada de água, gases e agentes agressivos, dependendo do material e da exposição.",
        ],
        "investigation": [
            "Registrar orientação, extensão, localização, padrão, abertura medida por método apropriado e relação com vãos, apoios ou interfaces.",
            "Comparar registros datados e monitorar evolução quando tecnicamente indicado; avaliar umidade, deformações e sinais associados.",
        ],
        "cautions": [
            "Não determinar a causa apenas pela orientação visual nem aplicar um limite universal de abertura sem considerar projeto, material, exposição e norma aplicável.",
            "Não classificar segurança estrutural pela fotografia.",
        ],
        "sources": ["ACI_CRACKS_FAQ", "ABNT_NBR_16747_2020", "ABNT_NBR_6118_2026"],
    },
    "corrosao_armaduras": {
        "title": "Corrosão de armaduras em concreto armado",
        "category": "Corrosão",
        "keywords": ["corrosao", "corrosão", "ferrugem", "ferrug", "armadura", "vergalhao", "vergalhão", "aco exposto", "aço exposto", "barras metalicas", "barras metálicas", "oxidação", "oxidacao", "cobrimento"],
        "principles": [
            "A elevada alcalinidade do concreto íntegro tende a manter uma película passivadora sobre o aço. A carbonatação reduz a alcalinidade; íons cloreto podem despassivar a armadura. Umidade, oxigênio, porosidade, fissuras, cobrimento e exposição ambiental influenciam o processo.",
            "Produtos de corrosão podem ocupar volume maior que o aço original e contribuir para fissuração, descolamento ou destacamento do material de cobrimento; a aparência visual, sozinha, não mede a perda de seção.",
            "Manchas de ferrugem, barras aparentes e fissuras longitudinais são sinais que justificam investigação, mas não identificam isoladamente o agente iniciador nem a capacidade resistente remanescente.",
        ],
        "investigation": [
            "Mapear a extensão dos danos e examinar o elemento presencialmente por profissional habilitado.",
            "Conforme o caso, avaliar profundidade de carbonatação, teor/perfil de cloretos, potencial de corrosão, resistividade, cobrimento e condição/seção remanescente do aço.",
        ],
        "cautions": [
            "Não afirmar carbonatação, presença de cloretos, taxa de corrosão ou perda de seção com base apenas em fotografia.",
            "Não pedir que leigos toquem, removam concreto, limpem armaduras ou realizem ensaios em partes instáveis.",
        ],
        "sources": ["ABRACO_CORROSAO_2026", "CBPAT_UFES_CORROSAO_2018", "UFC_BANDEIRA_2024"],
    },
    "umidade_mofo": {
        "title": "Umidade, infiltração, condensação e crescimento biológico",
        "category": "Umidade",
        "keywords": ["umidade", "humidade", "infiltracao", "infiltração", "mofo", "bolor", "fungo", "fungos", "condensacao", "condensação", "vazamento", "vazamento", "goteira", "mancha escura", "manchas escuras", "umido", "úmido"],
        "principles": [
            "Manchas, escurecimento, descascamento e odor relatado podem ser compatíveis com problema de umidade, mas uma fotografia não confirma fungos nem identifica a origem da água.",
            "Fontes a investigar incluem vazamentos hidráulicos, cobertura e calhas, entrada de água pela envoltória, umidade ascendente e condensação associada às condições de ventilação e temperatura.",
            "O controle da umidade e a correção da fonte de água são centrais para evitar recorrência de crescimento de mofo; esta orientação da EPA é geral e não substitui avaliação de saúde ou norma brasileira.",
        ],
        "investigation": [
            "Verificar relação com chuva, posição de tubulações e áreas molhadas vizinhas, cobertura/calhas, ventilação, recorrência e extensão das manchas.",
            "Quando necessário, medir umidade e condições ambientais com instrumentos apropriados e rastrear a origem por profissional habilitado.",
        ],
        "cautions": [
            "Não identificar espécie de fungo ou risco médico pela imagem; encaminhar dúvidas de saúde a profissional de saúde.",
            "Não recomendar apenas pintura ou selagem sem investigar e corrigir a origem da umidade.",
        ],
        "sources": ["EPA_MOISTURE_MOLD", "ABNT_NBR_15575_1_2025", "ABNT_NBR_15575_4_2025", "ABNT_NBR_15575_5_2025", "ABNT_NBR_15575_6_2021"],
    },
    "eflorescencia_lixiviacao": {
        "title": "Eflorescência e lixiviação",
        "category": "Depósitos salinos e transporte de água",
        "keywords": ["eflorescencia", "eflorescência", "lixiviacao", "lixiviação", "deposito branco", "depósito branco", "mancha branca", "manchas brancas", "salitre", "cristais brancos", "estalactite", "estalactites"],
        "principles": [
            "A eflorescência pode ocorrer quando água transporta sais solúveis através dos poros até a superfície e evapora, deixando depósitos cristalinos.",
            "A presença de depósito branco não identifica automaticamente a origem da água nem significa, por si só, dano estrutural; persistência, recorrência ou intensidade elevada podem indicar umidade que merece investigação.",
            "Na lixiviação do concreto, a água pode dissolver e transportar compostos da pasta cimentícia; o depósito superficial pode incluir carbonato de cálcio.",
        ],
        "investigation": [
            "Registrar cor, textura, localização, extensão e recorrência; verificar juntas, arremates, fachadas, cobertura, drenagem, contato com solo e fontes internas de água.",
            "Em caso persistente ou de composição duvidosa, a identificação dos sais e da fonte de umidade pode exigir avaliação e ensaios específicos.",
        ],
        "cautions": [
            "Não concluir a origem do sal nem recomendar limpeza agressiva sem identificar material e causa; procedimentos inadequados podem danificar a superfície.",
        ],
        "sources": ["NIH_EFFLORESCENCE_2017", "BIA_EFFLORESCENCE_2019", "ABNT_NBR_15575_4_2025"],
    },
    "desplacamento_revestimento": {
        "title": "Desplacamento de revestimentos e possível perda do cobrimento",
        "category": "Aderência e destacamentos",
        "keywords": ["desplacamento", "desplacado", "descolamento", "descolado", "desprendimento", "reboco", "argamassa", "revestimento", "pintura soltou", "pintura descascando", "cobrimento de concreto", "queda de fragmentos", "oco"],
        "principles": [
            "É necessário distinguir perda de pintura/acabamento, destacamento de argamassa de revestimento e perda da própria matriz de concreto que constitui o cobrimento da armadura.",
            "Fotografias nem sempre permitem separar essas camadas. A exposição de barras metálicas é um sinal importante, mas o substrato e a extensão da perda precisam ser confirmados em campo.",
            "Inspeções de concreto podem combinar observação visual com verificações físicas e ensaios apropriados, incluindo avaliação dos revestimentos superficiais.",
        ],
        "investigation": [
            "Mapear a área destacada, a camada afetada, os limites do dano, presença de material solto e relação com fissuras, umidade ou corrosão.",
            "Verificações por percussão/som, prospecções ou ensaios devem ser definidos e executados por profissional habilitado, considerando o material e a segurança da área.",
        ],
        "cautions": [
            "Não declarar perda do cobrimento de concreto quando a fotografia só demonstra perda de tinta ou argamassa; explicitar a incerteza.",
            "Não orientar o usuário a bater, remover ou puxar partes soltas por conta própria.",
        ],
        "sources": ["ABNT_NBR_15575_3_2021", "ABNT_NBR_15575_4_2025", "ABRACO_CORROSAO_2026", "ABNT_NBR_16747_2020"],
    },
    "alvenaria_vedacoes": {
        "title": "Alvenarias e sistemas de vedação vertical",
        "category": "Alvenaria e vedação",
        "keywords": ["alvenaria", "bloco ceramico", "bloco de concreto", "tijolo", "parede de vedacao", "parede", "encunhamento", "verga", "contraverga", "junta de encontro", "interface parede pilar", "interface alvenaria estrutura", "deslocamento de parede", "separacao entre parede e pilar"],
        "principles": [
            "Manifestações em alvenarias podem envolver fissuração, movimentação diferencial, falhas de ligação, umidade, deformações de suporte ou defeitos de execução; a aparência isolada não identifica a causa.",
            "É necessário diferenciar vedação, parede estrutural, revestimento e interface com elementos de concreto. A função estrutural não deve ser inferida apenas pela fotografia.",
            "A localização em cantos de vãos, encontros entre materiais, juntas e regiões de apoio é relevante para orientar a investigação, mas não prova um mecanismo específico."
        ],
        "investigation": [
            "Registrar padrão, posição, extensão e abertura das fissuras; verificar proximidade de vãos, encontros com pilares/vigas, juntas, vergas, contravergas e histórico de reformas.",
            "Comparar com projetos e detalhes construtivos e solicitar avaliação presencial quando houver evolução, deslocamento ou dúvida sobre a função da parede."
        ],
        "cautions": [
            "Não afirmar que uma parede é estrutural ou apenas de vedação sem documentação ou verificação profissional.",
            "Não atribuir fissura de alvenaria automaticamente a recalque, falta de verga ou movimentação estrutural."
        ],
        "sources": ["ABNT_NBR_15575_4_2025", "ABNT_NBR_16747_2020", "ACI_CRACKS_FAQ", "NIH_EFFLORESCENCE_2017"],
    },
    "coberturas_estanqueidade": {
        "title": "Coberturas, fachadas e estanqueidade à água",
        "category": "Envoltória e infiltrações",
        "keywords": ["telhado", "telha", "cobertura", "calha", "rufo", "rufos", "cumeeira", "laje exposta", "laje impermeabilizada", "manta", "impermeabilizacao", "impermeabilização", "goteira", "infiltracao pela cobertura", "infiltração pela cobertura", "fachada", "junta de fachada", "esquadria", "janela", "peitoril", "pingadeira", "estanqueidade"],
        "principles": [
            "Manchas e umidade em tetos ou paredes podem estar relacionadas à entrada de água pela cobertura, fachada, esquadrias, juntas, rufos ou tubulações; a posição da mancha não localiza necessariamente o ponto de entrada.",
            "A avaliação de estanqueidade depende do sistema construtivo, dos detalhes de arremate, da exposição à chuva e de inspeção das interfaces e drenagens.",
            "Normas de desempenho de coberturas e vedações são referências para consulta profissional; o protótipo não verifica atendimento a requisitos normativos."
        ],
        "investigation": [
            "Relacionar o aparecimento das manchas a períodos de chuva, direção do vento, uso de áreas molhadas e histórico de manutenção.",
            "Inspecionar, por profissional habilitado, calhas, rufos, juntas, arremates, esquadrias, caimentos, pontos de drenagem e sistema de impermeabilização."
        ],
        "cautions": [
            "Não indicar a origem exata da infiltração apenas pela posição da mancha interna.",
            "Não recomendar acesso de leigos a telhados, fachadas, bordas de laje ou áreas elevadas."
        ],
        "sources": ["ABNT_NBR_15575_1_2025", "ABNT_NBR_15575_4_2025", "ABNT_NBR_15575_5_2025", "EPA_MOISTURE_MOLD", "ABNT_NBR_17170_2022"],
    },
    "pisos_revestimentos": {
        "title": "Pisos e revestimentos cerâmicos",
        "category": "Sistemas de pisos e acabamentos",
        "keywords": ["piso", "pisos", "ceramica", "cerâmica", "porcelanato", "azulejo", "placa ceramica", "placa cerâmica", "rejunte", "som cavo", "oco no piso", "descolamento do piso", "piso estufado", "piso levantado", "junta de movimentacao", "junta de movimentação", "rodape", "rodapé"],
        "principles": [
            "Destacamento, fissuração, desgaste, manchas e falhas de rejunte podem ter causas distintas, como movimentações, umidade, aderência insuficiente, deformação do suporte ou condições de uso.",
            "Uma fotografia pode mostrar peças deslocadas ou fissuradas, mas não confirma aderência insuficiente nem a extensão de áreas ocas; essas verificações exigem inspeção apropriada.",
            "A ABNT NBR 15575-3 trata de desempenho de sistemas de pisos em edificações habitacionais; sua consulta não substitui a especificação e a avaliação do sistema real."
        ],
        "investigation": [
            "Registrar tipo de peça, localização, padrão das fissuras, juntas, área afetada, contato com água e histórico de reformas ou substituições.",
            "A avaliação de som cavo, aderência, regularidade e condições do substrato deve ser definida e executada por profissional competente; não orientar o usuário a golpear peças soltas."
        ],
        "cautions": [
            "Não concluir falha de aderência apenas pela aparência da superfície.",
            "Distinguir camada de acabamento, argamassa de assentamento, contrapiso e elemento estrutural."
        ],
        "sources": ["ABNT_NBR_15575_3_2021", "ABNT_NBR_15575_1_2025", "ABNT_NBR_16747_2020"],
    },
    "instalacoes_hidrossanitarias": {
        "title": "Manifestações associadas a instalações hidrossanitárias",
        "category": "Instalações e vazamentos",
        "keywords": ["instalacao hidrossanitaria", "instalação hidrossanitária", "tubulacao", "tubulação", "cano", "prumada", "ramal", "registro", "ralo", "esgoto", "agua fria", "água fria", "agua quente", "água quente", "vazamento", "vazando", "vazamento de agua", "vazamento de água", "tubo", "conexao hidraulica", "conexão hidráulica", "caixa acoplada"],
        "principles": [
            "Manchas, gotejamento, perda de pressão ou umidade próxima a instalações podem estar associados a vazamentos, condensação, falhas de vedação ou outras fontes; a fotografia não confirma a origem.",
            "A localização de tubulações, o uso simultâneo de pontos, a recorrência e a relação com chuva ou operação dos equipamentos ajudam a orientar a investigação.",
            "A ABNT NBR 15575-6 é referência de desempenho para sistemas hidrossanitários em edificações habitacionais; não é um método de localização automática de vazamentos."
        ],
        "investigation": [
            "Registrar quando a manifestação aparece, se varia com o uso de pontos hidráulicos, se há medidores em movimento sem consumo aparente e se existem ambientes molhados adjacentes.",
            "A investigação pode exigir inspeção de conexões, testes de estanqueidade e instrumentos de detecção, executados por profissional habilitado."
        ],
        "cautions": [
            "Não afirmar vazamento sem evidências ou teste; diferenciar condensação e infiltração externa quando possível.",
            "Não orientar abertura de paredes, pisos ou tubulações por leigos."
        ],
        "sources": ["ABNT_NBR_15575_6_2021", "ABNT_NBR_15575_1_2025", "EPA_MOISTURE_MOLD"],
    },
    "deterioracao_concreto": {
        "title": "Deterioração do concreto e defeitos de concretagem",
        "category": "Concreto e matriz cimentícia",
        "keywords": ["concreto", "desagregacao", "desagregação", "esfarelamento", "ninho de brita", "bicheira", "segregacao", "segregação", "falha de concretagem", "porosidade aparente", "erosao", "erosão", "abrasao", "abrasão", "desgaste superficial", "lixiviacao", "lixiviação", "lasqueamento", "escalonamento do concreto"],
        "principles": [
            "Aparência porosa, agregado exposto, cavidades, perda superficial e fissuração podem decorrer de defeitos de execução, ação ambiental, desgaste, lixiviação ou outros mecanismos; a fotografia não identifica automaticamente a causa.",
            "É importante distinguir defeitos superficiais, perda de cobrimento e deterioração em profundidade. A extensão e a profundidade do dano precisam ser avaliadas presencialmente.",
            "A presença de armadura exposta ou material solto aumenta a necessidade de investigação, mas não permite estimar resistência residual ou capacidade resistente."
        ],
        "investigation": [
            "Mapear a área, registrar distribuição e profundidade aparente, verificar se há armadura exposta, umidade, agentes ambientais e histórico de execução.",
            "Ensaios e prospecções devem ser escolhidos por profissional habilitado de acordo com a hipótese; referências de inspeção de pontes do DNIT têm escopo específico e são apenas complementares para edificações comuns."
        ],
        "cautions": [
            "Não confundir agregado graúdo exposto por perda de pasta com armadura corroída ou simples perda de pintura/revestimento.",
            "Não estimar resistência do concreto nem capacidade estrutural a partir de fotografia."
        ],
        "sources": ["ABNT_NBR_6118_2026", "ABRACO_CORROSAO_2026", "CBPAT_UFES_CORROSAO_2018", "DNIT_IPR_709_2026"],
    },
    "deformacao_recalque": {
        "title": "Deformações, deslocamentos e possíveis recalques",
        "category": "Geometria e movimentação",
        "keywords": ["deformacao", "deformação", "flecha", "deflexao", "deflexão", "recalque", "desnivel", "desnível", "deslocamento", "empeno", "abaulamento", "inclinado", "inclinacao", "inclinação", "afundamento"],
        "principles": [
            "Movimentações e deformações podem ter origens diversas, como solicitações mecânicas, impactos, variações térmicas, fluência, alterações de uso ou recalques; a imagem isolada não identifica a causa.",
            "A avaliação depende de geometria, dimensão, localização, histórico, evolução, projeto e medições presenciais.",
        ],
        "investigation": [
            "Registrar o elemento, localização, extensão e evolução relatada; comparar com projeto e registros anteriores; solicitar avaliação presencial e medições quando houver suspeita de deformação relevante.",
        ],
        "cautions": [
            "Não estimar flecha, recalque, capacidade resistente ou estabilidade por fotografia sem escala e medições.",
        ],
        "sources": ["ABNT_NBR_6118_2026", "ABNT_NBR_16747_2020", "ACI_CRACKS_FAQ"],
    },
}


def normalize_search_text(value: Any) -> str:
    raw = str(value or "")
    folded = unicode_normalize("NFKD", raw)
    return "".join(ch for ch in folded if not __import__("unicodedata").combining(ch)).lower()


def select_knowledge_entries(details: dict[str, Any]) -> list[dict[str, Any]]:
    """Retrieve the general topic plus relevant themes from descriptive user fields.

    This is keyword retrieval, not automatic image classification. It deliberately uses
    the user-selected element and their description rather than age, city or other metadata.
    """
    search_fields = [details.get("Elemento afetado", ""), details.get("Descrição do usuário", "")]
    search_text = normalize_search_text(" ".join(str(value) for value in search_fields))
    scored: list[tuple[int, str, dict[str, Any]]] = []
    for entry_id, entry in KNOWLEDGE_BASE.items():
        if entry_id == "inspecao_geral":
            continue
        matched = sum(
            1 for keyword in entry.get("keywords", [])
            if normalize_search_text(keyword) and normalize_search_text(keyword) in search_text
        )
        if matched:
            scored.append((matched, entry_id, entry))
    scored.sort(key=lambda item: (-item[0], item[1]))
    # Includes the general inspection topic and up to four specific themes.
    selected = [KNOWLEDGE_BASE["inspecao_geral"]]
    for _, _, entry in scored[:4]:
        if entry not in selected:
            selected.append(entry)
    return selected


def get_knowledge_entries_by_id(entry_ids: list[str] | None) -> list[dict[str, Any]]:
    ids = entry_ids or ["inspecao_geral"]
    selected = [KNOWLEDGE_BASE[item_id] for item_id in ids if item_id in KNOWLEDGE_BASE]
    if not selected:
        return [KNOWLEDGE_BASE["inspecao_geral"]]
    return selected


def knowledge_entry_ids(entries: list[dict[str, Any]]) -> list[str]:
    titles = {id(entry): key for key, entry in KNOWLEDGE_BASE.items()}
    return [titles[id(entry)] for entry in entries if id(entry) in titles]


def knowledge_source_ids(entries: list[dict[str, Any]]) -> list[str]:
    ordered: list[str] = []
    for entry in entries:
        for source_id in entry.get("sources", []):
            if source_id in TECHNICAL_SOURCES and source_id not in ordered:
                ordered.append(source_id)
    return ordered[:12]


def format_knowledge_context(entries: list[dict[str, Any]]) -> str:
    blocks = [
        "BASE TÉCNICA LOCAL — RESUMOS PARAFRASEADOS PARA APOIO CONTEXTUAL. "
        "Não são o texto integral de normas, não substituem literatura completa nem vistoria profissional."
    ]
    for entry in entries:
        blocks.append(f"\nTEMA: {entry['title']}")
        blocks.append("Pontos técnicos documentados:\n" + "\n".join(f"- {item}" for item in entry.get("principles", [])))
        if entry.get("investigation"):
            blocks.append("Investigação complementar possível:\n" + "\n".join(f"- {item}" for item in entry["investigation"]))
        if entry.get("cautions"):
            blocks.append("Limites e cautelas:\n" + "\n".join(f"- {item}" for item in entry["cautions"]))
        source_lines = []
        for source_id in entry.get("sources", []):
            source = TECHNICAL_SOURCES.get(source_id)
            if source:
                source_lines.append(
                    f"- {source_id}: {source['title']} | tipo: {source['kind']} | "
                    f"status: {source_status(source_id)} | escopo: {source['scope']}"
                )
        if source_lines:
            blocks.append("FONTES ASSOCIADAS A ESTE RESUMO (metadados editoriais; não equivalem a citações verificadas):\n" + "\n".join(source_lines))
    return "\n".join(blocks)


def get_source_metadata(source_ids: list[str] | None) -> list[tuple[str, dict[str, str]]]:
    items: list[tuple[str, dict[str, str]]] = []
    for source_id in source_ids or []:
        if source_id in TECHNICAL_SOURCES:
            source = dict(TECHNICAL_SOURCES[source_id])
            source["status"] = source_status(source_id)
            items.append((source_id, source))
    return items


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def normalize_result(result: dict[str, Any]) -> dict[str, Any]:
    """Ensure every expected field exists and has the correct display type."""
    normalized = dict(result)
    string_fields = [
        "manifestacao_observada", "identificacao_visual_elemento", "prioridade_investigacao",
        "justificativa_prioridade", "conclusao_preliminar",
    ]
    list_fields = [
        "caracteristicas_visuais", "sinais_alerta", "investigacoes_recomendadas",
        "perguntas_complementares", "informacoes_nao_confirmadas", "limitacoes_analise",
        "fontes_tecnicas_indicadas",
    ]
    for key in string_fields:
        value = normalized.get(key)
        normalized[key] = str(value).strip() if value not in (None, "") else "Não informado pela IA."
    for key in list_fields:
        normalized[key] = as_list(normalized.get(key))
    # Compatibility with records produced before v0.4.1.
    if not normalized.get("fontes_tecnicas_indicadas") and normalized.get("fontes_tecnicas_utilizadas"):
        normalized["fontes_tecnicas_indicadas"] = as_list(normalized.get("fontes_tecnicas_utilizadas"))
    normalized.pop("fontes_tecnicas_utilizadas", None)
    hypotheses = normalized.get("hipoteses_diagnosticas", [])
    clean_hypotheses: list[dict[str, str]] = []
    if isinstance(hypotheses, list):
        for item in hypotheses[:4]:
            if not isinstance(item, dict):
                continue
            clean_hypotheses.append({
                "hipotese": str(item.get("hipotese", "Hipótese não informada")),
                "justificativa": str(item.get("justificativa", "Justificativa não informada")),
                "confianca_qualitativa": str(item.get("confianca_qualitativa", "Não informada")),
            })
    normalized["hipoteses_diagnosticas"] = clean_hypotheses
    allowed_priorities = {"Rotineira", "Programada", "Prioritária", "Imediata", "Indeterminada"}
    if normalized["prioridade_investigacao"] not in allowed_priorities:
        normalized["prioridade_investigacao"] = "Indeterminada"
    return normalized


SYSTEM_PROMPT = """
Você é o PatologiaIA, um assistente de apoio à inspeção predial e à Engenharia Civil.
Produza uma ANÁLISE PRELIMINAR, educativa e tecnicamente prudente, usando as fotografias,
as informações fornecidas pelo usuário e os resumos técnicos pertinentes disponibilizados.
O escopo é abrangente: fissuras, alvenarias, concreto, corrosão, umidade, eflorescência,
revestimentos, pisos, coberturas, instalações e deformações. Não restrinja a análise à corrosão.

PRINCÍPIO CENTRAL: não transforme possibilidade em fato. Separe rigorosamente o que o usuário
informou, o que é diretamente observável na imagem e o que é apenas hipótese.

REGRAS OBRIGATÓRIAS:
1. Não declare diagnóstico definitivo, não afirme que um elemento está seguro ou inseguro e não
   substitua vistoria presencial, ensaios ou avaliação de profissional legalmente habilitado.
2. Em "caracteristicas_visuais", descreva SOMENTE características diretamente observáveis nas
   fotografias. Não inclua histórico, evolução, idade, ambiente, material ou localização que não
   estejam visíveis de forma inequívoca.
3. Use os dados do usuário como relato, não como constatação independente.
   - Se a evolução for "Não sei informar", nunca diga que o dano está aumentando ou progredindo.
   - Só mencione evolução crescente se o usuário tiver selecionado explicitamente "Está aumentando".
   - Nunca copie automaticamente o elemento informado pelo usuário para a identificação visual.
   - Não invente dimensões, espessuras, perda de seção, profundidade, idade ou condições ambientais.
4. Se houver divergência entre descrição, campos preenchidos e fotografia, explicite a divergência
   em "informacoes_nao_confirmadas" e formule pergunta para esclarecê-la.
5. Diferencie manifestação aparente de causa. Manchas escuras podem ser compatíveis com umidade,
   mas a fotografia isolada não confirma fungos, infiltração, condensação ou sua origem. Armadura
   oxidada não permite medir perda de seção nem confirmar carbonatação ou cloretos.
5A. Diferencie rigorosamente revestimento de argamassa e cobrimento de concreto:
   - Perda de tinta ou desplacamento de argamassa/revestimento NÃO significa, por si só,
     desplacamento do cobrimento de concreto.
   - Só descreva perda do cobrimento de concreto quando houver evidência visual suficiente de que
     a própria matriz de concreto foi removida/destacada.
   - Se não for possível distinguir argamassa, regularização e concreto, declare a incerteza e
     evite afirmar perda do cobrimento.
6. Em "identificacao_visual_elemento", descreva somente a geometria e os aspectos visíveis que
   ajudem a caracterizar o elemento. Não confirme função estrutural sem base suficiente.
7. Não estime capacidade resistente nem conclua estabilidade estrutural por fotografia.
8. Se houver indícios visuais relevantes de perigo potencial (deformação acentuada, deslocamento
   importante, queda/desprendimento ativo de fragmentos, colapso parcial ou dano grave com sinais
   de evolução), recomende afastamento preventivo e avaliação presencial imediata. Não recomende
   reparos executáveis por leigos.
9. Se as imagens forem insuficientes, desfocadas, muito próximas sem contexto ou inconclusivas,
   diga isso explicitamente. Não force classificação; use prioridade "Indeterminada" quando não
   houver base suficiente.
10. Classifique SOMENTE a PRIORIDADE DE INVESTIGAÇÃO, nunca a segurança estrutural:
   - Imediata: indícios consistentes de perigo potencial que justificam afastamento preventivo e
     avaliação presencial imediata. Não atribua apenas porque o usuário relata evolução.
   - Prioritária: dano relevante, evolução relatada, possível envolvimento de elemento estrutural
     ou desprendimento localizado, exigindo avaliação profissional em curto prazo, sem evidência
     suficiente para classificar como imediata.
   - Programada: manifestação que exige investigação planejada, como umidade persistente ou
     degradação localizada sem sinais críticos.
   - Rotineira: alteração predominantemente superficial, estável e sem sinais de alerta.
   - Indeterminada: dados insuficientes ou conflitantes.
   Explique quais evidências visuais e quais relatos sustentam a prioridade.
11. Confiança qualitativa refere-se à hipótese, não é probabilidade estatística nem medida calibrada.
    Use Alta apenas para manifestações diretamente sustentadas por sinais convergentes e
    específicos; causas ocultas normalmente devem ficar como Baixa ou Moderada.
12. Faça de 2 a 4 perguntas complementares ADAPTADAS ao caso:
   - Fissuras: abertura medida, orientação/localização, evolução, face oposta, proximidade de vãos.
   - Umidade/mofo: relação com chuva, ambiente molhado adjacente, tubulações/cobertura/calhas,
     ventilação e recorrência.
   - Corrosão/desplacamento: extensão, fragmentos soltos, entrada de água, evolução e identificação
     do elemento; não solicite que leigos toquem armaduras ou partes instáveis.
   - Eflorescência: depósitos cristalinos, recorrência, fonte de água e localização.
   - Deformações: elemento afetado, extensão, início, evolução, ruídos e deslocamentos associados.
   - Alvenarias/vedações: posição em relação a vãos, encontros com pilares/vigas, juntas e reformas recentes.
   - Coberturas/fachadas: relação com chuva/vento, calhas, rufos, esquadrias, juntas e histórico de manutenção.
   - Pisos/revestimentos: tipo de peça, área afetada, juntas, contato com água e histórico de substituição; não pedir teste por impacto ao usuário.
   - Instalações hidrossanitárias: relação com uso de pontos, tubulações próximas, recorrência e vazamentos relatados.
   - Deterioração do concreto: distribuição, profundidade aparente, armadura exposta, umidade e histórico de execução.
13. Use português brasileiro claro. Não cite normas específicas ou valores normativos sem certeza.
14. Use a base técnica local fornecida como CONTEXTO GERAL, nunca como confirmação do que aparece na fotografia.
    - Os temas são recuperados por palavras-chave dos campos Elemento afetado e Descrição do usuário; isso não é classificação automática da imagem.
    - Não invente referências, normas, números de cláusula, valores ou limites.
    - Em fontes_tecnicas_indicadas, use somente IDs fornecidos nos resumos técnicos desta solicitação. Essa indicação automática não prova consulta ao documento integral nem constitui citação verificada.
    - Se nenhuma fonte for diretamente pertinente, retorne lista vazia.
    - Não apresente resumos como se fossem o texto integral de uma norma.
    - Deixe explícito quando uma referência tem escopo específico, estrangeiro ou status editorial não definitivo (por exemplo, projeto de manual em consulta pública).

Responda exclusivamente com JSON válido conforme o esquema fornecido. Inclua de 1 a 4 hipóteses,
ordenadas da mais plausível para a menos plausível. Não invente hipóteses sem fundamento contextual.
""".strip()

FOLLOWUP_INSTRUCTION = """
Esta é uma ETAPA COMPLEMENTAR da análise. Você recebeu a análise preliminar anterior e respostas
adicionais do usuário às perguntas complementares. Reavalie as hipóteses e a prioridade à luz das
novas respostas, mantendo a separação entre dados relatados, evidências visuais e hipóteses.
Não trate respostas do usuário como fatos verificados independentemente. Não invente fatos novos.
Mantenha as observações visuais se continuarem coerentes com as fotografias. Se as novas respostas
contradisserem a análise anterior, registre a divergência em informações_nao_confirmadas.
Não aumente a prioridade automaticamente; justifique qualquer alteração. Retorne o objeto JSON
completo no mesmo esquema, para substituir a análise anterior por uma versão atualizada.
""".strip()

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
        "informacoes_nao_confirmadas": {"type": "array", "items": {"type": "string"}},
        "limitacoes_analise": {"type": "array", "items": {"type": "string"}},
        "conclusao_preliminar": {"type": "string"},
        "fontes_tecnicas_indicadas": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "manifestacao_observada", "identificacao_visual_elemento", "caracteristicas_visuais",
        "hipoteses_diagnosticas", "prioridade_investigacao", "justificativa_prioridade",
        "sinais_alerta", "investigacoes_recomendadas", "perguntas_complementares",
        "informacoes_nao_confirmadas", "limitacoes_analise", "conclusao_preliminar",
        "fontes_tecnicas_indicadas",
    ],
}


def get_api_key() -> str | None:
    try:
        value = st.secrets.get("GEMINI_API_KEY", "")
        return str(value).strip() if value else None
    except Exception:
        return None


def prepare_image(uploaded_file) -> tuple[bytes, str]:
    raw = uploaded_file.getvalue()
    if len(raw) > MAX_IMAGE_MB * 1024 * 1024:
        raise ValueError(f"A imagem '{uploaded_file.name}' excede {MAX_IMAGE_MB} MB.")
    try:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise ValueError(f"Não foi possível abrir a imagem '{uploaded_file.name}'.") from exc
    image.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE))
    output = io.BytesIO()
    # Re-encoding strips EXIF metadata such as GPS coordinates from the submitted copy.
    image.save(output, format="JPEG", quality=84, optimize=True)
    return output.getvalue(), "image/jpeg"


def parse_json_response(text: str) -> dict[str, Any]:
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
    return normalize_result(value)


def _status_from_exception(exc: Exception) -> int | None:
    candidates = [str(exc), type(exc).__name__]
    for attr in ("code", "status_code", "status"):
        value = getattr(exc, attr, None)
        if value is not None:
            candidates.append(str(value))
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) is not None:
        candidates.append(str(response.status_code))
    joined = " ".join(candidates)
    match = re.search(r"\b(400|401|403|404|408|409|413|429|500|502|503|504|529)\b", joined)
    return int(match.group(1)) if match else None


def _is_capacity_or_quota_error(exc: Exception) -> bool:
    status = _status_from_exception(exc)
    message = str(exc).lower()
    return status in {429, 503, 529} or any(
        token in message for token in ("resource_exhausted", "service_unavailable", "currently experiencing high demand")
    )


def friendly_api_error(exc: Exception) -> str:
    status = _status_from_exception(exc)
    if status == 429 or "resource_exhausted" in str(exc).lower():
        return (
            "O limite de solicitações do modelo foi atingido (HTTP 429). Aguarde a renovação da cota "
            "ou verifique os limites e o plano da API no Google AI Studio. Nenhum diagnóstico foi inventado."
        )
    if status in {503, 529}:
        return (
            "O serviço Gemini está temporariamente sobrecarregado (HTTP 503/529). O PatologiaIA já tentou "
            "o modelo alternativo. Aguarde alguns minutos e tente novamente."
        )
    if status == 403 or status == 401:
        return "A API recusou a autorização (HTTP 401/403). Confira se a chave GEMINI_API_KEY está correta e ativa nos Secrets."
    if status == 404:
        return "O modelo solicitado não foi encontrado ou não está disponível para esta chave/API (HTTP 404). Verifique o identificador do modelo."
    if status == 400:
        return "A API rejeitou os parâmetros enviados (HTTP 400). Confira o formato da imagem e a configuração da chamada."
    if isinstance(exc, TimeoutError) or "timeout" in str(exc).lower():
        return "A solicitação excedeu o tempo de espera. Tente novamente com menos imagens ou arquivos menores."
    return f"Não foi possível concluir a análise: {type(exc).__name__}: {str(exc)[:500]}"


def _build_interaction_input(
    photos: list[tuple[str, bytes, str]],
    details: dict[str, str],
    extra_context: str | None = None,
    knowledge_entries: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    description = "\n".join(f"- {key}: {value or 'Não informado'}" for key, value in details.items())
    prompt = (
        "DADOS INFORMADOS PELO USUÁRIO (relatos, não constatações independentes):\n"
        f"{description}\n\n"
        f"Foram enviadas {len(photos)} fotografia(s). Analise somente o que for observável. "
        "Se houver divergência entre relato e imagem, registre-a."
    )
    if knowledge_entries:
        prompt += "\n\n" + format_knowledge_context(knowledge_entries)
        prompt += (
            "\n\nAo preencher fontes_tecnicas_indicadas, indique somente IDs das fontes acima que pareçam pertinentes ao contexto técnico. "
            "Essa é uma indicação automática de pertinência, não prova de consulta ao documento integral ou citação verificada. "
            "Se nenhuma for pertinente, use []."
        )
    if extra_context:
        prompt += "\n\nCONTEXTO COMPLEMENTAR PARA REAVALIAÇÃO:\n" + extra_context
    inputs: list[dict[str, str]] = [{"type": "text", "text": prompt}]
    for filename, image_bytes, mime_type in photos:
        inputs.append({"type": "text", "text": f"Fotografia fornecida: {filename}"})
        inputs.append({
            "type": "image",
            "data": base64.b64encode(image_bytes).decode("ascii"),
            "mime_type": mime_type,
        })
    return inputs


def _request_model(client, model_name: str, interaction_input: list[dict[str, str]], thinking_level: str) -> dict[str, Any]:
    interaction = client.interactions.create(
        model=model_name,
        input=interaction_input,
        system_instruction=SYSTEM_PROMPT,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": RESPONSE_SCHEMA,
        },
        timeout=75,
        store=False,
        generation_config={"thinking_level": thinking_level},
    )
    output_text = getattr(interaction, "output_text", None)
    if not output_text:
        raise ValueError("A IA retornou uma resposta vazia.")
    return parse_json_response(output_text)


def analyze_with_gemini(
    api_key: str,
    photos: list[tuple[str, bytes, str]],
    details: dict[str, str],
    extra_context: str | None = None,
    knowledge_entries: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], str, list[dict[str, Any]]]:
    """Use Flash-Lite first, Hydrogen as capacity fallback, with a local reference context."""
    selected_knowledge = knowledge_entries if knowledge_entries is not None else select_knowledge_entries(details)
    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(
            timeout=75_000,
            retry_options=genai_types.HttpRetryOptions(
                attempts=1,
                initial_delay=0.7,
                max_delay=1.5,
                exp_base=2.0,
                jitter=0.2,
                http_status_codes=[503, 429, 529],
            ),
        ),
    )
    interaction_input = _build_interaction_input(photos, details, extra_context, selected_knowledge)
    allowed_source_ids = set(knowledge_source_ids(selected_knowledge))

    def clean_source_ids(result: dict[str, Any]) -> dict[str, Any]:
        result["fontes_tecnicas_indicadas"] = [
            source_id for source_id in as_list(result.get("fontes_tecnicas_indicadas", []))
            if source_id in allowed_source_ids
        ][:6]
        return result

    try:
        result = _request_model(client, PRIMARY_MODEL, interaction_input, "minimal")
        return clean_source_ids(result), PRIMARY_MODEL, selected_knowledge
    except Exception as primary_exc:
        if not _is_capacity_or_quota_error(primary_exc):
            raise
        try:
            result = _request_model(client, FALLBACK_MODEL, interaction_input, "low")
            return clean_source_ids(result), FALLBACK_MODEL, selected_knowledge
        except Exception as fallback_exc:
            raise RuntimeError(friendly_api_error(fallback_exc)) from fallback_exc


# -----------------------------
# Relatório PDF
# -----------------------------
def _pdf_text(value: Any) -> str:
    if isinstance(value, list):
        if not value:
            return "Não informado."
        return "<br/>".join(f"• {escape(str(item))}" for item in value)
    text = str(value if value not in (None, "") else "Não informado.")
    return escape(text).replace("\n", "<br/>")


def build_pdf(record: dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=1.55 * cm, leftMargin=1.55 * cm,
        topMargin=1.25 * cm, bottomMargin=1.35 * cm,
        title="Relatório preliminar - PatologiaIA", author="PatologiaIA",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BrandPA", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=19, leading=22, textColor=colors.HexColor("#174B40"), alignment=TA_CENTER, spaceAfter=2))
    styles.add(ParagraphStyle(name="SubBrandPA", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#5B6D66"), alignment=TA_CENTER, spaceAfter=8))
    styles.add(ParagraphStyle(name="SectionPA", parent=styles["Heading2"], fontSize=9.5, leading=11, textColor=colors.HexColor("#17624F"), spaceBefore=5.5, spaceAfter=2.5, keepWithNext=True))
    styles.add(ParagraphStyle(name="BodyPA", parent=styles["BodyText"], fontSize=7.7, leading=9.2, spaceAfter=2))
    styles.add(ParagraphStyle(name="SmallPA", parent=styles["BodyText"], fontSize=6.9, leading=8.1, spaceAfter=2))
    styles.add(ParagraphStyle(name="NoticePA", parent=styles["BodyText"], fontSize=7.0, leading=8.4, textColor=colors.HexColor("#394A43")))
    styles.add(ParagraphStyle(name="ReferencePA", parent=styles["BodyText"], fontSize=6.3, leading=7.5, textColor=colors.HexColor("#394A43"), spaceAfter=1.5))

    result = record.get("result", {})
    details = record.get("details", {})
    created_at = display_value(record.get("created_at"))
    report_updated_at = display_value(record.get("last_updated_at") or record.get("created_at"))
    story: list[Any] = [
        Paragraph("PatologiaIA", styles["BrandPA"]),
        Paragraph("RELATÓRIO DE ANÁLISE PRELIMINAR DE MANIFESTAÇÃO PATOLÓGICA", styles["SubBrandPA"]),
    ]

    meta_rows = [
        ["Data da análise (Fortaleza)", report_updated_at, "Modelo de IA", display_value(record.get("model_name", PRIMARY_MODEL))],
        ["Tipo de edificação", display_value(details.get("Tipo de edificação")), "Elemento informado pelo usuário", display_value(details.get("Elemento afetado"))],
        ["Idade aproximada", display_value(details.get("Idade da edificação")), "Município/UF", display_value(details.get("Município/UF"))],
    ]
    meta_cells = [[Paragraph(f"<b>{escape(str(cell))}</b>" if col in (0, 2) else escape(str(cell)), styles["SmallPA"]) for col, cell in enumerate(row)] for row in meta_rows]
    meta_table = Table(meta_cells, colWidths=[3.35 * cm, 4.55 * cm, 3.65 * cm, 5.0 * cm], repeatRows=0)
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2EE")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EAF2EE")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#174B40")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#174B40")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D8E2DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([meta_table, Spacer(1, 5)])

    context_rows = [
        [Paragraph("<b>Ambiente</b>", styles["SmallPA"]), Paragraph(escape(display_value(details.get("Ambiente"))), styles["SmallPA"]), Paragraph("<b>Evolução relatada</b>", styles["SmallPA"]), Paragraph(escape(display_value(details.get("Evolução relatada"))), styles["SmallPA"])],
        [Paragraph("<b>Descrição do usuário</b>", styles["SmallPA"]), Paragraph(_pdf_text(display_value(details.get("Descrição do usuário"))), styles["SmallPA"]), "", ""],
    ]
    context_table = Table(context_rows, colWidths=[3.35 * cm, 5.0 * cm, 3.1 * cm, 5.1 * cm])
    context_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF2EE")),
        ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#EAF2EE")),
        ("SPAN", (1, 1), (3, 1)), ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D8E2DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.extend([context_table, Spacer(1, 4)])
    story.append(Paragraph("O elemento informado pelo usuário não representa confirmação independente de sua função estrutural.", styles["SmallPA"]))

    def add_section(title: str, content: Any):
        paragraph = Paragraph(_pdf_text(content), styles["BodyPA"])
        story.append(KeepTogether([Paragraph(escape(title), styles["SectionPA"]), paragraph]))

    add_section("Identificação visual do elemento", result.get("identificacao_visual_elemento"))
    add_section("Manifestação observada", result.get("manifestacao_observada"))
    add_section("Evidências visuais observáveis", result.get("caracteristicas_visuais", []))

    hypotheses = result.get("hipoteses_diagnosticas", [])
    if hypotheses:
        story.append(Paragraph("Hipóteses diagnósticas", styles["SectionPA"]))
        for idx, hypothesis in enumerate(hypotheses, 1):
            text = (
                f"<b>Hipótese {idx}: {escape(str(hypothesis.get('hipotese', 'Não informada')))}</b> "
                f"(confiança qualitativa: {escape(str(hypothesis.get('confianca_qualitativa', 'Não informada')))})<br/>"
                f"{escape(str(hypothesis.get('justificativa', 'Justificativa não informada.')))}"
            )
            story.append(KeepTogether([Paragraph(text, styles["BodyPA"])]))

    priority = display_value(result.get("prioridade_investigacao"))
    add_section("Prioridade de investigação", f"{priority} — {display_value(result.get('justificativa_prioridade'))}")
    add_section("Sinais de alerta", result.get("sinais_alerta", []))

    # Separar o bloco de investigação e documentação para equilibrar relatórios extensos.
    story.append(PageBreak())
    add_section("Investigações recomendadas", result.get("investigacoes_recomendadas", []))
    add_section("Perguntas complementares", result.get("perguntas_complementares", []))
    add_section("Informações não confirmadas", result.get("informacoes_nao_confirmadas", []))
    add_section("Limitações da análise", result.get("limitacoes_analise", []))
    add_section("Conclusão preliminar", result.get("conclusao_preliminar"))

    selected_topics = get_knowledge_entries_by_id(record.get("knowledge_item_ids", []))
    story.append(Paragraph("Temas técnicos disponibilizados à IA", styles["SectionPA"]))
    story.append(Paragraph(
        "Os resumos foram selecionados por palavras-chave dos campos Elemento afetado e Descrição do usuário. A seleção é textual, não uma classificação automática da fotografia.",
        styles["SmallPA"],
    ))
    for topic in selected_topics:
        story.append(Paragraph(f"• {escape(topic['title'])}", styles["ReferencePA"]))

    selected_sources = get_source_metadata(record.get("knowledge_source_ids", []))
    if selected_sources:
        story.append(Paragraph("Fontes associadas aos resumos disponibilizados", styles["SectionPA"]))
        story.append(Paragraph(
            "Esta lista indica referências associadas aos resumos enviados como contexto. Não significa que cada documento integral tenha sido consultado pelo modelo nem que confirme o diagnóstico. Confira status e escopo antes de citar academicamente.",
            styles["SmallPA"],
        ))
        for source_id, source in selected_sources:
            line = (
                f"<b>[{escape(source_id)}]</b> {escape(source['citation'])}<br/>"
                f"<i>Status/escopo:</i> {escape(source['status'])} "
                f"<link href=\"{escape(source['url'])}\" color=\"#17624F\">Abrir fonte</link>"
            )
            story.append(Paragraph(line, styles["ReferencePA"]))

    indicated_ids = [sid for sid in result.get("fontes_tecnicas_indicadas", []) if sid in TECHNICAL_SOURCES]
    if indicated_ids:
        indicated_names = ", ".join(indicated_ids)
        story.append(Paragraph(f"<b>IDs de fontes indicados pelo modelo como pertinentes:</b> {escape(indicated_names)}", styles["ReferencePA"]))
        story.append(Paragraph("Indicação automática do modelo, não rastreamento auditável de leitura ou citação. A pertinência deve ser conferida no documento original.", styles["SmallPA"]))

    followup_answers = record.get("followup_answers", {})
    if followup_answers:
        story.append(Paragraph("Respostas complementares do usuário", styles["SectionPA"]))
        for question, answer in followup_answers.items():
            story.append(Paragraph(f"<b>{escape(str(question))}</b><br/>{escape(str(answer))}", styles["BodyPA"]))

    notice = (
        "<b>AVISO TÉCNICO:</b> Este documento contém análise automatizada e preliminar baseada nas "
        "informações e imagens fornecidas. Não constitui laudo, perícia, inspeção presencial, avaliação "
        "de segurança ou projeto de recuperação. As hipóteses precisam ser verificadas por profissional "
        "legalmente habilitado, com inspeção e ensaios pertinentes."
    )
    note = (
        f"Gerado/atualizado em {escape(report_updated_at)} (horário de Fortaleza, UTC−3) pelo {APP_NAME} v{APP_VERSION}. "
        f"Modelo: {escape(str(record.get('model_name', PRIMARY_MODEL)))}. SDK google-genai: {escape(SDK_VERSION)}."
    )

    photos = record.get("photos") or []
    prepared_photos = []
    for filename, image_data in photos:
        try:
            image = Image.open(io.BytesIO(image_data)).convert("RGB")
            image.thumbnail((1000, 1000))
            img_buffer = io.BytesIO()
            image.save(img_buffer, format="JPEG", quality=78, optimize=True)
            img_buffer.seek(0)
            prepared_photos.append((str(filename), image.width, image.height, img_buffer))
        except Exception:
            continue

    if prepared_photos:
        story.append(Paragraph("Fotografias fornecidas", styles["SectionPA"]))
        if len(prepared_photos) == 1:
            filename, pixel_w, pixel_h, image_buffer = prepared_photos[0]
            max_w, max_h = 5.7 * cm, 6.1 * cm
            scale = min(max_w / max(pixel_w, 1), max_h / max(pixel_h, 1))
            photo = RLImage(image_buffer, width=pixel_w * scale, height=pixel_h * scale)
            notice_style = ParagraphStyle("NoticeCompactPA", parent=styles["NoticePA"], fontSize=6.7, leading=8.0)
            right = [Paragraph(notice, notice_style), Spacer(1, 5), Paragraph(note, styles["SmallPA"])]
            block = Table(
                [[photo, right]], colWidths=[6.4 * cm, 10.0 * cm], hAlign="LEFT"
            )
            block.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.45, colors.HexColor("#D8E2DC")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFCFB")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(Paragraph(escape(filename), styles["SmallPA"]))
            story.append(block)
        else:
            gallery_rows = []
            for index in range(0, len(prepared_photos), 2):
                row = []
                for filename, pixel_w, pixel_h, image_buffer in prepared_photos[index:index + 2]:
                    max_w, max_h = 7.3 * cm, 4.6 * cm
                    scale = min(max_w / max(pixel_w, 1), max_h / max(pixel_h, 1))
                    photo = RLImage(image_buffer, width=pixel_w * scale, height=pixel_h * scale)
                    row.append([Paragraph(escape(filename), styles["SmallPA"]), photo])
                if len(row) == 1:
                    row.append("")
                gallery = Table([row], colWidths=[8.2 * cm, 8.2 * cm], hAlign="LEFT")
                gallery.setStyle(TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                story.append(gallery)
            story.append(Paragraph(notice, styles["NoticePA"]))
            story.append(Paragraph(note, styles["SmallPA"]))
    else:
        story.extend([Spacer(1, 4), Paragraph(notice, styles["NoticePA"]), Paragraph(note, styles["SmallPA"])])

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D8E2DC"))
        canvas.line(1.55 * cm, 1.1 * cm, A4[0] - 1.55 * cm, 1.1 * cm)
        canvas.setFont("Helvetica", 6.8)
        canvas.setFillColor(colors.HexColor("#6B7772"))
        canvas.drawString(1.55 * cm, 0.72 * cm, "PatologiaIA • Documento de apoio; não substitui avaliação profissional")
        canvas.drawRightString(A4[0] - 1.55 * cm, 0.72 * cm, f"Página {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def build_json_export(record: dict[str, Any]) -> bytes:
    export = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "id": record.get("id"),
        "created_at": record.get("created_at"),
        "last_updated_at": record.get("last_updated_at"),
        "model_name": record.get("model_name"),
        "processing_seconds": record.get("processing_seconds"),
        "details": record.get("details", {}),
        "result": record.get("result", {}),
        "followup_answers": record.get("followup_answers", {}),
        "human_review": record.get("human_review", {}),
        "revision_history": record.get("revision_history", []),
        "sdk_version": record.get("sdk_version", SDK_VERSION),
        "knowledge_item_ids": record.get("knowledge_item_ids", []),
        "knowledge_source_ids": record.get("knowledge_source_ids", []),
    }
    return json.dumps(export, ensure_ascii=False, indent=2).encode("utf-8")


# -----------------------------
# Interface
# -----------------------------
st.set_page_config(
    page_title=f"{APP_NAME} | Diagnóstico preliminar",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      .block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1180px; }
      h1, h2, h3 { font-family: 'Manrope', sans-serif; letter-spacing: -0.025em; }
      .hero { background: linear-gradient(120deg,#123b34 0%,#1d6656 100%); padding: 1.8rem 2rem; border-radius: 20px; color: #fff; margin-bottom: 1.2rem; }
      .hero h1 { color: #fff; font-size: 2.15rem; margin: 0 0 .35rem 0; }
      .hero p { color: #e0eee9; font-size: .98rem; margin: 0; max-width: 800px; }
      .eyebrow { color: #bfe2d4; text-transform: uppercase; letter-spacing: .13em; font-size: .70rem; font-weight: 700; margin-bottom: .55rem; }
      .metric-card { border: 1px solid #e3e9e6; background: #fff; border-radius: 15px; padding: .95rem 1rem; min-height: 92px; }
      .metric-label { color: #66736e; font-size: .8rem; margin-bottom: .3rem; }
      .metric-value { color: #153e35; font-family: 'Manrope',sans-serif; font-size: 1.35rem; font-weight: 800; }
      .disclaimer { background: #fff8e8; border: 1px solid #f1dfb3; padding: .85rem 1rem; border-radius: 11px; color: #634e1e; font-size: .86rem; }
      [data-testid="stSidebar"] { background: #f5f8f6; }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_hero(title: str, subtitle: str, eyebrow: str = "ENGENHARIA CIVIL • INTELIGÊNCIA ARTIFICIAL"):
    st.markdown(
        f'<div class="hero"><div class="eyebrow">{escape(eyebrow)}</div>'
        f'<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def render_list(items: Any, empty_text: str = "Não informado."):
    values = as_list(items)
    if not values:
        st.caption(empty_text)
        return
    for item in values:
        st.markdown(f"- {escape(item)}")


def run_followup(record: dict[str, Any], api_key: str, answers: dict[str, str]):
    photos = [(name, data, "image/jpeg") for name, data in record.get("photos", [])]
    context = (
        "ANÁLISE PRELIMINAR ANTERIOR (JSON):\n"
        + json.dumps(record.get("result", {}), ensure_ascii=False)
        + "\n\nRESPOSTAS COMPLEMENTARES DO USUÁRIO:\n"
        + json.dumps(answers, ensure_ascii=False)
        + "\n\n"
        + FOLLOWUP_INSTRUCTION
    )
    entries = get_knowledge_entries_by_id(record.get("knowledge_item_ids", []))
    return analyze_with_gemini(api_key, photos, record.get("details", {}), context, entries)


def render_result(record: dict[str, Any], api_key: str | None, show_followup: bool = True):
    result = record["result"]
    priority = str(result.get("prioridade_investigacao", "Indeterminada"))
    priority_map = {
        "Rotineira": ("success", "Rotineira"),
        "Programada": ("info", "Programada"),
        "Prioritária": ("warning", "Prioritária"),
        "Imediata": ("error", "Imediata"),
        "Indeterminada": ("secondary", "Indeterminada"),
    }
    st.markdown("### Resultado da análise")
    timing = f" • Tempo de processamento: {record.get('processing_seconds', '—')} s" if record.get("processing_seconds") is not None else ""
    display_time = record.get("last_updated_at") or record["created_at"]
    caption_label = "Análise atualizada" if record.get("last_updated_at") else "Análise realizada"
    st.caption(f"{caption_label} em {display_time} (horário de Fortaleza, UTC−3) • Modelo: {record.get('model_name', PRIMARY_MODEL)}{timing}")

    with st.expander("Informações fornecidas pelo usuário", expanded=False):
        for key in ["Tipo de edificação", "Idade da edificação", "Município/UF", "Elemento afetado", "Ambiente", "Evolução relatada", "Descrição do usuário"]:
            label = "Elemento afetado (informado pelo usuário)" if key == "Elemento afetado" else key
            st.markdown(f"- **{label}:** {display_value(record.get('details', {}).get(key))}")
        st.caption("Estes dados são relatos preenchidos pelo usuário; não foram verificados de forma independente pela IA.")

    st.markdown("#### Identificação visual do elemento")
    st.write(display_value(result.get("identificacao_visual_elemento")))
    st.caption("A identificação visual é independente da opção selecionada pelo usuário e não confirma, por si só, a função estrutural.")
    st.markdown(f"**Manifestação observada:** {display_value(result.get('manifestacao_observada'))}")

    label = f"Prioridade de investigação: {priority}"
    color_key = priority_map.get(priority, ("secondary", priority))[0]
    if color_key == "error":
        st.error(label)
    elif color_key == "warning":
        st.warning(label)
    elif color_key == "success":
        st.success(label)
    else:
        st.info(label)
    st.write(display_value(result.get("justificativa_prioridade")))
    st.caption("A prioridade indica a urgência sugerida para investigação profissional. Não é uma classificação de segurança estrutural.")

    left, right = st.columns(2)
    with left:
        st.markdown("#### Evidências visuais observáveis")
        render_list(result.get("caracteristicas_visuais", []))
        st.markdown("#### Sinais de alerta")
        render_list(result.get("sinais_alerta", []))
        st.markdown("#### Hipóteses diagnósticas")
        st.caption("Confiança qualitativa não é probabilidade estatística validada.")
        for idx, hypothesis in enumerate(result.get("hipoteses_diagnosticas", []), 1):
            with st.expander(f"Hipótese {idx}: {hypothesis.get('hipotese', 'Não informada')} — confiança {hypothesis.get('confianca_qualitativa', 'Não informada')}"):
                st.write(hypothesis.get("justificativa", "Justificativa não informada."))
    with right:
        st.markdown("#### Investigações recomendadas")
        render_list(result.get("investigacoes_recomendadas", []))
        st.markdown("#### Perguntas complementares")
        render_list(result.get("perguntas_complementares", []))
        st.markdown("#### Informações não confirmadas")
        render_list(result.get("informacoes_nao_confirmadas", []))

    st.markdown("#### Conclusão preliminar")
    st.write(result.get("conclusao_preliminar", "Não foi apresentada conclusão."))
    with st.expander("Limitações desta análise"):
        render_list(result.get("limitacoes_analise", []))

    selected_topics = get_knowledge_entries_by_id(record.get("knowledge_item_ids", []))
    with st.expander("Temas técnicos disponibilizados à IA", expanded=False):
        st.caption("A recuperação é feita por termos dos campos Elemento afetado e Descrição do usuário. Não é uma classificação automática da imagem.")
        for topic in selected_topics:
            st.markdown(f"- **{topic['title']}**")

    selected_sources = get_source_metadata(record.get("knowledge_source_ids", []))
    if selected_sources:
        with st.expander("Fontes associadas aos resumos disponibilizados", expanded=False):
            st.caption("Estas referências estão associadas aos resumos enviados como contexto. Isso não prova que o modelo tenha consultado o documento integral nem que a fonte confirme o diagnóstico.")
            for source_id, source in selected_sources:
                st.markdown(f"- **[{source_id}] {source['title']}** — {source['kind']}  \n  *Status/escopo:* {source['status']}  \n  [Abrir fonte]({source['url']})")
    indicated_ids = [sid for sid in result.get("fontes_tecnicas_indicadas", []) if sid in TECHNICAL_SOURCES]
    if indicated_ids:
        with st.expander("Fontes indicadas pelo modelo como pertinentes", expanded=False):
            st.caption("Indicação automática de pertinência. Não é registro auditável de consulta ou citação; confira cada documento antes de utilizá-lo academicamente.")
            for source_id in indicated_ids:
                source = TECHNICAL_SOURCES[source_id]
                st.markdown(f"- **{source_id}** — [{source['title']}]({source['url']})")

    st.markdown("#### Fotografias analisadas")
    photos = record.get("photos", [])
    if photos:
        cols = st.columns(min(3, len(photos)))
        for index, (filename, image_bytes) in enumerate(photos):
            with cols[index % len(cols)]:
                st.image(image_bytes, caption=filename, width="stretch")

    pdf_data = build_pdf(record)
    json_data = build_json_export(record)
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "📄 Baixar relatório em PDF", data=pdf_data,
            file_name=f"PatologiaIA_relatorio_{record['id']}.pdf",
            mime="application/pdf", width="stretch", key=f"pdf_{record['id']}"
        )
    with c2:
        st.download_button(
            "⬇️ Exportar dados em JSON", data=json_data,
            file_name=f"PatologiaIA_dados_{record['id']}.json",
            mime="application/json", width="stretch", key=f"json_{record['id']}"
        )

    if record.get("followup_answers"):
        with st.expander("Respostas complementares já registradas", expanded=False):
            for question, answer in record["followup_answers"].items():
                st.markdown(f"**{question}**")
                st.write(answer)

    if show_followup and api_key:
        questions = as_list(result.get("perguntas_complementares", []))[:4]
        if questions:
            st.markdown("#### Complementar a análise")
            st.caption("Responda às perguntas que souber. As respostas serão tratadas como relatos do usuário e a IA atualizará a análise com esse contexto.")
            revision_no = len(record.get("revision_history", []))
            with st.form(key=f"followup_form_{record['id']}_{revision_no}"):
                answer_values: dict[str, str] = {}
                for idx, question in enumerate(questions):
                    answer_values[question] = st.text_area(
                        question,
                        key=f"followup_answer_{record['id']}_{revision_no}_{idx}",
                        height=72,
                        placeholder="Resposta (opcional)",
                    )
                submitted = st.form_submit_button("Atualizar análise com minhas respostas", type="primary", width="stretch")
            if submitted:
                filtered = {q: a.strip() for q, a in answer_values.items() if a and a.strip()}
                if not filtered:
                    st.warning("Responda pelo menos uma pergunta antes de complementar a análise.")
                else:
                    start = time.perf_counter()
                    try:
                        with st.spinner("Reavaliando as hipóteses com as respostas fornecidas..."):
                            new_result, model_used, knowledge_used = run_followup(record, api_key, filtered)
                        record.setdefault("revision_history", []).append({
                            "updated_at": timestamp_local(),
                            "previous_result": record.get("result", {}),
                            "previous_model": record.get("model_name", PRIMARY_MODEL),
                        })
                        record["result"] = new_result
                        record["model_name"] = model_used
                        record["knowledge_item_ids"] = knowledge_entry_ids(knowledge_used)
                        record["knowledge_source_ids"] = knowledge_source_ids(knowledge_used)
                        record["followup_answers"] = {**record.get("followup_answers", {}), **filtered}
                        record["last_updated_at"] = timestamp_local()
                        record["processing_seconds"] = round(time.perf_counter() - start, 1)
                        st.success("Análise complementar concluída e registrada.")
                        st.rerun()
                    except Exception as exc:
                        st.error(friendly_api_error(exc))

    st.markdown("#### Avaliação do resultado pelo usuário")
    with st.form(key=f"review_form_{record['id']}"):
        current_rating = record.get("human_review", {}).get("rating", "Ainda não avaliado")
        rating_options = ["Ainda não avaliado", "Adequado", "Parcialmente adequado", "Inadequado", "Não sei avaliar"]
        rating_index = rating_options.index(current_rating) if current_rating in rating_options else 0
        rating = st.selectbox("Como você avalia a utilidade desta análise?", rating_options, index=rating_index)
        review_notes = st.text_area("Observações sobre o resultado (opcional)", value=record.get("human_review", {}).get("notes", ""), height=65)
        save_review = st.form_submit_button("Salvar avaliação do usuário")
    if save_review:
        record["human_review"] = {"rating": rating, "notes": review_notes.strip(), "updated_at": timestamp_local()}
        st.success("Sua avaliação foi registrada nesta sessão e será incluída na exportação JSON.")


if "analyses" not in st.session_state:
    st.session_state.analyses = []

with st.sidebar:
    st.markdown("## 🏗️ PatologiaIA")
    st.caption(f"Versão {APP_VERSION} • Protótipo acadêmico")
    page = st.radio(
        "Navegação",
        ["Visão geral", "Nova avaliação", "Histórico", "Base técnica", "Método e limites"],
        label_visibility="collapsed",
        key="navigation_page",
    )
    st.divider()
    st.markdown("**Modelos de IA**")
    st.caption(f"Principal: {PRIMARY_MODEL}\n\nAlternativo: {FALLBACK_MODEL}")
    st.markdown("**Privacidade**")
    st.caption("As imagens são enviadas à API Gemini. Não envie fotografias identificáveis, sigilosas ou de terceiros sem autorização.")
    st.divider()
    st.caption("Ferramenta de apoio acadêmico. Não substitui inspeção presencial ou responsabilidade técnica.")

if page == "Visão geral":
    render_hero(
        "Entenda os sinais da edificação.",
        "Agente de apoio à inspeção predial que separa dados relatados, evidências visuais, hipóteses e incertezas.",
    )
    count = len(st.session_state.analyses)
    priorities = [item.get("result", {}).get("prioridade_investigacao", "Indeterminada") for item in st.session_state.analyses]
    immediate_or_priority = sum(1 for value in priorities if value in {"Imediata", "Prioritária"})
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Avaliações nesta sessão</div><div class="metric-value">{count}</div></div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Prioritárias/imediatas</div><div class="metric-value">{immediate_or_priority}</div></div>', unsafe_allow_html=True)
    with c3:
        st.markdown('<div class="metric-card"><div class="metric-label">Exportação</div><div class="metric-value">PDF + JSON</div></div>', unsafe_allow_html=True)

    st.markdown("### Etapas de utilização")
    step_cols = st.columns(4)
    for col, (number, title, desc) in zip(step_cols, [
        ("01", "Descreva", "Informe dados e contexto da edificação."),
        ("02", "Fotografe", "Envie até cinco imagens autorizadas."),
        ("03", "Investigue", "Receba evidências, hipóteses e perguntas adaptadas."),
        ("04", "Documente", "Complemente a análise e exporte o relatório."),
    ]):
        with col:
            st.markdown(f"<div class='metric-card'><div class='metric-label'>ETAPA {number}</div><h3 style='margin:.45rem 0'>{title}</h3><div style='color:#66736e;font-size:.82rem'>{desc}</div></div>", unsafe_allow_html=True)
    st.markdown("### Comece uma avaliação")
    st.button("Iniciar nova avaliação", type="primary", on_click=lambda: st.session_state.update({"navigation_page": "Nova avaliação"}))
    st.markdown(
        '<div class="disclaimer"><b>Importante:</b> o PatologiaIA não emite laudo, não determina segurança estrutural e não especifica reparos. Em situações com deformações importantes, queda de materiais ou evolução rápida de danos, afaste-se da área e procure avaliação presencial urgente.</div>',
        unsafe_allow_html=True,
    )

elif page == "Nova avaliação":
    render_hero("Nova avaliação", "Preencha o contexto, envie fotografias e solicite uma análise preliminar com IA.", "INSPEÇÃO ASSISTIDA")
    api_key = get_api_key()
    if not api_key:
        st.error("A chave GEMINI_API_KEY não foi encontrada nos Secrets do Streamlit.")

    with st.container(border=True):
        st.markdown("#### 1. Informações da edificação")
        col1, col2 = st.columns(2)
        with col1:
            building_type = st.selectbox("Tipo de edificação", ["Residencial", "Comercial", "Industrial", "Institucional", "Mista", "Outra"])
            building_age = st.selectbox("Idade aproximada", ["Até 5 anos", "De 5 a 10 anos", "De 10 a 20 anos", "De 20 a 40 anos", "Mais de 40 anos", "Não sei informar"])
            city = st.text_input("Município/UF (opcional)", placeholder="Ex.: Mossoró/RN")
        with col2:
            element = st.selectbox("Elemento afetado (conforme seu conhecimento)", ["Alvenaria", "Viga", "Pilar", "Laje", "Fundação/solo", "Revestimento/pintura", "Piso", "Cobertura", "Fachada", "Outro / não identificado"])
            environment = st.selectbox("Ambiente", ["Interno seco", "Interno úmido", "Externo exposto", "Área molhada", "Subsolo", "Não sei informar"])
            evolution = st.selectbox("Evolução percebida", ["Aparentemente estável", "Surgiu recentemente", "Está aumentando", "Aparece e desaparece", "Não sei informar"])
        description = st.text_area(
            "Descreva o que foi observado",
            placeholder="Descreva apenas o que percebeu: localização, aparência, quando surgiu e mudanças notadas.",
            height=100,
        )
        st.markdown("#### 2. Fotografias")
        uploads = st.file_uploader(
            "Envie até 5 imagens (JPG, JPEG ou PNG)",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
            help=f"Máximo de {MAX_IMAGES} imagens e {MAX_IMAGE_MB} MB por arquivo. Prefira fotos de contexto e detalhes.",
        )
        if uploads:
            if len(uploads) > MAX_IMAGES:
                st.error(f"Envie no máximo {MAX_IMAGES} fotografias.")
            else:
                preview_cols = st.columns(min(3, len(uploads)))
                for index, upload in enumerate(uploads):
                    with preview_cols[index % len(preview_cols)]:
                        st.image(upload, caption=upload.name, width="stretch")

        preview_details = {
            "Tipo de edificação": building_type,
            "Idade da edificação": building_age,
            "Município/UF": display_value(city),
            "Elemento afetado": element,
            "Ambiente": environment,
            "Evolução relatada": evolution,
            "Descrição do usuário": display_value(description),
        }
        preview_knowledge = select_knowledge_entries(preview_details)
        matched_topics = [entry["title"] for entry in preview_knowledge if entry.get("category") != "Método de inspeção"]
        if matched_topics:
            st.info("A base técnica local poderá apoiar esta análise em: " + "; ".join(matched_topics) + ".")
        else:
            st.caption("A base técnica geral de inspeção será disponibilizada como contexto. Descreva os sinais observados sem tentar dar um diagnóstico: a seleção de temas é textual, não uma classificação automática da fotografia.")

    st.markdown("#### 3. Privacidade e análise")
    st.markdown(
        '<div class="disclaimer"><b>Aviso de privacidade:</b> o conteúdo enviado é processado pela API Gemini. Na modalidade gratuita, o provedor informa que o conteúdo pode ser utilizado para melhoria de seus produtos. Não envie rostos, documentos, endereços completos, dados pessoais, imagens confidenciais ou materiais de clientes sem autorização.</div>',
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
            st.error("Configure GEMINI_API_KEY nos Secrets antes de solicitar a análise.")
        else:
            try:
                prepared_photos: list[tuple[str, bytes, str]] = []
                stored_photos: list[tuple[str, bytes]] = []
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
                    "Evolução relatada": evolution,
                    "Descrição do usuário": display_value(description),
                }
                start = time.perf_counter()
                knowledge_used = select_knowledge_entries(details)
                with st.spinner(f"Analisando com {PRIMARY_MODEL} e consultando a base técnica local..."):
                    result, model_used, knowledge_used = analyze_with_gemini(
                        api_key, prepared_photos, details, knowledge_entries=knowledge_used
                    )
                elapsed = round(time.perf_counter() - start, 1)
                analysis_time = now_local()
                record = {
                    "id": analysis_time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6],
                    "created_at": timestamp_local(analysis_time),
                    "details": details,
                    "result": result,
                    "photos": stored_photos,
                    "model_name": model_used,
                    "processing_seconds": elapsed,
                    "followup_answers": {},
                    "human_review": {},
                    "revision_history": [],
                    "app_version": APP_VERSION,
                    "sdk_version": SDK_VERSION,
                    "knowledge_item_ids": knowledge_entry_ids(knowledge_used),
                    "knowledge_source_ids": knowledge_source_ids(knowledge_used),
                }
                st.session_state.analyses.insert(0, record)
                st.success("Análise concluída. Confira as evidências, hipóteses e limitações.")
                if model_used == FALLBACK_MODEL:
                    st.info(f"O modelo principal estava temporariamente indisponível. A análise foi concluída pelo modelo alternativo: {FALLBACK_MODEL}.")
                render_result(record, api_key)
            except Exception as exc:
                st.error(friendly_api_error(exc))
                st.caption("Nenhum resultado foi inventado ou apresentado como substituto da análise. Confira a chave, os limites da API e os registros do Streamlit se o erro persistir.")

elif page == "Histórico":
    render_hero("Histórico de avaliações", "Consulte análises desta sessão, complemente respostas e baixe novamente os relatórios.", "REGISTROS DA SESSÃO")
    if not st.session_state.analyses:
        st.info("Ainda não há avaliações nesta sessão. As análises aparecerão aqui depois de serem concluídas.")
        st.caption("O histórico é temporário e pode ser perdido ao encerrar a sessão ou reiniciar o aplicativo.")
    else:
        api_key = get_api_key()
        c1, c2 = st.columns([3, 1])
        with c1:
            st.caption(f"{len(st.session_state.analyses)} avaliação(ões) nesta sessão.")
        with c2:
            confirm_clear = st.checkbox("Confirmar limpeza", key="confirm_clear_history")
            if st.button("Limpar histórico", disabled=not confirm_clear, width="stretch"):
                st.session_state.analyses = []
                st.rerun()
        for index, record in enumerate(st.session_state.analyses):
            summary = record.get("result", {}).get("manifestacao_observada", "Manifestação não informada")
            element = record.get("details", {}).get("Elemento afetado", "Elemento não informado")
            with st.expander(f"{record['created_at']} • {element} • {summary}", expanded=(index == 0)):
                render_result(record, api_key)

elif page == "Base técnica":
    render_hero("Base de conhecimento técnico", "Resumos autorais de fontes públicas usados como apoio contextual nas análises do PatologiaIA.", "FUNDAMENTAÇÃO TÉCNICA")
    st.markdown(
        '<div class="disclaimer"><b>Como interpretar esta base:</b> os textos abaixo são sínteses e paráfrases de fontes identificadas. Não reproduzem normas na íntegra, não substituem a leitura dos documentos originais e não confirmam a causa de uma manifestação em uma fotografia específica.</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Última revisão documental: {KNOWLEDGE_BASE_REVIEWED}. A base contém {len(KNOWLEDGE_BASE)} temas e {len(TECHNICAL_SOURCES)} referências cadastradas; a aplicabilidade das referências deve ser conferida pelo profissional responsável.")
    st.info("A recuperação dos temas é feita por palavras-chave dos campos preenchidos, não por classificação automática das imagens. ‘Fontes associadas’ são referências ligadas editorialmente ao resumo; ‘fontes indicadas pelo modelo’ são sugestões automáticas e precisam de conferência humana.")
    for entry_id, entry in KNOWLEDGE_BASE.items():
        with st.expander(entry["title"], expanded=False):
            st.markdown("**Síntese técnica**")
            render_list(entry.get("principles", []))
            if entry.get("investigation"):
                st.markdown("**Aspectos que podem orientar a investigação**")
                render_list(entry.get("investigation", []))
            if entry.get("cautions"):
                st.markdown("**Limites e cautelas**")
                render_list(entry.get("cautions", []))
            st.markdown("**Fontes associadas e situação editorial**")
            for source_id in entry.get("sources", []):
                source = TECHNICAL_SOURCES.get(source_id)
                if source:
                    st.markdown(
                        f"- **{source_id} — {source['title']}** ([abrir fonte]({source['url']}))  \n"
                        f"  *{source['kind']}*  \n"
                        f"  *Situação:* {source_status(source_id)}"
                    )
    st.markdown("### Referências normativas para consulta profissional")
    st.markdown(
        "- **ABNT NBR 6118:2026 — Projeto de estruturas de concreto.** Referência para projeto e avaliação de estruturas de concreto; consulte o texto oficial e verifique a edição aplicável. ([Catálogo ABNT](https://www.abntcatalogo.com.br/))\n"
        "- **ABNT NBR 16747:2020 — Inspeção predial.** Referência de procedimento para inspeção predial. A situação de emendas e revisões deve ser confirmada diretamente no catálogo oficial; notícias sobre consulta pública não são normas publicadas. ([Catálogo ABNT](https://www.abntcatalogo.com.br/))\n"
        "- **ABNT NBR 13752:2024 — Perícias de engenharia na construção civil.** Referência para trabalhos periciais; o PatologiaIA não emite perícia ou laudo. ([Catálogo ABNT](https://www.abntcatalogo.com.br/))\n"
        "- **ABNT NBR 15575 — Edificações habitacionais — Desempenho.** A base cadastra as partes 1:2025 (requisitos gerais), 3:2021 (sistemas de pisos), 4:2025 (sistemas de vedações verticais), 5:2025 (sistemas de coberturas) e 6:2021 (sistemas hidrossanitários). A aplicabilidade depende do tipo de edificação, sistema e edição vigente. ([Catálogo ABNT](https://www.abntcatalogo.com.br/))\n"
        "- **ABNT NBR 17170:2022 — Edificações — Garantias — Prazos recomendados e diretrizes.** Referência para consulta de garantias e registros; o aplicativo não decide cobertura de garantia nem responsabilidade. ([Catálogo ABNT](https://www.abntcatalogo.com.br/))\n"
        "- **DNIT/IPR-709 — Projeto de revisão do Manual de Inspeção de Pontes, 3ª edição (2026).** Foi disponibilizado para consulta pública, encerrada em 09/05/2026; sua publicação final não está confirmada nesta curadoria. É específico para pontes e aparece apenas como referência complementar em tema de deterioração do concreto. ([Consulta pública oficial](https://brasilparticipativo.presidencia.gov.br/processes/consultapublicainspecaodepontes))"
    )
    st.caption("O aplicativo não reproduz o conteúdo integral das normas ABNT. A presença de uma referência não significa que todos os seus requisitos se apliquem ao caso. Consulte o catálogo e os documentos integrais antes de qualquer aplicação profissional ou citação acadêmica.")

elif page == "Método e limites":
    render_hero("Método, privacidade e limites", "Entenda como o PatologiaIA organiza a análise e quais conclusões não pode fornecer.", "TRANSPARÊNCIA")
    st.markdown("### Fluxo de análise")
    st.markdown(
        "1. **Dados relatados:** o usuário informa características da edificação e evolução percebida.\n"
        "2. **Evidências visuais:** o modelo descreve somente o que consegue observar nas fotografias.\n"
        "3. **Hipóteses:** são apresentadas possíveis causas, com confiança qualitativa não calibrada.\n"
        "4. **Triagem:** a prioridade sugere urgência de investigação profissional; não é avaliação de segurança.\n"
        "5. **Complementação:** o usuário pode responder às perguntas geradas e solicitar reavaliação.\n"
        "6. **Base técnica:** o sistema recupera resumos locais relacionados aos termos dos campos Elemento afetado e Descrição do usuário. A recuperação é textual, não classificação automática da imagem. O PDF separa temas enviados, fontes associadas aos resumos e IDs indicados pelo modelo.\n"
        "7. **Documentação:** o sistema gera PDF e exportação JSON."
    )
    st.markdown("### Limitações")
    st.markdown(
        "- Uma fotografia não substitui inspeção, medições, ensaios nem análise de projeto.\n"
        "- A base técnica é uma seleção limitada e multidisciplinar de resumos; não é um sistema completo de normas nem um repositório exaustivo de literatura.\n"
        "- Os temas são recuperados por palavras-chave dos campos Elemento afetado e Descrição do usuário, e não detectados automaticamente a partir dos pixels.\n"
        "- A lista de fontes associadas aos resumos não prova consulta ao documento integral. IDs indicados pelo modelo exigem conferência humana antes de citação acadêmica.\n"
        "- A IA pode interpretar incorretamente materiais, elementos, causas ou sinais.\n"
        "- Confiança qualitativa não corresponde a probabilidade estatística validada.\n"
        "- O histórico permanece somente na sessão e não é banco de dados permanente.\n"
        "- O aplicativo não emite laudo, ART/RRT, projeto de recuperação ou decisão de interdição."
    )
    st.markdown("### Privacidade")
    st.markdown(
        "As fotografias são redimensionadas e reprocessadas em JPEG antes do envio, removendo metadados EXIF da cópia enviada. "
        "As imagens e respostas ficam temporariamente na memória da sessão do Streamlit para permitir relatório e complementação. "
        "A interação usa `store=False` na API. Isso não altera os termos de tratamento de dados aplicáveis ao plano da API; "
        "na modalidade gratuita, o provedor pode utilizar conteúdo para melhoria dos produtos. Não envie dados pessoais, "
        "confidenciais ou imagens sem autorização."
    )
    st.markdown("### Base técnica e referências")
    st.write(f"A base local contém {len(KNOWLEDGE_BASE)} temas e {len(TECHNICAL_SOURCES)} referências cadastradas. Última revisão documental: {KNOWLEDGE_BASE_REVIEWED}.")
    st.caption("Categorias contempladas: inspeção geral, fissuras, corrosão, umidade/mofo, eflorescência/lixiviação, desplacamento, alvenarias/vedações, coberturas/fachadas, pisos/revestimentos, instalações hidrossanitárias, deterioração do concreto e deformações/recalques.")
    st.markdown("### Modelos")
    st.write(f"Modelo principal: {PRIMARY_MODEL}. Modelo alternativo: {FALLBACK_MODEL}. Biblioteca google-genai: {SDK_VERSION}.")
    st.markdown("### Validação acadêmica")
    st.write("Para avaliar qualidade, compare as análises com casos de referência previamente documentados e, idealmente, revisados por profissional habilitado. Registre acertos, erros, incertezas e casos em que a imagem não permite classificação.")

st.sidebar.caption(f"PatologiaIA v{APP_VERSION} • Base técnica {KNOWLEDGE_BASE_REVIEWED} • Principal: {PRIMARY_MODEL} • Reserva: {FALLBACK_MODEL} • google-genai: {SDK_VERSION}")
