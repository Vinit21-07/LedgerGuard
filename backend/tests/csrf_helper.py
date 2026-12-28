def attach_csrf_header(client) -> None:
    """Mirror frontend apiFetch(): copy lg_csrf cookie into X-CSRF-Token header for mutations."""

    def _inject(request):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            csrf = client.cookies.get("lg_csrf")
            if csrf and "x-csrf-token" not in {k.lower() for k in request.headers.keys()}:
                request.headers["X-CSRF-Token"] = csrf

    client.event_hooks["request"].append(_inject)
