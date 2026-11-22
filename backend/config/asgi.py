import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter  # noqa: E402

# Fase 0: solo HTTP. Los consumidores WebSocket (con contexto de tenant) llegan en la fase 3.
application = ProtocolTypeRouter({"http": django_asgi_app})
