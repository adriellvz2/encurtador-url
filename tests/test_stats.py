"""Testes das estatísticas de cliques (total, hoje e série por dia)."""

from datetime import timedelta

from conftest import TestingSessionLocal
from app.models import Click, utcnow


def _create_and_click(client, headers, alias="stats", clicks=0):
    created = client.post(
        "/links",
        json={"url": "https://example.com/", "custom_alias": alias},
        headers=headers,
    ).json()
    for _ in range(clicks):
        client.get(f"/{alias}", follow_redirects=False)
    return created


def test_stats_empty_link(client, auth_headers):
    created = _create_and_click(client, auth_headers)
    stats = client.get(
        f"/links/{created['id']}/stats", headers=auth_headers
    ).json()
    assert stats["total_clicks"] == 0
    assert stats["clicks_today"] == 0
    assert stats["last_click_at"] is None
    assert len(stats["daily"]) == 7
    assert all(day["clicks"] == 0 for day in stats["daily"])
    # Série termina hoje (UTC) e vem em ordem crescente de data.
    assert stats["daily"][-1]["date"] == utcnow().date().isoformat()
    dates = [day["date"] for day in stats["daily"]]
    assert dates == sorted(dates)


def test_stats_counts_today_and_past_days(client, auth_headers):
    created = _create_and_click(client, auth_headers, clicks=3)

    # Cliques "antigos": 2 há dois dias, 1 há dez dias (fora da janela de 7).
    db = TestingSessionLocal()
    now = utcnow()
    for delta_days, amount in ((2, 2), (10, 1)):
        for _ in range(amount):
            db.add(
                Click(
                    link_id=created["id"],
                    clicked_at=now - timedelta(days=delta_days),
                )
            )
    db.commit()
    db.close()

    stats = client.get(
        f"/links/{created['id']}/stats?days=7", headers=auth_headers
    ).json()
    assert stats["total_clicks"] == 6
    assert stats["clicks_today"] == 3
    assert stats["last_click_at"] is not None
    by_date = {day["date"]: day["clicks"] for day in stats["daily"]}
    two_days_ago = (now.date() - timedelta(days=2)).isoformat()
    assert by_date[two_days_ago] == 2
    assert sum(by_date.values()) == 5  # o de 10 dias fica fora da janela

    stats30 = client.get(
        f"/links/{created['id']}/stats?days=30", headers=auth_headers
    ).json()
    assert len(stats30["daily"]) == 30
    assert sum(day["clicks"] for day in stats30["daily"]) == 6


def test_stats_invalid_days(client, auth_headers):
    created = _create_and_click(client, auth_headers)
    for days in (0, 1, 14, -7):
        response = client.get(
            f"/links/{created['id']}/stats?days={days}", headers=auth_headers
        )
        assert response.status_code == 422, days
