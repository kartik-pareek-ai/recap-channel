from src import description


def test_build_description_template():
    d = description.build_description("orig desc", "SrcChan", "https://yt/x", "Orig Title", creator="Creator", source_url="https://yt/v", tags=["a"])
    assert "Catch up on Orig Title" in d
    assert "This video reuses a recap by SrcChan" in d
    assert "Original title: Orig Title" in d
    assert "Creator: Creator" in d
    assert "Source:" not in d
    assert "https://yt/v" not in d
    assert "https://creativecommons.org/licenses/by/4.0/" in d
    assert "Manga panels and artwork" in d
    low = d.lower()
    for bad in ("fair use", "no copyright intended", "i do not own"):
        assert bad not in low


def test_build_title_appends_brand():
    assert description.build_title("Foo") == "Foo | Anime Recap Vault"
    assert description.build_title("Foo | Anime Recap Vault") == "Foo | Anime Recap Vault"


def test_pinned_comment():
    c = description.build_pinned_comment("SrcChan", "https://yt/v")
    assert "Original recap by SrcChan" in c
    assert "https://yt/v" not in c
    assert "Source:" not in c
    assert "Which series next?" in c


def test_permission_description_credit_only_no_cc_by_no_urls():
    d = description.build_description(
        "orig desc", "TOHID EXPLAIN", "https://www.youtube.com/@TohidExplain",
        "एक और रिकैप", tags=["manga"], reuse="permission", credit="@TohidExplain",
    )
    low = d.lower()
    assert "credit: @tohidexplain" in low
    assert "creative commons" not in low
    assert "cc by" not in low
    assert "fair use" not in low
    assert "http://" not in low and "https://" not in low
    assert "एक और रिकैप" in d
    assert "Original title: एक और रिकैप" in d
    assert "#" in d
    # Hindi panels/artwork notice
    assert "लेखकों" in d and "प्रकाशकों" in d


def test_permission_description_hook_is_hindi():
    d = description.build_permission_description("टाइटल", "@TohidExplain")
    assert "हिंदी" in d
    assert d.count("Credit: @TohidExplain") == 1


def test_permission_pinned_comment_has_credit_no_url_or_cc():
    c = description.build_pinned_comment("TOHID EXPLAIN", "https://yt/v",
                                         reuse="permission", credit="@TohidExplain")
    assert "Credit: @TohidExplain" in c
    assert "http" not in c
    assert "CC BY" not in c


def test_cc_by_description_still_has_license_and_subscribe_link():
    d = description.build_description("d", "SrcChan", "https://yt/x", "T")
    assert "Creative Commons Attribution license (CC BY)" in d
    assert description.LICENSE_URL in d
    assert "Credit: " not in d
