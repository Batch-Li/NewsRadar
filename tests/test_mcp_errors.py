from src.mcp.errors import NewsRadarMcpError


def test_newsradar_mcp_error_string_representation():
    error = NewsRadarMcpError(code="HZ_FETCH_FAILED", message="Offline", details={"run_id": "r87"})
    assert str(error) == "HZ_FETCH_FAILED: Offline"
    assert error.details == {"run_id": "r87"}
    assert NewsRadarMcpError("HZ_UNKNOWN", "Unspecified").details is None
