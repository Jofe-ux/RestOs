class PlatformRouter:
    """Los modelos de la app ``tenancy`` (tablas de plataforma) usan el alias ``platform``.

    Las migraciones se aplican una sola vez, en el alias ``default`` (con credenciales de propietario).
    """

    platform_app_labels = {"tenancy", "identity", "billing", "provisioning", "platform_admin"}

    def db_for_read(self, model, **hints):
        return "platform" if model._meta.app_label in self.platform_app_labels else None

    db_for_write = db_for_read

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "default"
