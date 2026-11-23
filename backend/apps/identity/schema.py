from drf_spectacular.extensions import OpenApiAuthenticationExtension


class IdentitySessionAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.identity.authentication.IdentitySessionAuthentication"
    name = "identitySession"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "cookie",
            "name": "restoos_sid",
            "description": "Sesión del servidor con identidad autenticada (cookie HttpOnly); exige cabecera CSRF.",
        }
