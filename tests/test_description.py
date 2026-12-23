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
