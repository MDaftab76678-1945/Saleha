from saleha.core.research.nexus_mobile_bridge import MobileCommandResponse, NexusMobileBridge


def test_process_incoming_mobile_message() -> None:
    bridge = NexusMobileBridge()
    response = bridge.process_incoming_mobile_message("100293849", "status")
    assert isinstance(response, MobileCommandResponse)
    assert response.command == "status"
    assert "CPU" in response.reply_text
    assert response.reply_text.isascii()
    assert response.execution_success is True
    assert isinstance(response.timestamp, float)


def test_unwired_commands_and_unauthorized_chat_return_false() -> None:
    bridge = NexusMobileBridge()
    bench = bridge.process_incoming_mobile_message("100293849", "/benchmark")
    assert bench.execution_success is False
    assert "not executed" in bench.reply_text.lower()

    deploy = bridge.process_incoming_mobile_message("100293849", "/deploy")
    assert deploy.execution_success is False
    assert "not executed" in deploy.reply_text.lower()

    unauth = bridge.process_incoming_mobile_message("999999", "status")
    assert unauth.execution_success is False


def test_format_intruder_push_alert() -> None:
    bridge = NexusMobileBridge()
    alert = bridge.format_intruder_push_alert("John Doe")
    assert isinstance(alert, dict)
    assert alert["title"].isascii()
    assert "title" in alert
    assert "body" in alert
    assert "priority" in alert
    assert "timestamp" in alert