"""Network collector regression; no network calls, Docker or service mutations."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.monitoring import SystemCollector


def values(monkeypatch, root):
    monkeypatch.setenv('SYSTEM_METRICS_DIR', str(root))
    return {sample.name + str(sample.labels): sample.value
            for family in SystemCollector().collect() for sample in family.samples}


def test_network_directory_reads_same_host_namespace(monkeypatch, tmp_path):
    (tmp_path / 'network').mkdir()
    (tmp_path / 'network/dev').write_text(
        'Inter-| Receive | Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n'
        ' eth0: 123 0 0 0 0 0 0 0 456 0 0 0 0 0 0 0\n')
    samples = values(monkeypatch, tmp_path)
    assert samples["servicedesk_system_source_available{'source': 'network'}"] == 1
    assert samples['servicedesk_system_network_receive_bytes_total{}'] == 123
    assert samples['servicedesk_system_network_transmit_bytes_total{}'] == 456


def test_network_unavailable_does_not_invent_zero(monkeypatch, tmp_path):
    samples = values(monkeypatch, tmp_path)
    assert samples["servicedesk_system_source_available{'source': 'network'}"] == 0
    assert 'servicedesk_system_network_receive_bytes_total{}' not in samples


def test_network_interface_is_explicitly_configurable(monkeypatch, tmp_path):
    monkeypatch.setenv('SYSTEM_NETWORK_INTERFACE', 'enX0')
    (tmp_path / 'network').mkdir()
    (tmp_path / 'network/dev').write_text(
        'header\nheader\n eth0: 1 0 0 0 0 0 0 0 2 0 0 0 0 0 0 0\n'
        ' enX0: 789 0 0 0 0 0 0 0 987 0 0 0 0 0 0 0\n')
    samples = values(monkeypatch, tmp_path)
    assert samples['servicedesk_system_network_receive_bytes_total{}'] == 789
    assert samples['servicedesk_system_network_transmit_bytes_total{}'] == 987


def test_compose_uses_readonly_network_directory():
    import yaml
    root = Path(__file__).resolve().parents[2]
    config = yaml.safe_load((root / 'compose.yaml').read_text())
    volumes = config['services']['api']['volumes']
    assert '/proc/1/net:/run/system/network:ro' in volumes
    assert not any('/proc/1/net/dev:' in v for v in volumes if isinstance(v, str))
