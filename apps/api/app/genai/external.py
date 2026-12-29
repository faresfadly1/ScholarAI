"""External data APIs (none of them is an LLM):

* **ROR** (Research Organization Registry, https://ror.org, CC0) — official identity of host
  universities: name, country, website, founding year, organisation types.
* **OpenAlex** (https://openalex.org, CC0) — research profile of an institution (works and
  citation counts, top research topics), useful when comparing host universities.
* **Frankfurter** (https://frankfurter.dev, European Central Bank reference rates) — converts
  stipends published in KRW/HUF/EUR into the student's currency for funding comparisons.

Every call goes through :func:`cached_get`: timeout, bounded retries with exponential backoff,
``Retry-After``-aware 429 handling, response validation, a PostgreSQL cache with TTL, and
graceful degradation to *stale* cached data (clearly flagged) when the provider is down.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.models.knowledge import ExternalApiCache

USER_AGENT = "ScholarAI/2.0 (academic project; https://github.com/faresfadly1/ScholarAI)"
PROVIDERS = {
    "ror": {"name": "Research Organization Registry (ROR)", "url": "https://ror.org"},
    "openalex": {"name": "OpenAlex", "url": "https://openalex.org"},
    "frankfurter": {
        "name": "Frankfurter (European Central Bank reference rates)",
        "url": "https://frankfurter.dev",
    },
}


class ExternalApiError(RuntimeError):
    pass


def _now():
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def http_get_json(url: str, params: dict, retries: int = 2) -> dict:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = httpx.get(
                url,
                params=params,
                timeout=settings.external_api_timeout_seconds,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                follow_redirects=True,
            )
            if response.status_code == 429:
                wait = min(float(response.headers.get("Retry-After", 2 ** (attempt + 1))), 8)
                last = ExternalApiError("rate limited (HTTP 429)")
                time.sleep(wait)
                continue
            if response.status_code >= 500:
                last = ExternalApiError(f"server error HTTP {response.status_code}")
                time.sleep(0.5 * 2**attempt)
                continue
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ExternalApiError("unexpected response shape")
            return data
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last = exc
            time.sleep(0.5 * 2**attempt)
        except (httpx.HTTPStatusError, ValueError) as exc:
            raise ExternalApiError(str(exc)) from exc
    raise ExternalApiError(f"request failed after {retries + 1} attempts: {last}")


def cached_get(db, provider: str, key: str, fetch, ttl_hours: int | None = None) -> dict:
    ttl = timedelta(hours=ttl_hours or settings.external_cache_hours)
    row = db.scalar(
        select(ExternalApiCache).where(
            ExternalApiCache.provider == provider, ExternalApiCache.cache_key == key
        )
    )
    if row and _aware(row.expires_at) > _now():
        return _envelope(provider, row.payload, row.fetched_at, cache="hit", stale=False)
    try:
        payload = fetch()
    except ExternalApiError as exc:
        if row:  # degrade gracefully to the last good response, clearly marked stale
            return _envelope(
                provider, row.payload, row.fetched_at, cache="stale", stale=True, error=str(exc)
            )
        raise
    fetched = _now()
    if row is None:
        row = ExternalApiCache(
            provider=provider,
            cache_key=key,
            payload=payload,
            fetched_at=fetched,
            expires_at=fetched + ttl,
        )
        db.add(row)
    else:
        row.payload, row.fetched_at, row.expires_at = payload, fetched, fetched + ttl
    db.commit()
    return _envelope(provider, payload, fetched, cache="miss", stale=False)


def _envelope(provider, payload, fetched_at, cache, stale, error=None):
    return {
        "provider": PROVIDERS[provider]["name"],
        "provider_url": PROVIDERS[provider]["url"],
        "fetched_at": _aware(fetched_at).isoformat(),
        "cache": cache,
        "stale": stale,
        "error": error,
        "data": payload,
    }


# ------------------------------------------------------------------------------- ROR
def ror_lookup(db, name: str) -> dict:
    def fetch():
        data = http_get_json("https://api.ror.org/v2/organizations", {"query": name})
        items = data.get("items") or []
        if not items:
            return {"match": None}
        org = items[0]
        names = org.get("names") or []
        display = next(
            (n["value"] for n in names if "ror_display" in (n.get("types") or [])),
            names[0]["value"] if names else name,
        )
        loc = (org.get("locations") or [{}])[0].get("geonames_details") or {}
        links = [
            link.get("value") for link in org.get("links") or [] if link.get("type") == "website"
        ]
        return {
            "match": {
                "ror_id": org.get("id"),
                "name": display,
                "country": loc.get("country_name"),
                "country_code": loc.get("country_code"),
                "city": loc.get("name"),
                "website": links[0] if links else None,
                "established": org.get("established"),
                "types": org.get("types"),
                "status": org.get("status"),
            },
            "candidates": len(items),
        }

    return cached_get(db, "ror", name.lower(), fetch, ttl_hours=24 * 7)


# ------------------------------------------------------------------------------- OpenAlex
def openalex_institution(db, name: str, ror_id: str | None = None) -> dict:
    def fetch():
        params = {"per-page": 1}
        if settings.openalex_api_key:
            params["api_key"] = settings.openalex_api_key
        if ror_id:
            url = f"https://api.openalex.org/institutions/ror:{ror_id.rsplit('/', 1)[-1]}"
            data = http_get_json(url, params)
            inst = data
        else:
            data = http_get_json(
                "https://api.openalex.org/institutions", {**params, "search": name}
            )
            results = data.get("results") or []
            if not results:
                return {"match": None}
            inst = results[0]
        topics = [t.get("display_name") for t in (inst.get("topics") or [])[:5]]
        counts = inst.get("counts_by_year") or []
        return {
            "match": {
                "openalex_id": inst.get("id"),
                "name": inst.get("display_name"),
                "country_code": inst.get("country_code"),
                "type": inst.get("type"),
                "homepage": inst.get("homepage_url"),
                "works_count": inst.get("works_count"),
                "cited_by_count": inst.get("cited_by_count"),
                "h_index": (inst.get("summary_stats") or {}).get("h_index"),
                "top_topics": topics,
                "recent_output": [
                    {"year": c.get("year"), "works": c.get("works_count")} for c in counts[:5]
                ],
            }
        }

    return cached_get(db, "openalex", (ror_id or name).lower(), fetch, ttl_hours=24 * 7)


# ------------------------------------------------------------------------------- Frankfurter
SUPPORTED_FX = {
    "EUR", "USD", "GBP", "TRY", "KRW", "HUF", "JPY", "CNY", "INR", "PLN", "CZK", "SEK", "CHF", "HKD",
    "CAD", "AUD", "NOK", "DKK", "IDR", "MYR", "BRL", "MXN", "ZAR",
}  # fmt: skip


def fx_rates(db, base: str, symbols: list[str]) -> dict:
    base = base.upper()
    wanted = sorted({s.upper() for s in symbols if s.upper() != base})
    if base not in SUPPORTED_FX or any(s not in SUPPORTED_FX for s in wanted):
        raise ExternalApiError("Unsupported currency")

    def fetch():
        data = http_get_json(
            "https://api.frankfurter.dev/v1/latest", {"base": base, "symbols": ",".join(wanted)}
        )
        rates = data.get("rates")
        if not isinstance(rates, dict) or not all(s in rates for s in wanted):
            raise ExternalApiError("Frankfurter response missing requested rates")
        return {"base": data.get("base"), "date": data.get("date"), "rates": rates}

    return cached_get(db, "frankfurter", f"{base}:{','.join(wanted)}", fetch, ttl_hours=12)


def convert(db, amount: float, currency: str, targets: list[str]) -> dict:
    envelope = fx_rates(db, currency, targets)
    rates = envelope["data"]["rates"]
    envelope["converted"] = {
        t.upper(): round(amount * rates[t.upper()], 2) for t in targets if t.upper() in rates
    }
    envelope["amount"], envelope["currency"] = amount, currency.upper()
    return envelope
