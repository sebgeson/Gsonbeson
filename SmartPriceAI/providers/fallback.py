def search_queries(brand, article_id, retailer_domain):
    """Generate targeted fallback queries, not network requests."""
    return [
        f'site:{retailer_domain} "{brand}" "{article_id}"',
        f'"{brand}" "{article_id}" "{retailer_domain}"',
        f'"{brand}" "{article_id}" shipping Sweden',
    ]
