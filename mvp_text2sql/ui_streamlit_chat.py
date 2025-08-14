
import os
import io
import json
import requests
import pandas as pd
import streamlit as st

# =========================
# Config
# =========================
DEFAULT_BACKEND = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="Chat • MVP Text-to-SQL", page_icon="💬", layout="wide")
st.title("💬 Chat • MVP Text-to-SQL")

# Sidebar: backend + status + exemplos
with st.sidebar:
    st.subheader("Configurações")
    backend_url = st.text_input("Backend URL", value=DEFAULT_BACKEND).rstrip("/")

    # Health-check visual do backend
    ok = False
    try:
        r = requests.get(f"{backend_url}/healthz", timeout=3)
        ok = (r.status_code == 200 and r.json().get("ok"))
    except Exception:
        ok = False
    st.write("Status do backend: " + ("🟢 OK" if ok else "🔴 OFF"))
    st.markdown(f"[⚙️ Swagger]({backend_url}/docs)")

    st.divider()
    st.caption("Perguntas de exemplo")
    samples = [
        "Qual o nome do projeto?",
        "Quantos respondentes temos nesse projeto?",
        "De quais estados são os respondentes desse projeto?",
        "Quantidade de respondentes por estado",
        "Quantidade de respondentes por especialidade",
        "Quais são as especialidades dos respondentes sem estado?",
        "Quantos respondentes temos na especialidade Cardiologia?",
        "Liste os respondentes do estado de São Paulo",
        "Liste os respondentes da especialidade Cardiologia",
    ]
    for s in samples:
        if st.button(s, use_container_width=True):
            st.session_state._prefill = s

# =========================
# Estado do chat
# =========================
if "messages" not in st.session_state:
    st.session_state.messages = []  # cada item: {"role":"user"/"assistant","content":str, "rows":list|None, "chart_url":str|None}

prefill = st.session_state.pop("_prefill", "")
ph = "Escreva sua pergunta… (ex.: Quantidade de respondentes por estado)"
try:
    # versões onde o primeiro parâmetro é 'placeholder'
    user_input = st.chat_input(placeholder=ph, max_chars=2000, key="chat_input", disabled=not ok)
except TypeError:
    # versões novas onde o primeiro parâmetro pode ser 'label'
    user_input = st.chat_input(label=ph, key="chat_input", disabled=not ok)
if prefill and not user_input:
    user_input = prefill

def call_ask(question: str) -> dict:
    """Chama o backend /ask e retorna JSON (ou lança exceção)."""
    url = f"{backend_url}/ask"
    resp = requests.post(url, json={"question": question}, timeout=90)
    if resp.status_code != 200:
        try:
            err = resp.json()
        except Exception:
            err = {"error": resp.text}
        raise RuntimeError(f"HTTP {resp.status_code}: {json.dumps(err, ensure_ascii=False)}")
    return resp.json()

def abs_url(path_or_url: str) -> str:
    if not path_or_url:
        return ""
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        return path_or_url
    if path_or_url.startswith("/"):
        return f"{backend_url}{path_or_url}"
    return f"{backend_url}/{path_or_url}"

# =========================
# Render histórico
# =========================
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])
        # Tabela se houver
        if msg.get("rows"):
            try:
                df = pd.DataFrame(msg["rows"])
                st.dataframe(df, use_container_width=True, hide_index=True)
                csv = df.to_csv(index=False).encode("utf-8")
                st.download_button("⬇️ Baixar CSV", csv, "resultado.csv", "text/csv", key=f"dl_{id(msg)}")
            except Exception:
                pass
        # Gráfico se houver
        if msg.get("chart_url"):
            try:
                full_url = abs_url(msg["chart_url"])
                img = requests.get(full_url, timeout=60).content
                st.image(img, caption=full_url, use_column_width=True)
                st.download_button("⬇️ Baixar PNG", data=io.BytesIO(img),
                                   file_name=os.path.basename(full_url or "grafico.png"),
                                   mime="image/png", key=f"img_{id(msg)}")
            except Exception as e:
                st.warning(f"Não foi possível carregar o gráfico: {e}")

# =========================
# Interação
# =========================
if user_input:
    # mostra pergunta do usuário
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.write(user_input)

    # chama backend
    with st.chat_message("assistant"):
        with st.spinner("Consultando…"):
            try:
                data = call_ask(user_input)
                narration = data.get("narration") or ""
                rows = data.get("rows") or []
                chart_url = data.get("chart_url")

                # Se não há 'narration', crie uma breve a partir de rows
                if not narration:
                    if rows and isinstance(rows, list):
                        # resumo curto
                        if "qtd" in rows[0] and "chave" in rows[0]:
                            # grupo: chave (qtd), ...
                            parts = [f'{r.get("chave")} ({r.get("qtd")})' for r in rows[:10]]
                            narration = ", ".join(parts) + ("…" if len(rows) > 10 else "")
                        elif len(rows) == 1 and len(rows[0]) == 1:
                            only_col = list(rows[0].keys())[0]
                            narration = f"{only_col}: {rows[0][only_col]}"
                        else:
                            narration = "Segue o resultado na tabela."
                    else:
                        narration = "Pronto."

                # exibe texto
                st.write(narration)

                # exibe dados
                if rows:
                    df = pd.DataFrame(rows)
                    st.dataframe(df, use_container_width=True, hide_index=True)
                    csv = df.to_csv(index=False).encode("utf-8")
                    st.download_button("⬇️ Baixar CSV", csv, "resultado.csv", "text/csv")

                # gráfico
                if chart_url:
                    full_url = abs_url(chart_url)
                    img = requests.get(full_url, timeout=60).content
                    st.image(img, caption=full_url, use_column_width=True)
                    st.download_button("⬇️ Baixar PNG", data=io.BytesIO(img),
                                       file_name=os.path.basename(full_url or "grafico.png"),
                                       mime="image/png")

                # bloco avançado (debug)
                with st.expander("🔧 Plano / SQL gerado"):
                    st.json({"plan": data.get("plan"), "params": data.get("params")})
                    st.code(data.get("sql") or "", language="sql")

                # guarda a resposta no histórico
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": narration,
                    "rows": rows,
                    "chart_url": chart_url
                })
            except Exception as e:
                st.error(f"Falhou: {e}")
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": f"Falhou: {e}",
                })
