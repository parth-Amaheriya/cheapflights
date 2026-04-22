import json
import re
from pathlib import Path
from typing import Any

from lxml import html


def _normalize_text(value: str | None) -> str:
	if not value:
		return ""
	return re.sub(r"\s+", " ", value).strip()


def _first_text(node: Any, xpath: str, default: str = "") -> str:
	matches = node.xpath(xpath)
	if isinstance(matches, (str, bytes)):
		return _normalize_text(matches)
	if not matches:
		return default

	for match in matches:
		if hasattr(match, "text_content"):
			value = match.text_content()
		else:
			value = str(match)
		value = _normalize_text(value)
		if value:
			return value

	return default


def _parse_int(value: str | None) -> int | None:
	if not value:
		return None
	digits = re.sub(r"[^\d]", "", value)
	return int(digits) if digits else None


def _parse_float(value: str | None) -> float | None:
	if not value:
		return None
	match = re.search(r"\d+(?:\.\d+)?", value)
	return float(match.group(0)) if match else None


def _parse_review_text(review_text: str) -> tuple[str, int | None]:
	normalized = _normalize_text(review_text)
	if not normalized:
		return "", None

	match = re.match(r"(.+?)\s*\(([^)]+)\)$", normalized)
	if not match:
		return normalized, None

	return match.group(1).strip(), _parse_int(match.group(2))


def _parse_description(description: str) -> dict[str, Any]:
	parsed: dict[str, Any] = {
		"star_rating": None,
		"location": "",
		"review_score": None,
		"review_count": None,
	}

	if not description:
		return parsed

	star_match = re.search(
		r"(?:is|are) a?n?\s+(\d+)\s+stars?\s+property located in the\s+(.+?)\s+neighbourhood",
		description,
		re.IGNORECASE,
	)
	if star_match:
		parsed["star_rating"] = int(star_match.group(1))
		parsed["location"] = star_match.group(2).strip()

	score_match = re.search(
		r"review score of\s+([\d.]+)\s+based on\s+([\d,]+)\s+reviews?",
		description,
		re.IGNORECASE,
	)
	if score_match:
		parsed["review_score"] = float(score_match.group(1))
		parsed["review_count"] = _parse_int(score_match.group(2))

	return parsed


def _parse_hotel_card(card: Any, result_index: int) -> dict[str, Any]:
	hotel_name = _first_text(card, ".//a[contains(@class, 'c9Hnq-big-name')]")
	description = _first_text(card, ".//div[contains(@class, 'yuAt-description')]")

	location = _first_text(card, ".//div[contains(@class, 'upS4') and contains(@class, 'big-name')]")
	review_text = _first_text(card, ".//span[contains(@class, 'AFFP-des')]")
	rating_score_text = _first_text(card, ".//div[contains(@class, 'c9kNN') and contains(@class, 'mod-rating-condensed')]")
	star_text = _first_text(card, ".//span[contains(@class, 'hEI8')]")
	price_text = _normalize_text(_first_text(card, ".//div[@data-target='price']"))
	
	photo_nodes = card.xpath(".//img[contains(@class, 'c2A9T-image')]")

	description_data = _parse_description(description)
	review_label, review_count_from_label = _parse_review_text(review_text)

	if not location:
		location = description_data["location"]

	star_rating = description_data["star_rating"]
	if star_rating is None:
		star_match = re.search(r"(\d+)\s+stars?", star_text, re.IGNORECASE)
		if star_match:
			star_rating = int(star_match.group(1))

	review_score = _parse_float(rating_score_text) or description_data["review_score"]
	review_count = review_count_from_label or description_data["review_count"]

	primary_photo_url = ""
	
	for photo in photo_nodes:
		src = _normalize_text(photo.get("src"))
		alt = _normalize_text(photo.get("alt"))
		if src or alt:
			primary_photo_url = src
			break

	return {
		"result_index": result_index,
		"hotel_name": hotel_name,
		"location": location,
		"description": description,
		"review_score": review_score,
		"review_label": review_label,
		"review_count": review_count,
		"star_rating": star_rating,
		"price_text": price_text,
		"primary_photo_url": primary_photo_url,
	}


def parse_hotel_data(html_fragment: str) -> list[dict[str, Any]]:
	if not html_fragment or not html_fragment.strip():
		return []

	root = html.fromstring(html_fragment)
	hotel_cards = root.xpath(".//div[@role='group' and contains(concat(' ', normalize-space(@class), ' '), ' yuAt ')]")

	parsed_results: list[dict[str, Any]] = []
	for result_index, card in enumerate(hotel_cards, start=1):
		parsed_results.append(_parse_hotel_card(card, result_index))

	return parsed_results


def extract_hotel_results_from_page(page: Any) -> list[dict[str, Any]]:
	html_fragment = page.locator("section[aria-label='Search results']").inner_html()
	return parse_hotel_data(html_fragment)

