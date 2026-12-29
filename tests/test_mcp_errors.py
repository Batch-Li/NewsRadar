from src.mcp.errors import NewsRadarMcpError


def test_newsradar_mcp_error_string_representation() -> None:
    err = NewsRadarMcpError(code="E_TEST", message="boom", details={"k": "v"})

    assert str(err) == "E_TEST: boom"
    assert err.details == {"k": "v"}
