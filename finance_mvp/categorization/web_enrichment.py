from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from typing import Protocol
from urllib import error, parse, request

from finance_mvp.domain.models import WebEnrichmentResult


class WebLookupClient(Protocol):
    def __call__(self, lookup_key: str, raw_description: str) -> WebEnrichmentResult | None: ...


class WebLookupProviderFactory(Protocol):
    def __call__(self) -> WebLookupClient | None: ...


def _env_flag(name: str, default: bool) -> bool:
    raw_value = os.getenv(name, "").strip().lower()
    if raw_value in {"1", "true", "yes", "on"}:
        return True
    if raw_value in {"0", "false", "no", "off"}:
        return False
    return default


def _loopback_like_host(host: str) -> bool:
    lowered = host.strip().lower()
    return lowered in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _proxy_environment() -> dict[str, str]:
    proxies: dict[str, str] = {}
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        value = os.getenv(name, "").strip()
        if value:
            proxies[name] = value
    return proxies


def _parse_endpoint(url: str) -> dict[str, object]:
    parsed = parse.urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port
    if port is None and parsed.scheme == "https":
        port = 443
    elif port is None and parsed.scheme == "http":
        port = 80
    return {
        "url": url,
        "scheme": parsed.scheme,
        "host": host,
        "port": port or "",
        "path": parsed.path or "/",
        "is_loopback": _loopback_like_host(host),
    }


def should_use_environment_proxy(api_url: str) -> bool:
    endpoint = _parse_endpoint(api_url)
    if endpoint["is_loopback"]:
        return True
    proxy_override = os.getenv("FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY", "").strip()
    if proxy_override:
        return _env_flag("FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY", True)
    proxy_details = _proxy_environment()
    proxy_targets = [value for key, value in proxy_details.items() if key != "NO_PROXY"]
    if any(_parse_endpoint(value)["is_loopback"] for value in proxy_targets):
        return False
    return True


def describe_provider_configuration(
    *,
    provider_name: str,
    api_url: str,
    timeout_seconds: float,
    user_agent: str,
    use_environment_proxy: bool | None = None,
) -> dict[str, object]:
    endpoint = _parse_endpoint(api_url)
    env_proxy = _proxy_environment()
    effective_use_environment_proxy = (
        should_use_environment_proxy(api_url) if use_environment_proxy is None else use_environment_proxy
    )
    proxy_targets = [
        {
            "env_var": name,
            "url": value,
            "host": _parse_endpoint(value)["host"],
            "port": _parse_endpoint(value)["port"],
            "is_loopback": _parse_endpoint(value)["is_loopback"],
        }
        for name, value in env_proxy.items()
        if name != "NO_PROXY"
    ]
    loopback_proxy_detected = any(bool(item["is_loopback"]) for item in proxy_targets)
    return {
        "provider_name": provider_name,
        "api_url": endpoint["url"],
        "base_url": f"{endpoint['scheme']}://{endpoint['host']}" + (
            f":{endpoint['port']}" if endpoint["port"] else ""
        ),
        "scheme": endpoint["scheme"],
        "host": endpoint["host"],
        "port": endpoint["port"],
        "path": endpoint["path"],
        "is_loopback_endpoint": endpoint["is_loopback"],
        "endpoint_kind": "localhost" if endpoint["is_loopback"] else "remote",
        "depends_on_local_helper_service": bool(endpoint["is_loopback"]),
        "configuration_path": {
            "provider_env_var": "FINANCE_MVP_WEB_ENRICHMENT_PROVIDER",
            "api_url_env_var": "FINANCE_MVP_WEB_ENRICHMENT_API_URL",
            "timeout_env_var": "FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS",
            "proxy_mode_env_var": "FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY",
        },
        "timeout_seconds": timeout_seconds,
        "user_agent": user_agent,
        "environment_proxy_detected": bool(proxy_targets),
        "environment_proxy_targets": proxy_targets,
        "no_proxy": env_proxy.get("NO_PROXY", ""),
        "loopback_proxy_detected": loopback_proxy_detected,
        "use_environment_proxy": effective_use_environment_proxy,
        "proxy_mode": "environment" if effective_use_environment_proxy else "direct",
        "configuration_source": {
            "provider": os.getenv("FINANCE_MVP_WEB_ENRICHMENT_PROVIDER", "").strip() or "default:duckduckgo",
            "api_url": (
                "env:FINANCE_MVP_WEB_ENRICHMENT_API_URL"
                if os.getenv("FINANCE_MVP_WEB_ENRICHMENT_API_URL", "").strip()
                else "default:https://api.duckduckgo.com/"
            ),
            "timeout_seconds": (
                "env:FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS"
                if os.getenv("FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS", "").strip()
                else "default:4.0"
            ),
            "proxy_mode": (
                "env:FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY"
                if os.getenv("FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY", "").strip()
                else (
                    "auto:direct_due_to_loopback_proxy"
                    if loopback_proxy_detected and not effective_use_environment_proxy
                    else "auto:environment"
                )
            ),
        },
    }


@dataclass(frozen=True)
class SafeDuckDuckGoMerchantLookupProvider:
    timeout_seconds: float = 4.0
    api_url: str = "https://api.duckduckgo.com/"
    user_agent: str = "FinanceAgentMVP/1.0"
    use_environment_proxy: bool | None = None

    def __call__(self, lookup_key: str, raw_description: str) -> WebEnrichmentResult | None:
        query = build_search_query(raw_description)
        if not query:
            return None
        payload = self._fetch_payload(query)
        if payload is None:
            return None
        business_text, website = _extract_business_context(payload)
        category_match = _classification_override_for_heading(str(payload.get("Heading", "") or ""))
        if category_match is None:
            category_match = _classify_business_text(" ".join(part for part in (query, business_text, website) if part))
        if category_match is None:
            return None
        category, subcategory, business_type, confidence = category_match
        return normalize_enrichment_result(
            lookup_key=lookup_key,
            canonical_merchant=_canonicalize_merchant_name(payload.get("Heading", ""), query),
            payment_type=_infer_payment_type(raw_description),
            category=category,
            subcategory=subcategory,
            confidence=confidence,
            provider_name="duckduckgo_instant_answer",
            source="web_enrichment",
            inferred_website=website,
            inferred_business_type=business_type,
        )

    def _fetch_payload(self, query: str) -> dict[str, object] | None:
        payload, _trace = self._fetch_payload_with_trace(query)
        return payload

    def _fetch_payload_with_trace(self, query: str) -> tuple[dict[str, object] | None, dict[str, object]]:
        url = f"{self.api_url}?{parse.urlencode({'q': query, 'format': 'json', 'no_html': '1', 'skip_disambig': '1'})}"
        req = request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": self.user_agent,
            },
        )
        trace: dict[str, object] = {
            "request_url": url,
            "network_attempted": True,
            "response_status": "",
            "exception_type": "",
            "exception_message": "",
            "failure_category": "",
            "payload_state": "",
            "provider_configuration": self.describe_configuration(),
        }
        try:
            with self._build_opener().open(req, timeout=self.timeout_seconds) as response:
                trace["response_status"] = str(getattr(response, "status", "200"))
                payload_text = response.read().decode("utf-8")
                if not payload_text.strip():
                    trace["failure_category"] = "empty_result"
                    trace["payload_state"] = "empty_response_body"
                    return None, trace
                try:
                    payload = json.loads(payload_text)
                except ValueError as exc:
                    trace["exception_type"] = type(exc).__name__
                    trace["exception_message"] = str(exc)
                    trace["failure_category"] = "parsing"
                    trace["payload_state"] = "invalid_json"
                    return None, trace
                if not isinstance(payload, dict):
                    trace["failure_category"] = "parsing"
                    trace["payload_state"] = f"unexpected_payload_type:{type(payload).__name__}"
                    return None, trace
                if not payload:
                    trace["failure_category"] = "empty_result"
                    trace["payload_state"] = "empty_json_object"
                    return None, trace
                trace["payload_state"] = "json_object"
                return payload, trace
        except TimeoutError as exc:
            trace["exception_type"] = type(exc).__name__
            trace["exception_message"] = str(exc)
            trace["failure_category"] = "connectivity"
            return None, trace
        except (error.HTTPError, error.URLError) as exc:
            trace["exception_type"] = type(exc).__name__
            trace["exception_message"] = str(exc)
            if isinstance(exc, error.HTTPError):
                trace["response_status"] = str(exc.code)
                trace["failure_category"] = "http_error"
            else:
                trace["failure_category"] = "connectivity"
            return None, trace

    def debug_lookup(self, lookup_key: str, raw_description: str) -> dict[str, object]:
        normalization = describe_search_query_normalization(raw_description)
        query = normalization["query"]
        trace: dict[str, object] = {
            "query": query,
            "normalization": normalization,
            "network_attempted": False,
            "response_status": "",
            "exception_type": "",
            "exception_message": "",
            "raw_provider_result": {},
            "result": None,
            "provider_reason": "",
            "failure_category": "",
            "provider_configuration": self.describe_configuration(),
        }
        if not query:
            trace["provider_reason"] = "Query normalization produced an empty search string."
            trace["failure_category"] = "empty_result"
            return trace

        payload, fetch_trace = self._fetch_payload_with_trace(query)
        trace.update(fetch_trace)
        if payload is None:
            failure_category = str(trace.get("failure_category", "") or "empty_result")
            if failure_category == "connectivity":
                trace["provider_reason"] = "Provider request failed before any payload was returned."
            elif failure_category == "parsing":
                trace["provider_reason"] = "Provider returned content, but it could not be parsed safely."
            elif failure_category == "http_error":
                trace["provider_reason"] = "Provider returned an HTTP error response."
            else:
                trace["provider_reason"] = "Provider request did not return a usable payload."
            return trace

        business_text, website = _extract_business_context(payload)
        trace["raw_provider_result"] = _summarize_payload(payload)
        category_match = _classification_override_for_heading(str(payload.get("Heading", "") or ""))
        if category_match is None:
            category_match = _classify_business_text(" ".join(part for part in (query, business_text, website) if part))
        if category_match is None:
            trace["provider_reason"] = "Provider returned content, but classification did not match a supported category."
            trace["failure_category"] = "classification_miss"
            return trace

        category, subcategory, business_type, confidence = category_match
        trace["result"] = normalize_enrichment_result(
            lookup_key=lookup_key,
            canonical_merchant=_canonicalize_merchant_name(payload.get("Heading", ""), query),
            payment_type=_infer_payment_type(raw_description),
            category=category,
            subcategory=subcategory,
            confidence=confidence,
            provider_name="duckduckgo_instant_answer",
            source="web_enrichment",
            inferred_website=website,
            inferred_business_type=business_type,
        )
        trace["provider_reason"] = "Provider returned a classified enrichment result."
        return trace

    def describe_configuration(self) -> dict[str, object]:
        return describe_provider_configuration(
            provider_name="SafeDuckDuckGoMerchantLookupProvider",
            api_url=self.api_url,
            timeout_seconds=self.timeout_seconds,
            user_agent=self.user_agent,
            use_environment_proxy=self._effective_use_environment_proxy(),
        )

    def _effective_use_environment_proxy(self) -> bool:
        if self.use_environment_proxy is not None:
            return self.use_environment_proxy
        return should_use_environment_proxy(self.api_url)

    def _build_opener(self):
        proxy_handler = request.ProxyHandler() if self._effective_use_environment_proxy() else request.ProxyHandler({})
        return request.build_opener(proxy_handler)


@dataclass
class OptionalWebMerchantEnricher:
    lookup_client: WebLookupClient | None = None
    last_lookup_trace: dict[str, object] | None = None

    def lookup(self, lookup_key: str, raw_description: str) -> WebEnrichmentResult | None:
        if self.lookup_client is None:
            self.last_lookup_trace = {
                "network_attempted": False,
                "response_status": "",
                "exception_type": "",
                "exception_message": "",
                "failure_category": "provider_unavailable",
                "provider_name": "",
                "query": "",
            }
            return None
        client = self.lookup_client
        if hasattr(client, "debug_lookup"):
            trace = client.debug_lookup(lookup_key, raw_description)
            self.last_lookup_trace = {
                "network_attempted": bool(trace.get("network_attempted", False)),
                "response_status": str(trace.get("response_status", "")),
                "exception_type": str(trace.get("exception_type", "")),
                "exception_message": str(trace.get("exception_message", "")),
                "failure_category": str(trace.get("failure_category", "")),
                "provider_name": str(trace.get("provider_configuration", {}).get("provider_name", "")),
                "query": str(trace.get("query", "")),
            }
            result = trace.get("result")
            return result if isinstance(result, WebEnrichmentResult) else None
        try:
            result = client(lookup_key, raw_description)
            self.last_lookup_trace = {
                "network_attempted": True,
                "response_status": "",
                "exception_type": "",
                "exception_message": "",
                "failure_category": "" if result is not None else "empty_result",
                "provider_name": client.__class__.__name__,
                "query": build_search_query(raw_description),
            }
            return result
        except Exception as exc:
            self.last_lookup_trace = {
                "network_attempted": True,
                "response_status": "",
                "exception_type": type(exc).__name__,
                "exception_message": str(exc),
                "failure_category": "connectivity",
                "provider_name": client.__class__.__name__,
                "query": build_search_query(raw_description),
            }
            return None


def build_default_lookup_client() -> WebLookupClient | None:
    if os.getenv("FINANCE_MVP_WEB_ENRICHMENT_PROVIDER", "").strip().lower() in {"", "duckduckgo"}:
        if os.getenv("FINANCE_MVP_DISABLE_WEB_ENRICHMENT", "").strip().lower() in {"1", "true", "yes"}:
            return None
        return SafeDuckDuckGoMerchantLookupProvider(
            timeout_seconds=_env_float("FINANCE_MVP_WEB_ENRICHMENT_TIMEOUT_SECONDS", 4.0),
            api_url=os.getenv("FINANCE_MVP_WEB_ENRICHMENT_API_URL", "https://api.duckduckgo.com/").strip()
            or "https://api.duckduckgo.com/",
            use_environment_proxy=(
                _env_flag("FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY", True)
                if os.getenv("FINANCE_MVP_WEB_ENRICHMENT_USE_ENV_PROXY", "").strip()
                else None
            ),
        )
    return None


def build_default_web_enricher(factory: WebLookupProviderFactory | None = None) -> OptionalWebMerchantEnricher:
    provider_factory = factory or build_default_lookup_client
    return OptionalWebMerchantEnricher(lookup_client=provider_factory())


def normalize_enrichment_result(
    *,
    lookup_key: str,
    canonical_merchant: str,
    payment_type: str,
    category: str,
    subcategory: str,
    confidence: Decimal | str,
    provider_name: str,
    source: str = "web_enrichment",
    inferred_website: str = "",
    inferred_business_type: str = "",
) -> WebEnrichmentResult:
    return WebEnrichmentResult(
        lookup_key=lookup_key,
        canonical_merchant=canonical_merchant.strip(),
        payment_type=payment_type.strip(),
        category=category.strip(),
        subcategory=subcategory.strip(),
        confidence=confidence if isinstance(confidence, Decimal) else Decimal(str(confidence)),
        provider_name=provider_name.strip() or "unknown",
        source=source,
        inferred_website=inferred_website.strip(),
        inferred_business_type=inferred_business_type.strip(),
    )


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


def build_search_query(raw_description: str) -> str:
    return describe_search_query_normalization(raw_description)["query"]


def describe_search_query_normalization(raw_description: str) -> dict[str, object]:
    merchant_segment = re.split(r"\|", raw_description, maxsplit=1)[0]
    legacy_without_transaction_number = re.sub(
        r"\btransaction no\.?\s*[A-Z0-9-]+\b",
        " ",
        merchant_segment,
        flags=re.IGNORECASE,
    )
    legacy_without_long_numbers = re.sub(r"\b\d{4,}\b", " ", legacy_without_transaction_number)
    legacy_without_payment_noise = re.sub(
        r"\b(card|payment|debit|credit|transaction|amount|costs|exchange rate|ebill|e-bill)\b",
        " ",
        legacy_without_long_numbers,
        flags=re.IGNORECASE,
    )
    legacy_query = re.sub(r"\s+", " ", legacy_without_payment_noise).strip(" ;,-")[:120]
    without_transaction_number = re.sub(
        r"\btransaction no\.?\s*[A-Z0-9-]+\b",
        " ",
        merchant_segment,
        flags=re.IGNORECASE,
    )
    without_payment_noise_with_location = re.sub(
        r"\b(card|payment|debit|credit|transaction|amount|costs|exchange rate|ebill|e-bill)\b",
        " ",
        without_transaction_number,
        flags=re.IGNORECASE,
    )
    without_long_numbers = re.sub(r"\b\d{4,}\b", " ", without_transaction_number)
    without_payment_noise = re.sub(
        r"\b(card|payment|debit|credit|transaction|amount|costs|exchange rate|ebill|e-bill)\b",
        " ",
        without_long_numbers,
        flags=re.IGNORECASE,
    )
    merchant_parts = [
        part.strip() for part in re.split(r"[;,]", without_payment_noise_with_location) if part.strip()
    ]
    merchant_name = _normalize_merchant_query(merchant_parts[0] if merchant_parts else without_payment_noise)
    location_parts = [_clean_search_component(part) for part in merchant_parts[1:]]
    if _brand_query_override(without_payment_noise_with_location):
        location_parts = []
    location = _normalize_location_hint(location_parts)
    query = " ".join(part for part in (merchant_name, location) if part).strip()
    return {
        "raw_description": raw_description,
        "merchant_segment": merchant_segment,
        "without_transaction_number": without_transaction_number.strip(),
        "without_long_numbers": without_long_numbers.strip(),
        "without_payment_noise": without_payment_noise.strip(),
        "without_payment_noise_with_location": without_payment_noise_with_location.strip(),
        "legacy_query": legacy_query,
        "merchant_name": merchant_name,
        "location_hint": location,
        "query": query[:120],
    }


def _clean_search_component(value: str) -> str:
    cleaned = value
    cleaned = re.sub(r"\b\d{6,}\b", " ", cleaned)
    cleaned = re.sub(r"[^A-Za-z0-9 ]+", " ", cleaned)
    cleaned = re.sub(r"\bst\b", "Saint", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _normalize_merchant_query(value: str) -> str:
    override = _brand_query_override(value)
    if override:
        return override
    return _clean_search_component(value)


def _brand_query_override(value: str) -> str:
    lowered = value.lower()
    if "drinks of the world" in lowered:
        return "Drinks of the World"
    if "puregym" in lowered:
        return "PureGym"
    if "uber eats" in lowered:
        return "Uber Eats"
    if "uber" in lowered:
        return "Uber"
    if "mobility" in lowered:
        return "Mobility"
    if "denner" in lowered:
        return "Denner"
    return ""


def _normalize_location_hint(parts: list[str]) -> str:
    country = ""
    location_tokens: list[str] = []
    for part in parts:
        if not part:
            continue
        if re.fullmatch(r"(CH|Switzerland)", part, flags=re.IGNORECASE):
            country = "Switzerland"
            continue
        postal_and_city = re.fullmatch(r"(?:(\d{4,5})\s+)?([A-Za-z ]+)", part)
        if postal_and_city is not None:
            postal_code = postal_and_city.group(1) or ""
            city = re.sub(r"\s+", " ", postal_and_city.group(2)).strip()
            if city:
                location_tokens.append(city.title())
            if postal_code and not country:
                if len(postal_code) == 4:
                    country = "Switzerland"
                elif len(postal_code) == 5:
                    country = "France"
            continue
        location_tokens.append(part.title())
    if country:
        location_tokens.append(country)
    deduped: list[str] = []
    seen: set[str] = set()
    for token in location_tokens:
        lowered = token.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        deduped.append(token)
    return " ".join(deduped)


def _extract_business_context(payload: dict[str, object]) -> tuple[str, str]:
    text_parts: list[str] = []
    for key in ("AbstractText", "Heading"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            text_parts.append(value.strip())

    related_topics = payload.get("RelatedTopics")
    if isinstance(related_topics, list):
        for item in related_topics:
            if not isinstance(item, dict):
                continue
            text = item.get("Text")
            if isinstance(text, str) and text.strip():
                text_parts.append(text.strip())
                break
            topics = item.get("Topics")
            if isinstance(topics, list):
                nested = next(
                    (
                        nested_item.get("Text", "").strip()
                        for nested_item in topics
                        if isinstance(nested_item, dict) and isinstance(nested_item.get("Text"), str) and nested_item.get("Text", "").strip()
                    ),
                    "",
                )
                if nested:
                    text_parts.append(nested)
                    break

    website = ""
    for key in ("AbstractURL", "FirstURL"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            website = value.strip()
            break
    return (" ".join(text_parts), website)


def _classification_override_for_heading(heading: str) -> tuple[str, str, str, Decimal] | None:
    normalized = heading.strip().lower()
    if normalized == "uber":
        return ("Transport", "Public Transport", "transport", Decimal("0.84"))
    if normalized == "uber eats":
        return ("Dining", "", "food_delivery", Decimal("0.84"))
    return None


def _summarize_payload(payload: dict[str, object]) -> dict[str, Any]:
    business_text, website = _extract_business_context(payload)
    return {
        "heading": payload.get("Heading", "") if isinstance(payload.get("Heading"), str) else "",
        "abstract_text": payload.get("AbstractText", "") if isinstance(payload.get("AbstractText"), str) else "",
        "business_text": business_text,
        "website": website,
    }


def _classify_business_text(text: str) -> tuple[str, str, str, Decimal] | None:
    normalized = text.lower()
    keyword_map: tuple[tuple[tuple[str, ...], tuple[str, str, str, Decimal]], ...] = (
        (
            ("food delivery", "delivery platform", "takeaway", "grubhub", "doordash", "deliveroo", "just eat"),
            ("Dining", "", "food_delivery", Decimal("0.84")),
        ),
        (
            ("grocery", "supermarket", "food retailer", "migros", "coop", "lidl", "aldi"),
            ("Groceries", "", "grocery_retailer", Decimal("0.84")),
        ),
        (
            ("restaurant", "cafe", "bakery", "brasserie", "bar", "coffee", "food service"),
            ("Dining", "", "food_service", Decimal("0.82")),
        ),
        (
            ("pharmacy", "clinic", "medical", "dentist", "hospital", "health"),
            ("Health", "", "healthcare", Decimal("0.82")),
        ),
        (
            ("railway", "transport", "bus", "tram", "transit", "train", "postauto"),
            ("Transport", "Public Transport", "transport", Decimal("0.84")),
        ),
        (("insurance", "insurer", "krankenkasse"), ("Insurance", "", "insurance", Decimal("0.86"))),
        (
            ("telecom", "mobile network", "internet service provider", "telecommunications"),
            ("Utilities", "Telecom", "telecom", Decimal("0.84")),
        ),
        (
            ("tax authority", "municipality", "canton", "government", "revenue service"),
            ("Taxes", "", "public_authority", Decimal("0.85")),
        ),
        (
            ("bank", "broker", "investment", "asset management", "wealth management"),
            ("Investments", "", "financial_services", Decimal("0.78")),
        ),
        (("retail", "store", "shop", "fashion", "department store", "ecommerce"), ("Shopping", "", "retail", Decimal("0.76"))),
    )
    for keywords, classification in keyword_map:
        if any(keyword in normalized for keyword in keywords):
            return classification
    return None


def _canonicalize_merchant_name(heading: str, fallback: str) -> str:
    candidate = heading.strip() or fallback.strip()
    candidate = re.sub(r"\s+", " ", candidate)
    return candidate[:120]


def _infer_payment_type(raw_description: str) -> str:
    lowered = raw_description.lower()
    if "debit card" in lowered or "card payment" in lowered:
        return "card"
    if "e-bill" in lowered or "ebill" in lowered:
        return "e_bill"
    if "standing order" in lowered:
        return "standing_order"
    if "atm" in lowered or "cash withdrawal" in lowered:
        return "cash"
    if "salary" in lowered or "lohn" in lowered:
        return "salary"
    if "fee" in lowered:
        return "fee"
    return ""
