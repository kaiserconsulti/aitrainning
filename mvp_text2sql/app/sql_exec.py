
from typing import Dict, Any, List
from sqlalchemy import create_engine, text
import os

from dotenv import load_dotenv
load_dotenv() 

def get_engine():
    url = os.environ["SQLALCHEMY_URL"]
    if not url:
        raise RuntimeError("SQLALCHEMY_URL não definido. Confira o arquivo .env e reinicie o uvicorn no diretório do projeto.")
    return create_engine(url, pool_pre_ping=True)

def run_sql(sql: str, params: Dict[str, Any]) -> List[Dict[str,Any]]:
    eng = get_engine()
    with eng.connect() as conn:
        res = conn.execute(text(sql), params or {})
        cols = res.keys()
        return [dict(zip(cols, row)) for row in res.fetchall()]
