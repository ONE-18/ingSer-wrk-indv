"""Certificado autofirmado de desarrollo; conserva una pareja ya existente."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hostname", default="servicedesk.test")
    parser.add_argument("--ip", default="192.168.1.128")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", args.hostname):
        parser.error("Nombre DNS no válido")
    try:
        ipaddress.ip_address(args.ip)
    except ValueError:
        parser.error("IP no válida")
    root = Path(__file__).resolve().parents[1]
    tls = root / "secrets" / "tls"
    tls.mkdir(parents=True, mode=0o700, exist_ok=True)
    cert = tls / "servicedesk.crt"
    key = tls / "servicedesk.key"
    if cert.exists() != key.exists():
        parser.error("Existe solo parte de la pareja TLS; no se sobrescribe ningún archivo")
    if not cert.exists():
        os.umask(0o077)
        with tempfile.TemporaryDirectory(dir=tls) as temp:
            tmp = Path(temp)
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "365",
                "-keyout", str(tmp / "key"), "-out", str(tmp / "cert"),
                "-subj", "/CN=" + args.hostname,
                "-addext", "subjectAltName=DNS:" + args.hostname + ",IP:" + args.ip + ",IP:127.0.0.1",
                "-addext", "basicConstraints=critical,CA:FALSE",
                "-addext", "keyUsage=critical,digitalSignature,keyEncipherment",
                "-addext", "extendedKeyUsage=serverAuth",
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            (tmp / "key").chmod(0o640)
            (tmp / "cert").chmod(0o644)
            os.replace(tmp / "key", key)
            os.replace(tmp / "cert", cert)
        print("Pareja TLS creada; clave 0640, certificado público 0644.")
    else:
        print("Pareja TLS existente conservada, sin rotación automática.")
    subprocess.run(["openssl", "verify", "-CAfile", str(cert), "-verify_hostname", args.hostname, str(cert)], check=True)
    subprocess.run(["openssl", "verify", "-CAfile", str(cert), "-verify_ip", args.ip, str(cert)], check=True)
    subprocess.run(["openssl", "x509", "-in", str(cert), "-noout", "-subject", "-dates", "-fingerprint", "-sha256", "-ext", "subjectAltName"], check=True)


if __name__ == "__main__":
    main()
