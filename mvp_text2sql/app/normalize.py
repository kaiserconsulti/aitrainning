import unicodedata
from typing import List

# --------- helpers ----------
def _ascii_low(s: str) -> str:
    s = (s or "").strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return s.lower()

# UF por nome (mantém o que você já tinha)
UF_BY_NAME = {
    "acre": "AC","alagoas": "AL","amapa": "AP","amazonas": "AM","bahia": "BA","ceara": "CE",
    "distrito federal": "DF","espirito santo": "ES","goias": "GO","maranhao": "MA","mato grosso": "MT",
    "mato grosso do sul": "MS","minas gerais": "MG","para": "PA","paraiba": "PB","parana": "PR",
    "pernambuco": "PE","piaui": "PI","rio de janeiro": "RJ","rio grande do norte": "RN",
    "rio grande do sul": "RS","rondonia": "RO","roraima": "RR","santa catarina": "SC",
    "sao paulo": "SP","sergipe": "SE","tocantins": "TO",
}

def canon_estado(s: str) -> str:
    t = _ascii_low(s)
    if not t:
        return ""
    if len(t) == 2 and t.isalpha():
        return t.upper()
    return UF_BY_NAME.get(t, t.upper())

def is_sem_estado(s: str) -> bool:
    return s is None or not str(s).strip()

# --------- especialidades ----------
# rótulo bonito (exibição) por chave canônica (min/sem acento)
_ESPECIALIDADE_LABEL = {
    "ginecologia e obstetricia": "Ginecologia e Obstetrícia",
    "clinica medica": "Clínica Médica",
    "dermatologia": "Dermatologia",
    "neurologia": "Neurologia",          # <--- NOVO
    "psiquiatria": "Psiquiatria",        # opcional
    "cardiologia": "Cardiologia",        # opcional
    "urologia": "Urologia",              # opcional
    "oncologia": "Oncologia",            # opcional
    "reumatologia": "Reumatologia",      # opcional
    "ortopedia": "Ortopedia",            # opcional
    "pediatria": "Pediatria",            # opcional
    "endocrinologia": "Endocrinologia",  # opcional
}

# variantes/abreviações aceitas (minúsculas/sem acento)
_ESPECIALIDADE_VARIANTS = {
    "ginecologia e obstetricia": ["ginecologia e obstetrícia", "ginecologia e obstetricia", "ginecologia", "go", "gineco"],
    "clinica medica": ["clinica medica"],
    "dermatologia": ["dermatologia", "dermatologista", "dermato"],
    "neurologia": ["neurologia", "neurologista", "neuro"],                 # <--- NOVO
    "psiquiatria": ["psiquiatria", "psiquiatra"],                          # opcional
    "cardiologia": ["cardiologia", "cardio"],                              # opcional
    "urologia": ["urologia", "uro"],                                       # opcional
    "oncologia": ["oncologia", "onco"],                                    # opcional
    "reumatologia": ["reumatologia", "reuma"],                             # opcional
    "ortopedia": ["ortopedia", "ortopedista", "orto"],                     # opcional
    "pediatria": ["pediatria", "pediatra", "pedia"],                       # opcional
    "endocrinologia": ["endocrinologia", "endo"],                          # opcional
}


def canon_especialidade(s: str) -> str:
    """
    Recebe qualquer variante e devolve o rótulo 'bonito' (exibição).
    Se não conhecer, devolve o original (sem mexer).
    """
    t = _ascii_low(s)
    return _ESPECIALIDADE_LABEL.get(t, (s or "").strip())

def especialidade_variants(s: str) -> List[str]:
    """
    Recebe um rótulo (ex.: 'Ginecologia e Obstetrícia' ou 'ginecologia')
    e devolve a lista de variantes **normalizadas** para usar no WHERE IN.
    """
    key = _ascii_low(s)
    # se vier o rótulo com acento, normaliza para a chave canônica
    for k in _ESPECIALIDADE_LABEL:
        if key == k:
            key = k
            break
    # tenta achar a lista de variantes
    variants = _ESPECIALIDADE_VARIANTS.get(key)
    if variants:
        return variants
    # fallback: usa a própria entrada normalizada
    return [key]
