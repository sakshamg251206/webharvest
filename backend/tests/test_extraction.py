from __future__ import annotations

import pytest

from webharvest.extraction import FieldKind, FieldSpec, extract

BOOKS_URL = "https://books.toscrape.com/index.html"


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Title", FieldKind.TITLE),
        ("Product name", FieldKind.TITLE),
        ("Image URL", FieldKind.IMAGE),
        ("imageUrl", FieldKind.IMAGE),
        ("Product URL", FieldKind.LINK),
        ("Author name", FieldKind.AUTHOR),
        ("Price", FieldKind.PRICE),
        ("E-mail", FieldKind.EMAIL),
        ("Hobby", FieldKind.GENERIC),  # "by" must not be matched as a substring
        ("Hotel", FieldKind.GENERIC),  # nor "tel"
        ("Review count", FieldKind.GENERIC),
    ],
)
def test_field_kind_detection(name: str, kind: FieldKind) -> None:
    assert FieldSpec.parse(name).kind is kind


def test_field_spec_variants() -> None:
    spec = FieldSpec.parse("Review Count")
    assert spec.label == "review count"
    assert set(spec.variants) == {"review-count", "review_count", "reviewcount"}


class TestListingPage:
    FIELDS = ("Title", "Price", "Rating", "Image URL", "Product link", "Availability")

    @pytest.fixture
    def result(self, load_fixture):
        return extract(
            load_fixture("book_listing.html"), base_url=BOOKS_URL, fields=list(self.FIELDS)
        )

    def test_detects_product_cards(self, result) -> None:
        assert result.mode == "records"
        assert result.record_count == 4
        assert result.record_selector == "ol.row > li"
        assert result.warnings == []

    def test_values_stay_aligned_per_item(self, result) -> None:
        assert result.rows[2] == {
            "Title": "Soumission",
            "Price": "£50.10",
            "Rating": "5",
            "Image URL": "https://books.toscrape.com/media/cache/3e/ef/soumission.jpg",
            "Product link": "https://books.toscrape.com/catalogue/soumission_998/index.html",
            "Availability": "Out of stock",
        }

    def test_prefers_full_title_attribute_over_truncated_text(self, result) -> None:
        assert result.rows[0]["Title"] == "A Light in the Attic"

    def test_ignores_sidebar_navigation(self, result) -> None:
        titles = [row["Title"] for row in result.rows]
        assert "Travel" not in titles

    def test_ignores_script_content(self, load_fixture) -> None:
        result = extract(load_fixture("book_listing.html"), base_url=BOOKS_URL, fields=["Price"])
        assert "£99.99" not in [row["Price"] for row in result.rows]

    def test_missing_field_is_none(self, load_fixture) -> None:
        result = extract(
            load_fixture("book_listing.html"), base_url=BOOKS_URL, fields=["Title", "ISBN"]
        )
        assert result.mode == "records"
        assert all(row["ISBN"] is None for row in result.rows)

    def test_max_rows(self, load_fixture) -> None:
        result = extract(
            load_fixture("book_listing.html"), base_url=BOOKS_URL, fields=["Title"], max_rows=2
        )
        assert len(result.rows) == 2
        assert any("first 2" in w for w in result.warnings)


class TestDetailPage:
    def extract(self, load_fixture, *fields: str):
        return extract(
            load_fixture("book_detail.html"),
            base_url="https://books.toscrape.com/catalogue/x/index.html",
            fields=list(fields),
        )

    def test_table_labels(self, load_fixture) -> None:
        result = self.extract(load_fixture, "UPC", "Price (excl. tax)", "Number of reviews")
        assert result.rows[0] == {
            "UPC": "a897fe39b1053632",
            "Price (excl. tax)": "£51.77",
            "Number of reviews": "0",
        }

    def test_inline_label_value(self, load_fixture) -> None:
        result = self.extract(load_fixture, "Language", "Pages")
        assert result.rows[0] == {"Language": "English", "Pages": "128"}

    def test_page_level_kinds(self, load_fixture) -> None:
        result = self.extract(load_fixture, "Description")
        assert result.mode == "page"
        assert result.rows[0]["Description"] == "A classic book of poetry."

    def test_page_mode_warns_about_alignment(self, load_fixture) -> None:
        result = self.extract(load_fixture, "Title", "Price")
        assert result.mode == "page"
        assert result.rows[0]["Title"] == "A Light in the Attic"
        assert any("independently" in w for w in result.warnings)


def test_blog_listing(load_fixture) -> None:
    result = extract(
        load_fixture("blog_listing.html"),
        base_url="https://blog.example.com/",
        fields=["Title", "Author", "Date", "Summary", "Tags", "Link"],
    )
    assert result.mode == "records"
    assert len(result.rows) == 3
    assert result.rows[1] == {
        "Title": "Scaling Python services",
        "Author": "John Smith",
        "Date": "2024-02-03",
        "Summary": "Lessons learned while running asynchronous Python in production.",
        "Tags": "Engineering",
        "Link": "https://blog.example.com/2024/02/scaling",
    }


def test_table_rows_use_column_headers(load_fixture) -> None:
    result = extract(
        load_fixture("data_table.html"),
        base_url="https://en.wikipedia.org/wiki/Cities",
        fields=["City", "Country", "Population", "Link"],
    )
    assert result.mode == "records"
    assert [r["City"] for r in result.rows] == ["Tokyo", "Delhi", "Shanghai", "São Paulo"]
    assert result.rows[1]["Population"] == "28,514,000"
    assert result.rows[0]["Link"] == "https://en.wikipedia.org/wiki/Tokyo"


def test_contact_details(load_fixture) -> None:
    result = extract(
        load_fixture("contact.html"),
        base_url="https://example.com/contact",
        fields=["Email", "Phone"],
    )
    emails = {r["Email"] for r in result.rows if r["Email"]}
    phones = [r["Phone"] for r in result.rows if r["Phone"]]
    assert emails == {"sales@example.com", "support@example.org"}
    assert phones[0] == "+1-555-010-9999"
    assert "+44 20 7946 0958" in phones
    assert "2012-05-01" not in phones


def test_empty_page_returns_no_rows() -> None:
    result = extract("<html><body></body></html>", base_url="https://e.com", fields=["Title"])
    assert result.rows == []


def test_data_attribute_fallback() -> None:
    html = """
    <ul>
      <li class="item" data-sku="A1"><span>One</span></li>
      <li class="item" data-sku="B2"><span>Two</span></li>
      <li class="item" data-sku="C3"><span>Three</span></li>
    </ul>"""
    result = extract(html, base_url="https://e.com", fields=["SKU"])
    assert [r["SKU"] for r in result.rows] == ["A1", "B2", "C3"]
