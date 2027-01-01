"""Public URLs and legacy link handling for Entrupe."""
from fastapi.responses import RedirectResponse

SITE = "https://entrupe.com"
LEGACY_HOSTS = {"ericentrup.com", "www.ericentrup.com", "www.entrupe.com"}


async def primary_domain(request, call_next):
    # Keep webhook deliveries and API calls on their original host.
    path = request.url.path
    navigation = not path.startswith(("/api/", "/static/")) and path != "/health"
    start = path in {"/api/auth/google/start", "/api/auth/github/start"}
    if (request.method in {"GET", "HEAD"} and request.url.hostname in LEGACY_HOSTS
            and (navigation or start)):
        raw = request.scope.get("raw_path") or path.encode()
        target = SITE + raw.decode("ascii")
        if request.url.query:
            target += "?" + request.url.query
        return RedirectResponse(target, status_code=307, headers={"Cache-Control": "no-store"})
    return await call_next(request)
