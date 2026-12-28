"""Shared PostgreSQL offset boundaries without executing enormous offsets."""

from unittest.mock import patch

import pytest

from app.extensions import db


def test_maximum_offset_reaches_paginate(client):
    page = 2**63
    with patch.object(db, "paginate") as paginate:
        paginate.return_value.configure_mock(items=[], total=1, pages=1)
        response = client.get("/api/locations", query_string={"page": page, "per_page": 1})
    assert response.status_code == 200
    paginate.assert_called_once()
    assert paginate.call_args.kwargs == {"page": page, "per_page": 1, "error_out": False}


@pytest.mark.parametrize(("page", "per_page"), [
    pytest.param(2**63 + 1, 1, id="first-overflow"),
    pytest.param(2**62 + 1, 2, id="product-overflow"),
    pytest.param("9" * 100, 20, id="large-integer"),
    pytest.param("9" * 5000, 20, id="digit-limit"),
])
def test_invalid_offset_never_reaches_paginate(client, page, per_page):
    with patch.object(db, "paginate") as paginate:
        response = client.get("/api/locations", query_string={"page": page, "per_page": per_page})
    paginate.assert_not_called()
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert "page" in response.json["error"]["details"]


def test_ordinary_out_of_range_page(client, location):
    response = client.get("/api/locations?page=3&per_page=1")
    assert response.status_code == 200
    assert response.json == {
        "data": [],
        "meta": {"page": 3, "per_page": 1, "total": 1, "pages": 1},
    }


def test_comments_reject_overflow_with_default_page_size(client, location):
    with patch.object(db, "paginate") as paginate:
        response = client.get(f"/api/locations/{location.id}/comments?page={2**62}")
    paginate.assert_not_called()
    assert response.status_code == 400
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert "page" in response.json["error"]["details"]
