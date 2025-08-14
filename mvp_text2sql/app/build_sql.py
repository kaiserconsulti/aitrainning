import re
from typing import Dict, Tuple, List
from app.normalize import canon_estado, canon_especialidade, especialidade_variants

TABLE = "dbo.QP_12176200"

# colunas permitidas para ORDER BY / SELECT dinâmico
ALLOWED_COLS = {
    "Projeto", "Estado", "Especialidade", "NomeCompleto", "Documento"
}

def _where_from_filters(f: Dict[str, str]) -> Tuple[str, Dict]:
    where: List[str] = []
    params: Dict[str, str] = {}
    f = f or {}

    # Projeto
    proj = (f.get("Projeto") or "").strip()
    if proj:
        where.append("Projeto = :Projeto")
        params["Projeto"] = proj

    # --------------------------
    # Estado (suporta múltiplos)
    # --------------------------
    est_raw = f.get("Estado")
    if est_raw:

        def _split_states(v) -> List[str]:
            if isinstance(v, (list, tuple, set)):
                parts = list(v)
            else:
                txt = (v or "").strip()
                # separa por vírgula, ;, |, /, " e ", " ou "
                parts = re.split(r"[,\|;/]+|\s+e\s+|\s+ou\s+", txt, flags=re.IGNORECASE)
            # limpa vazios
            return [p.strip() for p in parts if p and p.strip()]

        estados = _split_states(est_raw)

        # detecta se pediu "Sem Estado" em algum item
        sem_estado = False
        ufs: List[str] = []

        for token in estados:
            tnorm = token.lower().replace(" ", "")
            if token == "__NULL__" or tnorm in ("semestado", "sem-estado", "sem_estado", "semestadoinformado", "estadonaoinformado"):
                sem_estado = True
            else:
                uf = canon_estado(token) or token
                uf = uf.upper()
                if uf not in ufs:
                    ufs.append(uf)

        estado_parts = []
        if ufs:
            phs = []
            for i, uf in enumerate(ufs):
                key = f"UF{i}"
                params[key] = uf
                phs.append(f":{key}")
            estado_parts.append("UPPER(LTRIM(RTRIM(Estado))) IN (" + ", ".join(phs) + ")")

        if sem_estado:
            estado_parts.append("(Estado IS NULL OR LTRIM(RTRIM(Estado)) = '')")

        if estado_parts:
            # combina com OR para cobrir IN + Sem Estado
            where.append("(" + " OR ".join(estado_parts) + ")")

    # ------------------------------------------------
    # Especialidade (usa IN quando houver variantes)
    # ------------------------------------------------
    esp_raw = (f.get("Especialidade") or "").strip()
    if esp_raw:
        esp_canon = canon_especialidade(esp_raw)       # rótulo bonito (ex.: 'Ginecologia e Obstetrícia')
        variants = especialidade_variants(esp_canon)   # lista min/sem acento para WHERE
        if len(variants) > 1:
            placeholders = []
            for i, v in enumerate(variants):
                key = f"ESP{i}"
                placeholders.append(f":{key}")
                params[key] = v
            where.append(
                "LOWER(LTRIM(RTRIM(Especialidade))) IN (" + ", ".join(placeholders) + ")"
            )
        else:
            where.append("LOWER(LTRIM(RTRIM(Especialidade))) = :ESP")
            params["ESP"] = variants[0]

    sqlw = (" WHERE " + " AND ".join(where)) if where else ""
    return sqlw, params


def _safe_col(col: str, default: str) -> str:
    """
    Retorna a coluna caso esteja na whitelist, senão o default.
    Ajuda a evitar injeção quando usamos ORDER BY/SELECT dinâmico.
    """
    c = (col or "").strip()
    return c if c in ALLOWED_COLS else default


def build_sql(plan: Dict) -> Tuple[str, Dict]:
    op = (plan.get("op") or "").upper()
    distinct_on = plan.get("distinct_on") or "NomeCompleto"
    filters = plan.get("filters") or {}
    group_by: List[str] = plan.get("group_by") or []
    target = plan.get("target_field") or ""

    where_sql, params = _where_from_filters(filters)

    # ---------- COUNT DISTINCT ----------
    if op == "COUNT_DISTINCT":
        on = _safe_col(distinct_on, "NomeCompleto")
        sql = f"SELECT COUNT(DISTINCT LTRIM(RTRIM({on}))) AS qtd FROM {TABLE}{where_sql};"
        return sql, params

    # ---------- GROUP COUNT ----------
    if op == "GROUP_COUNT":
        if not group_by:
            group_by = ["Estado"]
        gb = _safe_col(group_by[0], "Estado")
        if gb.lower() == "estado":
            expr = "CASE WHEN NULLIF(LTRIM(RTRIM(Estado)),'') IS NULL THEN 'Sem Estado' ELSE LTRIM(RTRIM(Estado)) END"
        else:
            expr = f"LTRIM(RTRIM({gb}))"
        on = _safe_col(distinct_on, "NomeCompleto")
        sql = f"""
            SELECT {expr} AS chave,
                   COUNT(DISTINCT LTRIM(RTRIM({on}))) AS qtd
            FROM {TABLE}{where_sql}
            GROUP BY {expr}
            ORDER BY qtd DESC;
        """
        return sql, params

    # ---------- LIST VALUES ----------
    if op == "LIST_VALUES":
        tf = _safe_col(target or "Estado", "Estado")
        if tf.lower() == "estado":
            expr = "CASE WHEN NULLIF(LTRIM(RTRIM(Estado)),'') IS NULL THEN 'Sem Estado' ELSE LTRIM(RTRIM(Estado)) END"
        else:
            expr = f"LTRIM(RTRIM({tf}))"
        sql = f"""
            SELECT DISTINCT {expr} AS valor
            FROM {TABLE}{where_sql}
            ORDER BY valor;
        """
        return sql, params

    # ---------- LIST DISTINCT (nomes, etc.) ----------
    if op == "LIST_DISTINCT":
        tgt = _safe_col(plan.get("target_field") or "NomeCompleto", "NomeCompleto")
        order = _safe_col((plan.get("order_by") or [tgt])[0], tgt)
        limit = int(plan.get("limit") or 500)
        where, params = _where_from_filters(plan.get("filters") or {})

        # alias amigável
        alias = "NomeCompleto" if tgt.lower() == "nomecompleto" else "valor"

        sql = f"""
            SELECT DISTINCT TOP {limit} {tgt} AS [{alias}]
            FROM {TABLE}
            {where}
            ORDER BY {order}
        """
        return sql, params

    # ---------- Fallback ----------
    sql = f"SELECT TOP 50 * FROM {TABLE}{where_sql};"
    return sql, params
