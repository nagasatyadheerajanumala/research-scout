"""Native web discovery with observable search provenance, not generated URLs."""

from urllib.parse import urlsplit

from .contracts import SEARCH, strings
from .evidence import canonical
from .models import ModelError


def search_web(model, query, limit=4):
    completion = model.complete("search", "Run live web search for the supplied query. Prefer original documentation, papers, advisories, and official announcements. Make at most two native search calls. Select at most four relevant HTTPS URLs from the actual search results. Do not invent, rewrite, or construct URLs. Return selected_urls only.", {"query": query}, SEARCH, web=True)
    selected = strings(completion.data.get("selected_urls"), "selected URLs", 4, 2000)
    observed = {}
    for result in completion.search_results:
        try:
            p = urlsplit(result["url"])
            if p.scheme != "https" or not p.hostname or p.username or p.password:
                continue
            observed[canonical(result["url"])] = result
        except ValueError:
            continue
    verified, rejected = [], []
    for url in selected:
        result = observed.get(canonical(url))
        if result is None:
            rejected.append(url)
        elif canonical(url) not in {canonical(r["url"]) for r in verified}:
            verified.append(result)
    # A search result omitted by the model is not silently substituted as a selection.
    if not verified:
        raise ModelError("No selected URLs were grounded in observed web-search results")
    return verified[:limit], {"query": query, "native_queries": completion.searches,
                             "results_observed": len(observed), "selected_urls": [r["url"] for r in verified[:limit]],
                             "rejected_unobserved_urls": rejected}

