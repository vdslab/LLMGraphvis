"""Compare the Gemini rates in `pricing.py` with Google's Cloud Billing Catalog.

Read-only: it prints where the table differs and never edits it (ADR 0063).
Run it in the backend container, which has the Google Cloud credentials:

    docker compose exec backend python -m app.services.llm.pricing_check

Exits 1 when a rate differs or a non-preview model is missing from the
catalog, so it can also run on a schedule. Only Vertex AI's standard (online)
text rates on the global endpoint are compared; off-peak, batch, flex and
priority SKUs are not.
"""

import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, Iterable, List, Optional

from .pricing import MODEL_PRICING, get_model_pricing
from .providers.defaults import RETIRED_GEMINI_MODELS

BILLING_API = "https://cloudbilling.googleapis.com/v1"
VERTEX_SERVICE_NAME = "Vertex AI"
TOLERANCE = 1e-6  # USD per 1M tokens

# "<model> Global Text Input - Predictions", "... - Online Predictions",
# "<model> Global Text Input Caching", "... Caching Online" and the output twin.
_SKU_PATTERN = re.compile(
    r"^(?P<model>.+?) Global Text (?P<kind>Input|Output)"
    r"(?: - (?:Online )?Predictions| (?P<cache>Caching)(?: Online)?)$"
)


@dataclass(frozen=True)
class Difference:
    model: str
    field: str
    table: Optional[float]
    catalog: Optional[float]


def catalog_name(model: str) -> str:
    """The name the billing catalog uses for a Gemini model id.

    gemini-4-hydrogen -> Gemini 4 Hydrogen, gemini-3.5-flash-lite ->
    Gemini 3.5 Flash Lite, gemini-3.1-pro-preview -> Gemini 3.1 Pro.
    """
    words = model.removesuffix("-preview").split("-")
    return " ".join(word.capitalize() for word in words)


def catalog_rates(skus: Iterable[dict]) -> Dict[str, Dict[str, float]]:
    """Standard text rates per model name, in USD per 1M tokens."""
    rates: Dict[str, Dict[str, float]] = {}
    for sku in skus:
        match = _SKU_PATTERN.match(sku.get("description", ""))
        if not match:
            continue
        try:
            tiers = sku["pricingInfo"][0]["pricingExpression"]["tieredRates"]
            unit = tiers[-1]["unitPrice"]
        except (KeyError, IndexError):
            continue
        per_token = int(unit.get("units", "0")) + unit.get("nanos", 0) / 1e9
        if match["cache"]:
            field = "cached_input"
        else:
            field = match["kind"].lower()
        rates.setdefault(match["model"], {})[field] = round(per_token * 1e6, 6)
    return rates


def priced_gemini_models(on: date) -> List[str]:
    """Gemini models in the table that are still served on `on`."""
    return sorted(
        model
        for model in MODEL_PRICING
        if model.startswith("gemini-")
        and not (
            model in RETIRED_GEMINI_MODELS and RETIRED_GEMINI_MODELS[model][1] <= on
        )
    )


def compare(catalog: Dict[str, Dict[str, float]], on: date) -> List[Difference]:
    """Where the table's rates on `on` differ from the catalog's."""
    differences = []
    for model in priced_gemini_models(on):
        price = get_model_pricing(model, "google", on)
        found = catalog.get(catalog_name(model))
        if price is None:
            continue
        if not found:
            # Preview models are often billed without a public SKU of their own.
            if not model.endswith("-preview"):
                differences.append(Difference(model, "(not in catalog)", None, None))
            continue
        for field in ("input", "cached_input", "output"):
            table = getattr(price.rates, field)
            listed = found.get(field)
            if listed is None:
                continue
            if table is None or abs(table - listed) > TOLERANCE:
                differences.append(Difference(model, field, table, listed))
    return differences


def _fetch_skus() -> List[dict]:
    import google.auth
    import google.auth.transport.requests
    import httpx

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    credentials.refresh(google.auth.transport.requests.Request())
    # No x-goog-user-project header: the catalog is public, and a quota project
    # the caller cannot use turns the request into a 403.
    headers = {"Authorization": f"Bearer {credentials.token}"}
    with httpx.Client(base_url=BILLING_API, headers=headers, timeout=60) as client:
        services = client.get("/services", params={"pageSize": 5000})
        services.raise_for_status()
        service_id = next(
            service["serviceId"]
            for service in services.json()["services"]
            if service["displayName"] == VERTEX_SERVICE_NAME
        )
        skus: List[dict] = []
        token = ""
        while True:
            params = {"pageSize": 5000, "currencyCode": "USD"}
            if token:
                params["pageToken"] = token
            page = client.get(f"/services/{service_id}/skus", params=params)
            page.raise_for_status()
            body = page.json()
            skus.extend(body.get("skus", []))
            token = body.get("nextPageToken", "")
            if not token:
                return skus


def main() -> int:
    today = datetime.now(timezone.utc).date()
    catalog = catalog_rates(_fetch_skus())
    differences = compare(catalog, today)
    checked = priced_gemini_models(today)
    unlisted = [
        m for m in checked if m.endswith("-preview") and catalog_name(m) not in catalog
    ]
    if unlisted:
        print(
            f"Preview models with no catalog SKU (not checked): {', '.join(unlisted)}"
        )
    if not differences:
        print(f"Gemini rates match the billing catalog ({today}).")
        return 0
    print(f"Differences from the billing catalog ({today}), USD per 1M tokens:")
    for diff in differences:
        if diff.table is None and diff.catalog is None:
            print(f"  {diff.model:26} {diff.field}")
        else:
            print(
                f"  {diff.model:26} {diff.field:13} "
                f"table {diff.table}  catalog {diff.catalog}"
            )
    print("Check the change, then update MODEL_PRICING in pricing.py by hand.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
