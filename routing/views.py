from __future__ import annotations

import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .services.geocode import GeocodingError
from .services.osrm import RoutingError
from .services.planner import PlanningError
from .services.planner_api import build_route_plan


def _parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _read_params(request):
    data = {}
    if request.method == "POST":
        if request.content_type and "application/json" in request.content_type:
            try:
                data = json.loads(request.body or "{}")
            except json.JSONDecodeError:
                data = {}
        else:
            data = request.POST.dict()
    return {**request.GET.dict(), **data}


@require_http_methods(["GET", "POST"])
def route_api(request):
    params = _read_params(request)

    start = params.get("start") or params.get("origin")
    finish = params.get("finish") or params.get("destination") or params.get("end")

    start_lat = _parse_float(params.get("start_lat"))
    start_lon = _parse_float(params.get("start_lon"))
    finish_lat = _parse_float(params.get("finish_lat"))
    finish_lon = _parse_float(params.get("finish_lon"))

    start_coord = (start_lat, start_lon) if None not in (start_lat, start_lon) else None
    finish_coord = (
        (finish_lat, finish_lon) if None not in (finish_lat, finish_lon) else None
    )

    if not (start or start_coord) or not (finish or finish_coord):
        return JsonResponse(
            {
                "error": "Provide 'start' and 'finish' (place names) or "
                "start_lat/start_lon and finish_lat/finish_lon."
            },
            status=400,
        )

    include_geometry = str(params.get("geometry", "true")).lower() != "false"

    try:
        result = build_route_plan(
            start=start,
            finish=finish,
            start_coord=start_coord,
            finish_coord=finish_coord,
            include_geometry=include_geometry,
        )
    except GeocodingError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except RoutingError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    except PlanningError as exc:
        return JsonResponse({"error": str(exc)}, status=422)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(result, json_dumps_params={"ensure_ascii": False})


@require_http_methods(["GET"])
def index(request):
    return render(request, "routing/index.html")


@require_http_methods(["GET"])
def map_view(request):
    params = request.GET.dict()
    context = {
        "start": params.get("start", ""),
        "finish": params.get("finish", ""),
        "range_miles": settings.VEHICLE_RANGE_MILES,
        "mpg": settings.VEHICLE_MPG,
    }
    return render(request, "routing/map.html", context)
