import time

import httpx
import pytest
from testcontainers.core.container import DockerContainer


@pytest.mark.container
def test_container():
    with DockerContainer("stocker-itz:local").with_exposed_ports(8000) as container:
        url = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(8000)}"
        with httpx.Client(base_url=url, timeout=60, trust_env=False) as client:
            for _ in range(60):
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(1)
            else:
                pytest.fail(str(container.get_logs()))
            result = client.post("/api/forecast", json={"symbol": "MSFT", "horizon": 7})
            assert result.status_code == 200
            assert len(result.json()["future"]) == 7
