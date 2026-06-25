from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import chat, feedback, roles
from api.services import feedback_store

app = FastAPI(
    title="Business Workbench Copilot API",
    description="LLM-gestützter Assistent zur Konfiguration von Versicherungsprodukten",
    version="0.1.0"
)

# Tabelle vor der ersten /api/feedback-Anfrage anlegen
feedback_store.init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3002"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization", "X-UserId", "Access-Control-Expose-Headers"],
)

app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(roles.router, prefix="/api", tags=["roles"])
app.include_router(feedback.router, prefix="/api", tags=["feedback"])


@app.get("/")
def read_root():
    return {"message": "Business Workbench Copilot API", "version": "0.1.0"}
