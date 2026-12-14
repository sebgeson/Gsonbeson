"""Replay the two recorded baskets locally, subject to normal price freshness."""
from pathlib import Path
from src.cli import main


if __name__ == "__main__":
    directory = Path(__file__).resolve().parent
    raise SystemExit(main([
        "review-list",
        str(directory / "s80-postnord-kassaprov-2026-12-14.json"),
        str(directory / "s80-postnord-r5w-2026-12-14.json"),
        "--reviewed-cart", "https://www.mekanika.se/kassa", "2026-12-14T01:45:47.504Z",
        "45530", "PostNord bemannat ombud", "SEK", "7506=2,5007=2", "46", "39", "0", "85",
        "--reviewed-cart", "https://www.oljemagasinet.se/kassa", "2026-12-14T01:46:19.323Z",
        "45530", "PostNord bemannat ombud", "SEK", "7506=2,5007=2", "38", "69", "0", "107",
    ]))
