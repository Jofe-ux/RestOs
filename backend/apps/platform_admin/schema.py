from drf_spectacular.extensions import OpenApiAuthenticationExtension


class PlatformSessionAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.platform_admin.api.base.PlatformSessionAuthentication"
    name = "platformSession"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "restoos_sid",
            "description": "Sesión de personal de plataforma (con segundo factor); exige cabecera CSRF.",
        }
