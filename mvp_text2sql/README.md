
# MVP Text-to-SQL (QP_12176200)

## Rodar local
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # edite com seu DBNAME (e AOAI se quiser)
uvicorn app.api:app --reload
```

Teste:
```bash
curl -X POST http://127.0.0.1:8000/ask -H "content-type: application/json"   -d '{"question":"Quantos respondentes temos nesse projeto?"}'
```

## Notas
- Chave de unicidade: **NomeCompleto** (normalizado via TRIM).
- "Sem Estado": `Estado IS NULL OR LTRIM(RTRIM(Estado))=''`.
- Sinonímias de Especialidade estão em `app/normalize.py`.
- O classificador usa Azure OpenAI se as variáveis estiverem preenchidas; caso contrário, cai numa heurística regrada.
