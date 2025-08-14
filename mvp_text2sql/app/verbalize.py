
from typing import Dict, List

def narrate(question: str, plan: Dict, rows: List[Dict]) -> str:
    op = (plan.get("op") or "").upper()
    f  = plan.get("filters") or {}
    if op == "COUNT_DISTINCT":
        qtd = int(rows[0]["qtd"]) if rows else 0
        return f"Temos {qtd} respondentes."
    if op == "GROUP_COUNT":
        if not rows:
            return "Não encontrei grupos."
        parts = [f"{r['chave']} ({int(r['qtd'])})" for r in rows]
        return ", ".join(parts) + "."
    if op == "LIST_VALUES":
        if not rows:
            return "Nenhum valor encontrado."
        vals = [r["valor"] for r in rows]
        return ", ".join(vals) + "."
    if op == "LIST_DISTINCT" and plan.get("target_field") == "NomeCompleto":
        n = len(rows or [])
        # tenta resumir filtro principal pra frase
        esp = (plan.get("filters") or {}).get("Especialidade")
        uf  = (plan.get("filters") or {}).get("Estado")
        if esp:
            return f"{n} respondentes de {esp}."
        if uf:
            return f"{n} respondentes de {uf}."
        return f"{n} respondentes encontrados."

    if op == "LIST_VALUES" and plan.get("target_field") == "Projeto":
        if not rows:
            return "Não encontrei o nome do projeto."
        vals = [r.get("valor") for r in rows if r.get("valor")]
        vals = sorted(set(vals))
        return vals[0] if len(vals) == 1 else ", ".join(vals)
    return "Pronto."
