
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from typing import Dict
from app.classify import classify
from app.build_sql import build_sql
from app.sql_exec import run_sql
from app.verbalize import narrate
from app.charts import bar_chart
from dotenv import load_dotenv
from app.classify import aoai_status

load_dotenv(override=True)  # carrega .env quando o uvicorn sobe

app = FastAPI(title="MVP Text-to-SQL (QP_12176200)")

app.mount("/static", StaticFiles(directory="static"), name="static")

class AskReq(BaseModel):
    question: str

@app.get("/healthz")
def healthz():
    return {"ok": True}

@app.get("/diag/db")
def diag_db():
    try:
        rows = run_sql("SELECT DB_NAME() AS db, SUSER_SNAME() AS login, CURRENT_USER AS [user];", {})
        return {"info": rows}
    except Exception as e:
        import traceback
        return JSONResponse(status_code=500, content={"error": str(e), "trace": traceback.format_exc()})

@app.get("/diag/env")
def diag_env():
    import os, re
    url = os.getenv("SQLALCHEMY_URL","")
    masked = re.sub(r"://([^:]+):([^@]+)@", lambda m: f"://{m.group(1)}:***@", url)
    return {"SQLALCHEMY_URL_present": bool(url), "sqlalchemy_url_masked": masked}

@app.get("/diag/sample")
def diag_sample():
    try:
        rows = run_sql("SELECT TOP 3 Projeto, Estado, NomeCompleto, Documento, Especialidade FROM dbo.QP_12176200;", {})
        return {"rows": rows}
    except Exception as e:
        import traceback
        return JSONResponse(status_code=500, content={"error": str(e), "trace": traceback.format_exc()})

@app.get("/diag/aoai")
def diag_aoai():
    return aoai_status()

@app.post("/ask")
def ask(req: AskReq):
    try:
        plan = classify(req.question)
        sql, params = build_sql(plan)
        rows = run_sql(sql, params)
        text = narrate(req.question, plan, rows)

        chart_url = None
        if (plan.get("op") or "").upper() == "GROUP_COUNT" and rows:
            dim = (plan.get("group_by") or ["grupo"])[0]
            title = f"Respondentes por {dim}"
            chart_url = bar_chart(dim.lower(), title, rows)

        return {
            "plan": plan, "sql": sql, "params": params,
            "rows": rows, "narration": text,
            "chart_url": chart_url
        }

    except Exception as e:
        import traceback
        return JSONResponse(status_code=500, content={
            "error": str(e),
            "trace": traceback.format_exc()
        })

