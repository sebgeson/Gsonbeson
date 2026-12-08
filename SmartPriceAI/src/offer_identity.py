from dataclasses import dataclass

@dataclass(frozen=True)
class OfferIdentity:
    retailer: str
    listing_id: str
    product_id: str

    def __post_init__(self):
        if not all(isinstance(v, str) and v.strip() for v in
                   (self.retailer, self.listing_id, self.product_id)):
            raise ValueError("Offer identity requires nonempty fields")
