"""31 Dec 2026 (Clipping Lab #6, lab only): simulate a day when every free Gemini model is out of daily quota.

Loaded by Python at start-up when this folder is on PYTHONPATH and CLIPS_SIM_QUOTA_OUT=1. Every request to the Gemini
API gets the answer Google gives a spent free tier (HTTP 429 with "PerDay"), with no network call and no real key; the
model list (needed to choose a model) is answered with three fake Flash names. Nothing else is touched, so Kick, Twitch
and GitHub requests run for real. This is the path the quota fallbacks (#348, #366, #373) claim to handle.
"""
import atexit, io, json, os, sys, urllib.error, urllib.request

if os.environ.get("CLIPS_SIM_QUOTA_OUT") == "1":
    _real = urllib.request.urlopen
    _n = {"429": 0, "models": 0}
    _BODY = json.dumps({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded for metric: "
                        "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 0 (simulated)",
                        "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}).encode()
    _MODELS = json.dumps({"models": [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}
                                     for m in ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.8-flash-lite")]}).encode()

    def _urlopen(req, *a, **k):
        url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
        if "generativelanguage.googleapis.com" in url:
            if url.split("?")[0].endswith("/models"):
                _n["models"] += 1
                return io.BytesIO(_MODELS)
            _n["429"] += 1
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(_BODY))
        return _real(req, *a, **k)

    urllib.request.urlopen = _urlopen
    print(f"[sim] quota-out shim active in {os.path.basename(sys.argv[0] or 'python')}", file=sys.stderr, flush=True)
    atexit.register(lambda: (_n["429"] or _n["models"]) and print(f"[sim] Gemini calls answered with 429 PerDay: {_n['429']}, "
                                                                  f"model lists: {_n['models']}", file=sys.stderr, flush=True))
