"""A fixture small enough to check by hand.

Applications (all times IST). Reference time is Wed 18 Nov 2026, 11:00.

#  drive    submitted     decision                    later
1  DRV-002  Mon 31 Aug    verified after 24h          shortlisted, interview, offered 14 Sep
2  DRV-002  Tue 1 Sep     verified after 48h          shortlisted, interview, rejected
3  DRV-002  Tue 1 Sep     verified after 72h          rejected
4  DRV-002  Wed 2 Sep     returned after 10h          withdrawn
5  DRV-001  Mon 16 Nov    pending, exactly 48h old    (on time)
6  DRV-001  Fri 13 Nov    pending, 72h old            (overdue)
"""

import csv
import io
from datetime import timedelta

import pytest

from app.business_time import add_business_time
from app.models import ApplicationEvent, EventType, ReviewState, Stage
from tests.conftest import ist


@pytest.fixture
def fixture(world, db):
    def decide(app, hours, event_type=EventType.VERIFIED):
        at = add_business_time(app.queue_entered_at, timedelta(hours=hours))
        verified = event_type is EventType.VERIFIED
        app.stage = Stage.VERIFIED if verified else Stage.SUBMITTED
        app.review_state = ReviewState.VERIFIED if verified else ReviewState.NEEDS_CORRECTION
        app.queue_entered_at = app.review_due_at = None
        event(app, event_type, app.stage, at, Stage.SUBMITTED, hours)

    def event(app, kind, to, at, came_from, hours=None):
        db.add(
            ApplicationEvent(
                application_id=app.id,
                event_type=kind,
                from_stage=came_from,
                to_stage=to,
                review_state=app.review_state,
                occurred_at=at,
                turnaround_hours=hours,
            )
        )

    def walk(app, *steps):
        for stage, at in steps:
            event(app, EventType.STAGE_CHANGED, stage, at, app.stage)
            app.stage = stage

    a1 = world.application(1, "DRV-002", ist(8, 31, 10))
    a2 = world.application(2, "DRV-002", ist(9, 1, 10))
    a3 = world.application(3, "DRV-002", ist(9, 1, 11))
    a4 = world.application(4, "DRV-002", ist(9, 2, 8))
    world.application(5, "DRV-001", ist(11, 16, 11))
    world.application(6, "DRV-001", ist(11, 13, 11))
    decide(a1, 24)
    decide(a2, 48)
    decide(a3, 72)
    decide(a4, 10, EventType.RETURNED)
    short, talk = ist(9, 8), ist(9, 10)
    walk(a1, (Stage.SHORTLISTED, short), (Stage.INTERVIEW, talk), (Stage.OFFERED, ist(9, 14)))
    walk(a2, (Stage.SHORTLISTED, short), (Stage.INTERVIEW, talk), (Stage.REJECTED, ist(9, 14)))
    walk(a3, (Stage.REJECTED, short))
    a4.review_state = ReviewState.CLOSED
    walk(a4, (Stage.WITHDRAWN, short))
    db.commit()
    return world


def report(client, **params):
    response = client.get("/api/reports", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def counts(body):
    return [s["count"] for s in body["funnel"]["steps"]]


def test_funnel_counts_and_denominators(fixture, anonymous):
    body = report(anonymous)
    assert counts(body) == [6, 3, 2, 2, 1]
    offered = body["funnel"]["steps"][-1]
    assert offered["share_of_submitted"] == round(1 / 6, 4)
    assert offered["share_of_previous"] == 0.5


def test_funnel_follows_the_submission_cohort(fixture, anonymous):
    # The September offer belongs to the August cohort because #1 was submitted on 31 August.
    august = report(anonymous, **{"from": "2026-08-01", "to": "2026-08-31"})
    assert counts(august) == [1, 1, 1, 1, 1]
    assert august["offers"]["issued"] == 0
    september = report(anonymous, **{"from": "2026-09-01", "to": "2026-09-30"})
    assert counts(september) == [3, 2, 1, 1, 0]
    assert september["offers"]["issued"] == 1


def test_reporting_cutoff_hides_later_steps(fixture, anonymous):
    body = report(anonymous, cutoff="2026-09-09")
    assert counts(body) == [4, 3, 2, 0, 0]


def test_drive_filter(fixture, anonymous):
    assert counts(report(anonymous, drive="DRV-001")) == [2, 0, 0, 0, 0]
    assert report(anonymous, drive="DRV-001")["backlog"]["total"] == 2
    assert report(anonymous, drive="DRV-002")["backlog"]["total"] == 0
    assert anonymous.get("/api/reports?drive=DRV-999").status_code == 404


def test_median_turnaround(fixture, anonymous):
    body = report(anonymous)["turnaround"]
    # Decisions took 10, 24, 48 and 72 business hours: median (24 + 48) / 2.
    assert body["decisions"] == 4
    assert body["median_hours"] == 36
    assert (body["within_target"], body["within_target_share"]) == (3, 0.75)
    assert sum(w["decisions"] for w in body["weeks"]) == 4


def test_backlog_boundary_matches_the_queue(fixture, anonymous):
    backlog = report(anonymous)["backlog"]
    assert {b["key"]: b["count"] for b in backlog["buckets"]} == {
        "under_1": 0, "1_to_2": 1, "over_2": 1, "over_4": 0,
    }  # fmt: skip
    queue = anonymous.get("/api/verification", params={"view": "overdue"}).json()
    assert queue["total"] == backlog["overdue"] == 1
    assert queue["items"][0]["student"] == "SYN26-0006"


def test_period_without_data_is_safe(fixture, anonymous):
    body = report(anonymous, **{"from": "2026-07-01", "to": "2026-07-31"})
    assert counts(body) == [0, 0, 0, 0, 0]
    assert all(s["share_of_submitted"] is None for s in body["funnel"]["steps"])
    assert body["turnaround"]["median_hours"] is None
    assert body["offers"]["standing_share"] is None


def test_period_edges_use_india_dates(world, anonymous):
    world.application(1, "DRV-001", ist(11, 1, 0, 0))  # still 31 October in UTC
    october = report(anonymous, **{"from": "2026-10-01", "to": "2026-10-31"})
    november = report(anonymous, **{"from": "2026-11-01", "to": "2026-11-30"})
    assert (counts(october)[0], counts(november)[0]) == (0, 1)


@pytest.mark.parametrize(
    "query", ["from=2026-10-02&to=2026-10-01", "from=9999-12-31&to=9999-12-31"]
)
def test_bad_ranges_are_rejected(world, anonymous, query):
    assert anonymous.get(f"/api/reports?{query}").json()["error"]["code"] == "invalid_range"


def read_csv(client, name, **params):
    response = client.get(f"/api/reports/{name}.csv", params=params)
    assert response.status_code == 200
    return list(csv.DictReader(io.StringIO(response.text)))


def test_exports_reconcile_with_the_dashboard(fixture, anonymous):
    body = report(anonymous)
    funnel = read_csv(anonymous, "funnel")
    for step in body["funnel"]["steps"]:
        exported = sum(int(r["applications"]) for r in funnel if r["stage"] == step["stage"])
        assert exported == step["count"]

    turnaround = read_csv(anonymous, "turnaround")
    total = next(r for r in turnaround if r["scope"] == "period")
    assert float(total["median_business_hours"]) == body["turnaround"]["median_hours"]
    weekly = sum(int(r["decisions"]) for r in turnaround if r["scope"] == "week")
    assert weekly == int(total["decisions"]) == body["turnaround"]["decisions"]

    backlog = read_csv(anonymous, "backlog")
    assert sum(int(r["applications"]) for r in backlog) == body["backlog"]["total"]
    offers = read_csv(anonymous, "offers")
    assert sum(int(r["offers_issued"]) for r in offers) == body["offers"]["issued"]


def test_exports_are_labelled_and_formula_safe(fixture, anonymous):
    rows = read_csv(anonymous, "funnel")
    assert {r["data_label"] for r in rows} == {"synthetic"}
    assert any(r["employer"].startswith("'=HYPERLINK") for r in rows)
    disposition = anonymous.get("/api/reports/funnel.csv").headers["content-disposition"]
    assert "synthetic_funnel" in disposition


def test_overview_agrees_with_the_pages_it_links_to(fixture, anonymous):
    overview = anonymous.get("/api/overview").json()
    pending = anonymous.get("/api/verification").json()["total"]
    upcoming = anonymous.get("/api/drives", params={"status": "upcoming"}).json()["total"]
    assert overview["pending_verification"] == pending == 2
    assert overview["overdue_reviews"] == 1
    assert overview["upcoming_drives"] == upcoming == 2
    assert overview["offers_in_period"] == report(anonymous)["offers"]["issued"] == 1


def test_declined_offer_counts_as_issued_but_not_standing(fixture, coordinator):
    app_id = coordinator.get("/api/drives/DRV-002/applications?stage=offered").json()["items"][0][
        "id"
    ]
    assert coordinator.act(app_id, "withdraw", 1, "Student declined.").status_code == 200
    offers = report(coordinator)["offers"]
    assert (offers["issued"], offers["standing"], offers["withdrawn"]) == (1, 0, 1)
    assert counts(report(coordinator))[-1] == 1  # it still reached the Offered step


def test_reports_move_after_a_staff_action(fixture, reviewer):
    before = report(reviewer)
    item = reviewer.get("/api/verification?view=overdue").json()["items"][0]
    reviewer.act(item["id"], "verify", 1)
    after = report(reviewer)
    assert counts(after)[1] == counts(before)[1] + 1
    assert after["backlog"]["total"] == before["backlog"]["total"] - 1
    assert after["turnaround"]["decisions"] == before["turnaround"]["decisions"] + 1


def test_queue_search_sort_and_paging(world, anonymous):
    for n, day in enumerate((17, 12, 16), start=1):
        world.application(n, "DRV-001", ist(11, day, 9))
    world.application(4, "DRV-003", ist(11, 10, 9))

    def codes(**params):
        items = anonymous.get("/api/verification", params=params).json()["items"]
        return [i["student"][-1] for i in items]

    assert codes(sort="oldest") == ["4", "2", "3", "1"]
    # Overdue first, soonest drive first: #2 and #3 are on the earlier drive.
    assert codes(sort="overdue") == ["2", "3", "4", "1"]
    assert codes(sort="oldest", page=2, page_size=3) == ["1"]
    assert codes(search="drv-003") == ["4"]
    assert codes(search="APP-00002") == ["2"]
    assert codes(search="%") == []
    assert codes(reviewer="unassigned", drive="DRV-003") == ["4"]
    assert anonymous.get("/api/verification?page_size=500").status_code == 422
