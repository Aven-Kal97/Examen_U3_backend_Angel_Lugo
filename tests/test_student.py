from fastapi.testclient import TestClient

from app.store import store
from .conftest import graphql
from .test_visible import SERIES, CREATE, transaction_input


def test_single_day_excludes_future_movements(client: TestClient) -> None:
    payload = graphql(client, "admin-empresa-a", SERIES, {
        "accountId": "account-a-bank",
        "fromDate": "2026-11-02",
        "toDate": "2026-11-02",
    })
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "1500.00"
    assert series["closingBalance"] == "1400.00"
    assert len(series["points"]) == 1
    point = series["points"][0]
    assert point["date"] == "2026-11-02"
    assert point["totalIncome"] == "0.00"
    assert point["totalExpense"] == "100.00"
    assert point["net"] == "-100.00"
    assert point["balance"] == series["closingBalance"]


def test_foreign_mutation_cannot_insert_transactions(client: TestClient) -> None:
    initial = len(store.transactions)
    operation = transaction_input(key="foreign-mutation")
    operation["accountId"] = "account-b-private"
    payload = graphql(client, "admin-empresa-a", CREATE, {"input": operation})
    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "Cuenta no disponible"
    assert len(store.transactions) == initial
    for account_id in ("account-a-closed", "missing-account"):
        operation["accountId"] = account_id
        payload = graphql(client, "admin-empresa-a", CREATE, {"input": operation})
        assert payload["errors"][0]["message"] == "Cuenta no disponible"
    operation["accountId"] = "account-a-bank"
    for token, message in (("invalid-token", "No autorizado"), ("sin-lectura-empresa-a", "Permiso insuficiente")):
        payload = graphql(client, token, SERIES, {
            "accountId": operation["accountId"], "fromDate": "2026-11-01", "toDate": "2026-11-07"
        })
        assert payload["errors"][0]["message"] == message
    assert len(store.transactions) == initial


def test_normalized_retries_and_distinct_keys(client: TestClient) -> None:
    initial = len(store.transactions)
    first = transaction_input(key="normalized", amount="25")
    retry = transaction_input(key="normalized", amount="25.00")
    retry["transactionType"] = "income"
    other = transaction_input(key="different", amount="25.00")
    results = [graphql(client, "admin-empresa-a", CREATE, {"input": operation})
               for operation in (first, retry, other)]
    assert all("errors" not in result for result in results)
    ids = [result["data"]["createTransaction"]["id"] for result in results]
    assert ids[0] == ids[1]
    assert ids[0] != ids[2]
    assert len(store.transactions) == initial + 2
    foreign = transaction_input(key="normalized", amount="25.00")
    foreign["accountId"] = "account-b-private"
    result = graphql(client, "admin-empresa-b", CREATE, {"input": foreign})
    assert "errors" not in result
    assert result["data"]["createTransaction"]["id"] not in ids
    assert len(store.transactions) == initial + 3
