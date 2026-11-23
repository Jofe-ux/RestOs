import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from channels.sessions import SessionMiddlewareStack  # noqa: E402
from django.urls import path  # noqa: E402

from apps.realtime.consumers import TenantConsumer  # noqa: E402

# La sesión (cookie HttpOnly) y el Origin se validan en el handshake. El tenant NUNCA viene en la URL ni en los mensajes.
application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(SessionMiddlewareStack(URLRouter([path("ws/", TenantConsumer.as_asgi())]))),
    }
)
