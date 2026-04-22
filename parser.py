from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from lxml import html


def _normalize_text(value: str | None) -> str:
	if not value:
		return ""
	return re.sub(r"\s+", " ", value).strip()


def _parse_time(value: str) -> tuple[str, str]:
	match = re.search(r"(\d{1,2}:\d{2})(?:\s*(\+\d+))?", _normalize_text(value))
	if not match:
		return _normalize_text(value), ""
	return match.group(1), match.group(2) or ""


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


def _parse_leg(leg_node: Any) -> dict[str, str]:
	leg_label = _first_text(leg_node, ".//input[@aria-label]/@aria-label")
	carrier = _first_text(leg_node, ".//img/@alt")

	time_spans = leg_node.xpath(".//div[contains(@class, 'vmXl-mod-variant-large')]/span")
	departure_time, _ = _parse_time(time_spans[0].text_content() if len(time_spans) > 0 else "")
	arrival_time, arrival_day_offset = _parse_time(time_spans[2].text_content() if len(time_spans) > 2 else "")

	airport_blocks = leg_node.xpath(".//span[contains(@class, 'jLhY-airport-info')]")
	origin_code = _first_text(airport_blocks[0], "./span[1]/text()") if len(airport_blocks) > 0 else ""
	origin_airport = _first_text(airport_blocks[0], "./span[2]/text()") if len(airport_blocks) > 0 else ""
	destination_code = _first_text(airport_blocks[1], "./span[1]/text()") if len(airport_blocks) > 1 else ""
	destination_airport = _first_text(airport_blocks[1], "./span[2]/text()") if len(airport_blocks) > 1 else ""

	stops = _first_text(leg_node, ".//div[contains(@class, 'JWEO')]//div[contains(@class, 'vmXl-mod-variant-default')][1]")
	layover = _first_text(leg_node, ".//span[contains(@class, 'hEI8')]")
	duration = _first_text(leg_node, ".//div[contains(@class, 'xdW8')]//div[contains(@class, 'vmXl-mod-variant-default')][1]")

	return {
		"label": leg_label,
		"carrier": carrier,
		"departure_time": departure_time,
		"arrival_time": arrival_time,
		"arrival_day_offset": arrival_day_offset,
		"origin_code": origin_code,
		"origin_airport": origin_airport,
		"destination_code": destination_code,
		"destination_airport": destination_airport,
		"stops": stops,
		"layover": layover,
		"duration": duration,
	}


def parse_flight_data(html_fragment: str) -> list[dict[str, Any]]:
	"""Parse flight cards from the saved Cheapflights HTML fragment."""
	if not html_fragment or not html_fragment.strip():
		return []

	root = html.fromstring(html_fragment)
	result_cards = root.xpath(".//div[@role='group' and starts-with(@aria-label, 'Result item ')]")
	parsed_results: list[dict[str, Any]] = []

	for card in result_cards:
		result_label = _normalize_text(card.get("aria-label", ""))
		result_index_match = re.search(r"Result item (\d+)", result_label)
		leg_nodes = card.xpath(".//ol[contains(@class, 'hJSA-list')]/li[contains(@class, 'hJSA-item')]")

		parsed_results.append(
			{
				"result_index": int(result_index_match.group(1)) if result_index_match else None,
				"airline": _first_text(card, ".//div[contains(@class, 'J0g6-operator-text')]/text()"),
				"price": _first_text(card, ".//div[contains(@class, 'e2GB-price-text')]/text()"),
				"cabin": _first_text(card, ".//span[@aria-label and contains(@aria-label, 'Cabin')]/@aria-label"),
				"booking_url": _first_text(card, ".//a[contains(@class, 'oVHK-fclink')]/@href"),
				"legs": [_parse_leg(leg_node) for leg_node in leg_nodes],
			}
		)

	return parsed_results


def parse_flight_results_from_file(file_path: str | Path = "flight_results.html") -> list[dict[str, Any]]:
	"""Load a saved results fragment from disk and parse it."""
	return parse_flight_data(Path(file_path).read_text(encoding="utf-8"))


def extract_json_from_page(page: Any) -> list[dict[str, Any]]:
	"""Convenience helper for Playwright pages."""
	html_fragment = page.locator("div[id='flight-results-list-wrapper']").inner_html()
	return parse_flight_data(html_fragment)


if __name__ == "__main__":
	data = parse_flight_results_from_file()
	print(json.dumps(data, indent=2, ensure_ascii=True))
