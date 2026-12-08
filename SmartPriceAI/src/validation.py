import re

def normalize_id(value):
    return re.sub(r"[\s-]+", "", value).upper()

def exact_match(expected_brand, expected_id, brand, article_id):
    return bool(expected_id and article_id and expected_brand and brand
                and expected_brand.strip().casefold() == brand.strip().casefold()
                and normalize_id(expected_id) == normalize_id(article_id))

def data_quality(row):
    fields = ("product_id", "price", "currency", "shipping", "fees",
              "in_stock", "vat_included", "direct_verified", "url", "observed_at")
    missing = [key for key in fields if row.get(key) is None or row.get(key) == ""]
    return {"completeness": 100 * (len(fields) - len(missing)) / len(fields),
            "missing": missing}
