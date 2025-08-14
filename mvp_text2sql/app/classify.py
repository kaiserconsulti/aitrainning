from typing import Dict
import os, json, re
import unicodedata
from dotenv import load_dotenv
load_dotenv(override=True)  # carrega .env quando o uvicorn sobe
from app.normalize import canon_especialidade

# Opcional: Azure OpenAI (se quiser usar LLM de fato)
USE_AOAI = all(os.environ.get(k) for k in [
    "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"
])
AOAI_LAST_ERROR = None
AOAI_ENABLED = False
AOAI_DEPLOYMENT = None

if USE_AOAI:
    try:
        from openai import AzureOpenAI
        client = AzureOpenAI(
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
            azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_version=os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
        )
        AOAI_DEPLOYMENT = os.environ["AZURE_OPENAI_DEPLOYMENT"]
        PROMPT_PATH = os.environ.get("CLASSIFIER_PROMPT_PATH", "prompts/classifier_prompt.txt")
        with open(PROMPT_PATH, "r", encoding="utf-8") as f:
            SYSTEM_PROMPT = f.read()
        AOAI_ENABLED = True
        print(f"[AOAI] OK • deployment='{AOAI_DEPLOYMENT}' endpoint='{os.environ['AZURE_OPENAI_ENDPOINT']}'")
    except Exception as e:
        AOAI_LAST_ERROR = repr(e)
        AOAI_ENABLED = False
        USE_AOAI = False
        print("[AOAI] Desativado por erro na inicialização:", AOAI_LAST_ERROR)


# --- ADICIONE NO classify.py (perto do topo) ---
def _nlu_enrich_filters_with_llm(question: str) -> dict:
    """
    Tenta extrair slots {Projeto, Estado, Especialidade} da pergunta com LLM.
    Se USE_AOAI=False, retorna {} e sua heurística continua valendo.
    """
    if not USE_AOAI:
        return {}

    schema = """
    Extraia os seguintes campos a partir da pergunta (PT-BR):
    - projeto: string ou vazio
    - estado: UF (ex.: SP, RJ) OU "__NULL__" para "sem estado" OU vazio
    - especialidade: nome padronizado (ex.: "Cardiologia", "Ginecologia e Obstetrícia") ou vazio
    Responda apenas JSON:
    {
      "projeto": "...",
      "estado": "...",
      "especialidade": "..."
    }
    Normalize: "São Paulo" -> "SP"; "GO"/"Ginecologia" -> "Ginecologia e Obstetrícia".
    """

    try:
        msg = [
            {"role":"system","content": schema},
            {"role":"user","content": question},
        ]
        rsp = client.chat.completions.create(model=DEPLOYMENT, messages=msg, temperature=0)
        txt = rsp.choices[0].message.content.strip()
        data = json.loads(txt)
        out = {}
        if isinstance(data.get("projeto"), str):
            out["Projeto"] = data["projeto"].strip()
        if isinstance(data.get("estado"), str):
            out["Estado"] = data["estado"].strip().upper()
        if isinstance(data.get("especialidade"), str):
            out["Especialidade"] = canon_especialidade(data["especialidade"])
        return out
    except Exception:
        return {}


UF_MAP = {
    "acre":"AC","alagoas":"AL","amapa":"AP","amazonas":"AM","bahia":"BA","ceara":"CE",
    "distrito federal":"DF","espirito santo":"ES","goias":"GO","maranhao":"MA","mato grosso":"MT",
    "mato grosso do sul":"MS","minas gerais":"MG","para":"PA","paraiba":"PB","parana":"PR",
    "pernambuco":"PE","piaui":"PI","rio de janeiro":"RJ","rio grande do norte":"RN",
    "rio grande do sul":"RS","rondonia":"RO","roraima":"RR","santa catarina":"SC",
    "sao paulo":"SP","sergipe":"SE","tocantins":"TO",
    # abreviações:
    "ac":"AC","al":"AL","ap":"AP","am":"AM","ba":"BA","ce":"CE","df":"DF","es":"ES","go":"GO",
    "ma":"MA","mt":"MT","ms":"MS","mg":"MG","pa":"PA","pb":"PB","pr":"PR",
    "pe":"PE","pi":"PI","rj":"RJ","rn":"RN","rs":"RS","ro":"RO","rr":"RR",
    "sc":"SC","sp":"SP","se":"SE","to":"TO"
}

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.lower()
    s = re.sub(r"\s+", " ", s).strip()
    return s

def _extract_estado(texto: str) -> str | None:
    """
    Retorna a UF ("SP", "RJ"...) se achar 'estado de X' ou um nome/UF em qualquer lugar.
    'sem estado' => '__NULL__'
    """
    qn = _norm(texto)

    # 'sem estado'
    if "sem estado" in qn or "estado nao informado" in qn:
        return "__NULL__"

    # padrão 'do estado de <nome>' | 'estado de <nome>'
    m = re.search(r"(?:do|da|de)?\s*estado(?:s)?\s*(?:de|da|do)?\s+([a-z\s]+)", qn)
    if m:
        cand = re.sub(r"[^\w\s]", "", m.group(1)).strip()
        # tenta maior match: 'sao paulo', 'rio de janeiro', etc.
        for k, uf in UF_MAP.items():
            if k in cand:
                return uf

    # varredura geral por qualquer chave do mapa (nome ou UF)
    for k, uf in UF_MAP.items():
        if re.search(rf"\b{k}\b", qn):
            return uf

    return None

# coloque este helper perto dos demais helpers (ex.: logo após _extract_estado)

def _extract_estados_multi(texto: str) -> list[str]:
    """
    Retorna todas as UFs citadas na pergunta (ex.: ["RJ","SP"]) e/ou "__NULL__"
    se houver "sem estado". Aceita abreviações (SP, RJ) e nomes (sao paulo, rio de janeiro).
    """
    s = unicodedata.normalize("NFKD", texto or "").encode("ascii","ignore").decode("ascii").lower()
    # normaliza separadores comuns: vírgula, ;, /, |, hífen e também " e ", " ou "
    s = re.sub(r"[-_/;|]", " ", s)
    s = re.sub(r"\s+(e|ou)\s+", " ", s)

    achados: list[str] = []
    visto = set()

    # "sem estado" / "estado nao informado"
    if re.search(r"\bsem\s+estado\b|\bestado\s+nao\s+informado\b", s):
        achados.append("__NULL__")
        visto.add("__NULL__")

    # procura todos os nomes/abreviações presentes (ordem: mais longos 1º p/ "rio de janeiro")
    for k in sorted(UF_MAP.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(k)}\b", s):
            uf = UF_MAP[k]
            if uf not in visto:
                achados.append(uf)
                visto.add(uf)

    return achados


def _fill_filters_for_list(question: str, filters: dict) -> dict:
    """Completa filtros vazios (Projeto, Estado, Especialidade) apenas para o caso de LIST_DISTINCT."""
    q = _norm(question)
    f = dict(filters or {"Projeto": "", "Estado": "", "Especialidade": ""})

    # Projeto (bem conservador; só preenche se citado)
    if not f.get("Projeto"):
        if "projeto" in q and "termo" in q:
            f["Projeto"] = "Termo Médicos LGPD - Projeto GTM Médico"

    # ===== Estado (suporta múltiplos) =====
    if not f.get("Estado"):
        ufs_multi = _extract_estados_multi(question)  # usa texto original
        if ufs_multi:
            # se tiver 2+ estados, mandamos como lista; se só 1, mandamos string (mantém compatibilidade)
            f["Estado"] = ufs_multi if len(ufs_multi) > 1 else ufs_multi[0]
        else:
            # fallback simples (mantém seu comportamento atual)
            uf = _extract_estado(question)
            if uf:
                f["Estado"] = uf
            else:
                for k, ufv in UF_MAP.items():
                    if re.search(rf"\b{k}\b", q):
                        f["Estado"] = ufv
                        break

    # Especialidade (heurística simples)
    if not f.get("Especialidade"):
        especs = [
            "cardiologia","ortopedia","dermatologia","dermatologista","pediatria","psiquiatria",
            "ginecologia e obstetricia","ginecologia e obstetrícia","ginecologia","go","gineco",
            "clinica medica","endocrinologia","urologia","neurologia","neurologista","neuro",  # <--- aqui
            "oncologia","reumatologia"
        ]
        for e in especs:
            if e in q:
                if e in ("ginecologia","ginecologia e obstetricia","ginecologia e obstetrícia","go","gineco"):
                    f["Especialidade"] = "Ginecologia e Obstetrícia"
                elif e == "clinica medica":
                    f["Especialidade"] = "Clínica Médica"
                elif e in ("dermato","dermatologia","dermatologista"):
                    f["Especialidade"] = "Dermatologia"
                elif e in ("neuro","neurologia","neurologista"):                   # <--- NOVO
                    f["Especialidade"] = "Neurologia"
                elif e in ("psiquiatra","psiquiatria"):
                    f["Especialidade"] = "Psiquiatria"
                else:
                    f["Especialidade"] = e.title()
                break

def _heuristic(question: str) -> dict:
    q = _norm(question)
    filters = {}

    if ("nome do projeto" in q) or re.search(r"\bqual\s+o?\s*nome\s+do\s+projeto\b", q):
        return {
            "op": "LIST_VALUES",
            "target_field": "Projeto",
            "filters": filters,
            "distinct_on": "NomeCompleto",
            "order_by": ["Projeto"],
            "limit": 1
        }

    # Estado
    uf = _extract_estado(q)
    if uf:
        filters["Estado"] = uf

    # filtros básicos
    filters = {"Projeto":"", "Estado":"", "Especialidade":""}

    try:
        llm_slots = _nlu_enrich_filters_with_llm(question)
        for k in ("Projeto","Estado","Especialidade"):
            if not filters.get(k) and llm_slots.get(k):
                filters[k] = llm_slots[k]
    except Exception:
        pass

    # projeto (se só existir um, pode ficar vazio que funciona)
    if "projeto" in q and "termo" in q:
        filters["Projeto"] = "Termo Médicos LGPD - Projeto GTM Médico"

    # sem estado
    if "sem estado" in q:
        filters["Estado"] = "Sem Estado"

    # por especialidade
    if "por especialidade" in q or "por especialidades" in q or "distribuicao por especialidade" in q \
       or ("quantidade" in q and "especialidade" in q and "por" in q):
        return {"op":"GROUP_COUNT","filters":filters,"group_by":["Especialidade"],"distinct_on":"NomeCompleto"}

    # por estado (já existia, mantenha)
    if "por estado" in q or "por uf" in q or "de quais estados" in q or "distribuicao por estado" in q \
       or ("quantidade" in q and "estado" in q and "por" in q):
        return {"op":"GROUP_COUNT","filters":filters,"group_by":["Estado"],"distinct_on":"NomeCompleto"}

    # --- LISTAR RESPONDENTES (NOMES) -------------------------------
    if ("respondente" in q or "respondentes" in q) and (
        "liste" in q or "listar" in q or "mostre" in q or "quais sao" in q or "quais são" in q or "lista" in q
    ):
        # completa filtros só aqui (Estado/Especialidade/Projeto) se estiverem vazios
        f2 = _fill_filters_for_list(question, filters)
        return {
            "op": "LIST_DISTINCT",
            "target_field": "NomeCompleto",
            "filters": f2,
            "order_by": ["NomeCompleto"],
            "limit": 500
        }

    # UF (simples)
    for uf in ["ac","al","ap","am","ba","ce","df","es","go","ma","mt","ms","mg","pa","pb","pr","pe","pi","rj","rn","rs","ro","rr","sc","sp","se","to"]:
        if re.search(rf"\b{uf}\b", q):
            filters["Estado"] = uf.upper()
            break
    # nomes longos (ex.: sao paulo)
    for name in ["sao paulo","são paulo","rio de janeiro","minas gerais","bahia","ceara","parana","pernambuco",
                 "rio grande do sul","goias","espirito santo","distrito federal"]:
        if name in q:
            filters["Estado"] = name
            break

    # especialidade (heurística simples)
    especs = ["cardiologia","ortopedia","dermatologia","dermatologista","pediatria","psiquiatria","ginecologia","ginecologia e obstetrícia","go",
              "clinica medica","clínica médica","endocrinologia","urologia","neurologia","oncologia","reumatologia"]
    for e in especs:
        if e in q:
            filters["Especialidade"] = e
            break

    # operação
    if "quais" in q or "listar" in q or "liste" in q:
        if "especialidade" in q or "especialidades" in q:
            return {"op":"LIST_VALUES","target_field":"Especialidade","filters":filters,"distinct_on":"NomeCompleto"}
        if "estado" in q or "estados" in q or "uf" in q:
            return {"op":"LIST_VALUES","target_field":"Estado","filters":filters,"distinct_on":"NomeCompleto"}
        if "projeto" in q or "projetos" in q:
            return {"op":"LIST_VALUES","target_field":"Projeto","filters":filters,"distinct_on":"NomeCompleto"}
        return {"op":"LIST_VALUES","target_field":"Especialidade","filters":filters,"distinct_on":"NomeCompleto"}
    if "de quais estados" in q or "por estado" in q or "distribuicao por estado" in q:
        return {"op":"GROUP_COUNT","filters":filters,"group_by":["Estado"],"distinct_on":"NomeCompleto"}
    # default = count distinct de respondentes
    return {"op":"COUNT_DISTINCT","filters":filters,"distinct_on":"NomeCompleto"}


def aoai_status() -> Dict:
    """Retorna status do Azure OpenAI para diagnóstico."""
    return {
        "env_detected": USE_AOAI or AOAI_ENABLED,
        "enabled": AOAI_ENABLED,
        "deployment": AOAI_DEPLOYMENT,
        "endpoint": os.environ.get("AZURE_OPENAI_ENDPOINT"),
        "last_error": AOAI_LAST_ERROR,
    }


def classify(question: str) -> Dict:
    global AOAI_LAST_ERROR
    if USE_AOAI and AOAI_ENABLED:
        try:
            msg = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question},
            ]
            rsp = client.chat.completions.create(
                model=AOAI_DEPLOYMENT, messages=msg, temperature=0
            )
            txt = rsp.choices[0].message.content.strip()
            plan = json.loads(txt)  # se vier JSON
            print("[AOAI] Classificação via LLM bem-sucedida.")
            return plan
        except Exception as e:
            AOAI_LAST_ERROR = repr(e)
            print("[AOAI] Erro na chamada, usando heurística:", AOAI_LAST_ERROR)
            # cai para heurística
    return _heuristic(question)