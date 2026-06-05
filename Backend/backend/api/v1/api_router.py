from fastapi import APIRouter
from api.v1.auth import auth, maintenance
from api.v1.endpoints import (
    multi_language_translation,
    speech_to_text,
    text_to_speech,
    doc_query,
    sop_compendium,
    llm_chatbot,
    feedback,
    summariser,
    messages,
    markdown_export,
    aiaas,
    analytics,
    notifications,
    notification_ws,
    alert_webhook,
)

# from api.v1.multi_language_translation import mlt_endpoints
# from api.v1.pptx.api import endpoints

api_router = APIRouter()
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(maintenance.router, tags=["maintenance"])
# api_router.include_router(speech_to_text.router, tags=["proxy_speech_to_text"])
# api_router.include_router(text_to_speech.router, tags=["proxy_text_to_speech"])
# api_router.include_router(
# multi_language_translation.router, tags=["proxy_multi_language_translation"]
# )
# api_router.include_router(mlt_endpoints.router, tags=["multi_language_translation"])
# api_router.include_router(endpoints.router, tags=["ppt_generator"], prefix="/api")
api_router.include_router(doc_query.router, tags=["doc_query"])
api_router.include_router(sop_compendium.router, prefix="/sop", tags=["sop_compendium"])
api_router.include_router(llm_chatbot.router, tags=["llm_chatbot"])
api_router.include_router(feedback.router, tags=["feedback"])
api_router.include_router(summariser.router, tags=["summariser"])
api_router.include_router(markdown_export.router, tags=["markdown_export"])
api_router.include_router(multi_language_translation.router, tags=["multi_language_translation"])
api_router.include_router(messages.router)
api_router.include_router(aiaas.router, prefix="/aiaas", tags=["aiaas"])
api_router.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])
api_router.include_router(notifications.router, tags=["notifications"])
api_router.include_router(notification_ws.router, tags=["notifications"])
api_router.include_router(alert_webhook.router, tags=["alerts"])
