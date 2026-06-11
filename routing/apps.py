from django.apps import AppConfig


class RoutingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "routing"

    def ready(self):
        import os

        if os.environ.get("RUN_MAIN") or os.environ.get("WARM_INDEX") == "1":
            from .services.stations import get_station_index

            try:
                get_station_index()
            except Exception:
                pass
