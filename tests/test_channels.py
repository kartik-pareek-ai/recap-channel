from src import channels


def test_default_channels_are_all_english_with_ids():
    assert len(channels.DEFAULT_CHANNELS) >= 8
    assert all(c["language"] == "en" for c in channels.DEFAULT_CHANNELS)
    assert all(c.get("id") for c in channels.DEFAULT_CHANNELS)


def test_english_channels_are_cc_by():
    assert all(channels.reuse_type(c) == "cc_by" for c in channels.ENGLISH_CHANNELS)
    assert all(c.get("reuse") == "cc_by" for c in channels.ENGLISH_CHANNELS)


def test_get_channels_language_filter():
    assert len(channels.get_channels("en")) == len(channels.ENGLISH_CHANNELS)
    hi = channels.get_channels("hi")
    hi_keys = {c["key"] for c in hi}
    assert hi_keys == {"god_tech", "tohid_explain"}


def test_god_tech_hindi_entry_is_cc_by():
    hi = {c["id"]: c for c in channels.get_channels("hi")}
    c = hi["UChKeiVPQ8Xj8f3kU7Rtvm4g"]
    assert c["language"] == "hi"
    assert channels.reuse_type(c) == "cc_by"
    assert channels.has_reuse_permission(c) is False
    assert c["credit"] == "@GODTECH"


def test_get_channels_all_has_no_duplicate_ids():
    ids = [c.get("id") for c in channels.get_channels("all")]
    assert all(ids)
    assert len(ids) == len(set(ids))


def test_tohid_is_permission_source():
    c = channels.find_channel("tohid_explain")
    assert c is not None
    assert c["id"] == "UCAU_YnLXXQOAVljYHh-ygRA"
    assert c["handle"] == "TohidExplain"
    assert c["credit"] == "@TohidExplain"
    assert c["language"] == "hi"
    assert channels.reuse_type(c) == "permission"
    assert channels.has_reuse_permission(c) is True
    assert "Give me credit" in c["permission_text"]
    assert c["permission_check_date"] == "2026-12-23"


def test_cc_by_channel_has_no_permission():
    c = channels.DEFAULT_CHANNELS[0]
    assert channels.has_reuse_permission(c) is False


def test_get_channels_by_key():
    res = channels.get_channels("all", keys=["god_tech"])
    assert len(res) == 1
    assert res[0]["key"] == "god_tech"


def test_find_channel_by_id():
    c = channels.find_channel("UChKeiVPQ8Xj8f3kU7Rtvm4g")
    assert c is not None
    assert c["name"] == "GOD TECH"


def test_all_channels_includes_hindi():
    assert len(channels.ALL_CHANNELS) == len(channels.ENGLISH_CHANNELS) + 2
