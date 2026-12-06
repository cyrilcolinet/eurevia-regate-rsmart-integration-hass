"""Tests for MQTT topic helpers."""

from eurevia_regate_rsmart.const import (
    Z2M_NETWORKMAP_RESPONSE_TOPIC,
    diagnostic_topics,
    parse_hub_info,
    parse_hvac_device_id,
    topic_embedded_device,
    topic_global_health,
    topic_hub_log,
    topic_hvac_devices,
    topic_hvac_root,
    topic_hvac_set,
    topic_info,
    topic_zigbee_devices,
    topic_zones,
)


def test_topic_helpers_use_prefix():
    assert topic_zones("local") == "local/zones"
    assert topic_zigbee_devices("local") == "local/zigbee/devices"
    assert topic_hvac_devices("local") == "local/hvac/devices/+"
    assert topic_hvac_set("local", "10") == "local/hvac/devices/10/set"
    assert topic_info("local") == "local/info"
    assert topic_hub_log("local") == "local/logs"
    assert topic_global_health("local") == "local/global/health"
    assert topic_embedded_device("local") == "local/embedded/devices/0"
    # The system flags sit on the bare topic, outside the `/devices/+` subtree.
    assert topic_hvac_root("local") == "local/hvac"


def test_only_the_watchdog_topics_are_exempt_from_the_liveness_stamp():
    quiet = diagnostic_topics("local")
    assert quiet == {
        "local/global/health",
        "local/logs",
        "local/embedded/devices/0",
        Z2M_NETWORKMAP_RESPONSE_TOPIC,
    }
    # Exempting a real HVAC topic would blind the stale check for good.
    assert topic_zones("local") not in quiet
    assert topic_hvac_root("local") not in quiet
    assert topic_zigbee_devices("local") not in quiet


def test_the_quiet_set_is_matched_against_the_topics_as_they_arrive():
    """`diagnostic_topics` is compared with `==` against the topic a message
    came in on, so an entry carrying a wildcard can never match one and the
    exemption is silently void. Subscribing to `{prefix}/embedded/devices/+`
    rather than `/0` would do exactly that."""
    wildcarded = [topic for topic in diagnostic_topics("local") if "+" in topic or "#" in topic]
    assert wildcarded == [], f"exemptions that cannot match a delivered topic: {wildcarded}"


def test_parse_hub_info():
    payload = {
        "uid": "0D3CA209DAB57DE4",
        "serial": "000000",
        "versionSw": "4.0.21",
        "model": "EUR0800009A",
    }
    assert parse_hub_info(payload) == ("4.0.21", "0D3CA209DAB57DE4", "EUR0800009A")
    # Missing/blank fields and non-dict payloads degrade to None, never the
    # "000000" serial placeholder.
    assert parse_hub_info({}) == (None, None, None)
    assert parse_hub_info({"uid": "  ", "versionSw": None}) == (None, None, None)
    assert parse_hub_info("not-a-dict") == (None, None, None)


def test_parse_hvac_device_id():
    assert parse_hvac_device_id("local/hvac/devices/101", "local") == "101"
    assert parse_hvac_device_id("local/hvac/devices/101/set", "local") is None
    assert parse_hvac_device_id("other/topic", "local") is None
