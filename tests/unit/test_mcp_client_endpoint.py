import pytest

from mcp_client.client import DEFAULT_ENDPOINT, validate_endpoint


def test_local_client_endpoint():
    assert validate_endpoint(DEFAULT_ENDPOINT) == DEFAULT_ENDPOINT
    assert validate_endpoint("http://localhost:9000/mcp") == "http://localhost:9000/mcp"


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.invalid/mcp",
        "http://127.0.0.1:8000/other",
        "http://127.0.0.1:8000/mcp?key=value",
        "http://127.0.0.1:8000/mcp#fragment",
        "http://user:pass@127.0.0.1:8000/mcp",
        "http://localhost/mcp",
    ],
)
def test_client_rejects_non_local_endpoint(endpoint):
    with pytest.raises(ValueError):
        validate_endpoint(endpoint)
