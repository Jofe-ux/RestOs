from drf_spectacular.extensions import OpenApiAuthenticationExtension


class TenantSessionAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.tenancy.authentication.TenantSessionAuthentication"
    name = "tenantSession"

    def get_security_definition(self, auto_schema):
        return {"type": "apiKey", "in": "cookie", "name": "restoos_sid", "description": "Sesión del servidor (cookie HttpOnly)."}
