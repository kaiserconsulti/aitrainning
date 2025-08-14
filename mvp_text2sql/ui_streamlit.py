import os
import io
import json
import requests
import pandas as pd
import streamlit as st

# URL do backend (mude aqui ou via env BACKEND_URL)
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="MVP Text-to-SQL", page_icon="📊", layout="wide")
st.title("MVP Text-to-SQL • QP_12176200")

# Sidebar
st.sidebar.subheader("Configurações")
backend_in = st.sidebar.text_input("Backend URL", BACKEND_URL)
if backend_in and backend_in != BACKEND_URL:
    BACKEND_URL = backend_in.rstrip("/")
st.sidebar.markdown(f"[🧪 Abrir Swagger]({BACKEND_URL}/docs)")

st.sidebar.divider()
st.sidebar.write("Perguntas de exemplo:")
samples = [
    "Quantos respondentes temos no projeto Termo Médicos LGPD - Projeto GTM Médico?",
    "De quais estados são os respondentes do projeto Termo Médicos LGPD - Projeto GTM Médico?",
    "Quantidade de respondentes por estado",
    "Quantidade de respondentes por especialidade",
    "Quais são as especialidades dos respondentes sem estado?",
    "Quantos respondentes temos na especialidade Cardiologia?",
    "Quais são os respondentes do projeto Termo Médicos LGPD - Projeto GTM Médico?"
]
for s in samples:
    if st.sidebar.button(s, use_container_width=True):
        st.session_state["q"] = s

# Caixa de pergunta
q = st.text_input("Pergunte em linguagem natural", value=st.session_state.get("q", ""))

col_run, col_clear = st.columns([1,1/3])
with col_run:
    run = st.button("Executar", type="primary", use_container_width=True)
with col_clear:
    if st.button("Limpar", use_container_width=True):
        st.session_state.clear()
        st.rerun()

def call_ask(question: str) -> dict:
    url = f"{BACKEND_URL}/ask"
    resp = requests.post(url, json={"question": question}, timeout=60)
    if resp.status_code != 200:
        # Tenta mostrar erro estruturado do backend
        try:
            err = resp.json()
        except Exception:
            err = {"error": resp.text}
        raise RuntimeError(f"HTTP {resp.status_code}: {json.dumps(err, ensure_ascii=False)}")
    return resp.json()

if run and q.strip():
    try:
        with st.spinner("Consultando…"):
            data = call_ask(q.strip())

        st.success("Pronto ✅")
        # Narração
        st.subheader("Resposta")
        st.write(data.get("narration") or "(sem narração)")

        # Plano + SQL (colapsado)
        with st.expander("🔧 Plano / SQL gerado"):
            st.json({"plan": data.get("plan"), "params": data.get("params")})
            st.code(data.get("sql") or "", language="sql")

        # Tabela (quando houver)
        rows = data.get("rows") or []
        if rows:
            df = pd.DataFrame(rows)
            st.subheader("Dados")
            st.dataframe(df, use_container_width=True)
            # Download CSV
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Baixar CSV", csv, "resultado.csv", "text/csv")

        # Gráfico (quando houver chart_url)
        chart_url = data.get("chart_url")
        if chart_url:
            st.subheader("Gráfico")
            # Monta URL absoluta
            full_url = chart_url
            if chart_url.startswith("/"):
                full_url = f"{BACKEND_URL}{chart_url}"
            # Baixa a imagem para exibir e disponibilizar download
            img_resp = requests.get(full_url, timeout=60)
            img_resp.raise_for_status()
            st.image(img_resp.content, caption=full_url, use_column_width=True)
            st.download_button("⬇️ Baixar PNG", data=io.BytesIO(img_resp.content),
                               file_name=os.path.basename(full_url),
                               mime="image/png")

    except Exception as e:
        st.error(f"Falhou: {e}")
