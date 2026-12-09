import argparse
import getpass
import hashlib
import hmac
import http.client
import json
import re
import ssl
import sys
import time

HOST = "host"
PIN = "pinhere"


class PinnedConnection(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        cert = self.sock.getpeercert(binary_form=True)
        fingerprint = hashlib.sha256(cert).hexdigest()
        if not hmac.compare_digest(fingerprint, PIN):
            self.close()
            raise ssl.SSLError("Certificate fingerprint mismatch")


def digest(key, message):
    return hmac.new(key.encode(), message.encode(), hashlib.md5).hexdigest().upper()


def request(action, payload, key="withoutloginkey", cookie="", referer="/Login.html"):
    uri = f'"http://purenetworks.com/HNAP1/{action}"'
    timestamp = str(int(time.time() * 1000) % 2000000000000)
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "SOAPAction": uri,
        "HNAP_AUTH": digest(key, timestamp + uri) + " " + timestamp,
        "Referer": f"https://{HOST}{referer}",
        "Origin": f"https://{HOST}",
        "Accept": "application/json",
        "Cookie": cookie,
    }
    conn = PinnedConnection(HOST, timeout=10, context=ssl._create_unverified_context())
    try:
        conn.request("POST", "/HNAP1/", json.dumps({action: payload}), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        return json.loads(response.read())
    finally:
        conn.close()


def login(username, password):
    payload = {
        "Action": "request",
        "Username": username,
        "LoginPassword": "",
        "Captcha": "",
    }
    reply = request("Login", payload).get("LoginResponse", {})
    if reply.get("LoginResult") != "OK":
        raise RuntimeError("Challenge request rejected")
    challenge, uid, public_key = (
        reply.get(field) for field in ("Challenge", "Cookie", "PublicKey")
    )
    if not all(isinstance(v, str) and v for v in (challenge, uid, public_key)):
        raise RuntimeError("Incomplete login challenge")
    if not re.fullmatch(r"[\x21-\x7e]+", uid) or any(c in uid for c in ';,\\"'):
        raise RuntimeError("Invalid session cookie")
    print("Challenge received; submitting one login attempt.", file=sys.stderr)
    private_key = digest(public_key + password, challenge)
    cookie = f"uid={uid}; PrivateKey={private_key}"
    payload.update(Action="login", LoginPassword=digest(private_key, challenge))
    reply = request("Login", payload, key=private_key, cookie=cookie).get(
        "LoginResponse", {}
    )
    status = reply.get("LoginResult")
    if status not in ("OK", "OK_CHANGED"):
        if status == "AUTH_FAIL":
            raise RuntimeError("Login locked; wait at least five minutes")
        raise RuntimeError("Login rejected or unexpected result; no automatic retry")
    print("LoginResult:", status, file=sys.stderr)
    return private_key, cookie


HOME_ACTIONS = ("GetHomeConnection", "GetHomeAddress")
CONNECTION_ACTIONS = (
    "GetMotoStatusStartupSequence",
    "GetMotoStatusConnectionInfo",
    "GetMotoStatusDownstreamChannelInfo",
    "GetMotoStatusUpstreamChannelInfo",
    "GetMotoLagStatus",
)


def batch(actions, key, cookie, referer):
    """Only issue the read-only actions captured from the modem's web UI."""
    reply = request(
        "GetMultipleHNAPs",
        dict.fromkeys(actions, ""),
        key=key,
        cookie=cookie,
        referer=referer,
    )
    result = reply.get("GetMultipleHNAPsResponse", {})
    if result.get("GetMultipleHNAPsResult") != "OK":
        raise RuntimeError("Metrics batch failed; no automatic retry")
    responses = {}
    for action in actions:
        item = result.get(action + "Response", {})
        if item.get(action + "Result") != "OK":
            raise RuntimeError(f"Read-only action failed: {action}")
        responses[action] = item
    return responses


def numeric(value, cast):
    try:
        return cast(value)
    except (ValueError, TypeError):
        return None


def parse_channels(raw, downstream):
    """Parse observed QAM, OFDM PLC and SC-QAM layouts; retain raw fields."""
    if not isinstance(raw, str):
        raise RuntimeError("Unexpected channel response format")
    channels = []
    for record in raw.split("|+|"):
        if not record.strip("^ "):
            continue
        fields = [field.strip() for field in record.split("^")]
        if fields[-1] == "":
            fields.pop()
        row = {"raw_fields": fields}
        if len(fields) >= 4:
            row.update(
                channel=numeric(fields[0], int),
                lock=fields[1],
                modulation=fields[2],
                channel_id=numeric(fields[3], int),
            )
            modulation = fields[2].upper()
            if (
                downstream
                and len(fields) == 9
                and modulation in ("QAM256", "QAM64", "OFDM PLC")
            ):
                row.update(
                    frequency_mhz=numeric(fields[4], float),
                    power_dbmv=numeric(fields[5], float),
                    snr_db=numeric(fields[6], float),
                    corrected=numeric(fields[7], int),
                    uncorrectable=numeric(fields[8], int),
                )
            elif not downstream and len(fields) == 7 and modulation == "SC-QAM":
                row.update(
                    symbol_rate_raw=numeric(fields[4], int),
                    frequency_mhz=numeric(fields[5], float),
                    power_dbmv=numeric(fields[6], float),
                )
        channels.append(row)
    return channels


def collect(key, cookie):
    home = batch(HOME_ACTIONS, key, cookie, "/MotoHome.html")
    conn = batch(CONNECTION_ACTIONS, key, cookie, "/MotoStatusConnection.html")
    status = home["GetHomeConnection"]
    address = home["GetHomeAddress"]
    info = conn["GetMotoStatusConnectionInfo"]
    ds = conn["GetMotoStatusDownstreamChannelInfo"]["MotoConnDownstreamChannel"]
    us = conn["GetMotoStatusUpstreamChannelInfo"]["MotoConnUpstreamChannel"]
    return {
        "model": "MB8600",
        "collected_at_unix": int(time.time()),
        "firmware": address.get("MotoHomeSfVer"),
        "connection": status.get("MotoHomeOnline"),
        "uptime": info.get("MotoConnSystemUpTime"),
        "network_access": info.get("MotoConnNetworkAccess"),
        "downstream_count_reported": numeric(status.get("MotoHomeDownNum"), int),
        "upstream_count_reported": numeric(status.get("MotoHomeUpNum"), int),
        "startup": conn["GetMotoStatusStartupSequence"],
        "lag_status_raw": conn["GetMotoLagStatus"].get("MotoLagCurrentStatus"),
        "downstream": parse_channels(ds, downstream=True),
        "upstream": parse_channels(us, downstream=False),
    }


AGENT_FILE = "/etc/motorola/agent.json"
NETPULSE_CA = "/usr/local/netpulse-data/cert.pem"
AGENT_VERSION = "0.2.0"


def uptime_seconds(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d+)\s+days?\s+(\d+)h:(\d+)m:(\d+)s\s*", value)
    if not match:
        return None
    days, hours, minutes, seconds = map(int, match.groups())
    if hours >= 24 or minutes >= 60 or seconds >= 60:
        return None
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def netpulse_payload(metrics, interval):
    board = {"model": "Motorola " + metrics["model"]}
    if metrics.get("firmware"):
        board["release"] = {"version": metrics["firmware"]}
    system = {"board": board}
    uptime = uptime_seconds(metrics.get("uptime"))
    if uptime is not None:
        system["sysinfo"] = {"uptime": uptime}
    # Only send fields with a real counterpart in NetPulse's v2.57.0 contract.
    # CPU, memory, temperature, rates and DOCSIS fields are not fabricated.
    return {
        "router": "motorola",
        "ts": metrics["collected_at_unix"],
        "version": AGENT_VERSION,
        "kind": "external",
        "interval": interval,
        "data": {"system": system},
    }


def read_agent_token():
    import os
    import stat

    with open(AGENT_FILE, encoding="utf-8") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise RuntimeError("Agent registration file must be private (chmod 600)")
        agent = json.load(f)
    if agent.get("slug") != "motorola":
        raise RuntimeError("Agent registration slug mismatch")
    token = agent.get("token")
    if (
        not isinstance(token, str)
        or not token
        or not token.isascii()
        or any(c.isspace() for c in token)
    ):
        raise RuntimeError("Invalid agent token")
    return token


def push(metrics, token, interval):
    body = json.dumps(
        netpulse_payload(metrics, interval), allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    signature = hmac.new(token.encode(), body, hashlib.sha256).hexdigest()
    context = ssl.create_default_context(cafile=NETPULSE_CA)
    conn = http.client.HTTPSConnection("127.0.0.1", 3100, timeout=10, context=context)
    try:
        conn.request(
            "POST",
            "/api/ingest/agent",
            body,
            {
                "Authorization": "Bearer " + token,
                "X-Agent-Signature": signature,
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status not in (200, 202):
            raise RuntimeError(f"NetPulse ingestion failed: HTTP {response.status}")
        print(f"NetPulse ingestion: HTTP {response.status}", file=sys.stderr)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Read-only Motorola MB8600 collector")
    parser.add_argument(
        "--push", action="store_true", help="Send supported system fields to NetPulse"
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Reuse the authenticated session until interrupted or an error occurs",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Intended polling cadence in seconds (default: 60)",
    )
    args = parser.parse_args()
    if args.interval < 30:
        parser.error("Interval must be at least 30 seconds")
    try:
        token = read_agent_token() if args.push else None
        print("Modem username: ", end="", file=sys.stderr, flush=True)
        username = input()
        password = getpass.getpass("Modem password: ")
        key, cookie = login(username, password)
        del password
        print("Authentication successful; collecting metrics.", file=sys.stderr)
        while True:
            started = time.monotonic()
            metrics = collect(key, cookie)
            print(json.dumps(metrics, indent=2, allow_nan=False), flush=True)
            if args.push:
                push(metrics, token, args.interval)
            if not args.watch:
                break
            time.sleep(max(0, args.interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        print("Collector stopped.", file=sys.stderr)
        return 130
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        AttributeError,
        EOFError,
        http.client.HTTPException,
    ) as exc:
        # Do not print raw response data or session secrets in errors.
        print(
            str(exc)
            if type(exc) is RuntimeError
            else f"Request failed ({type(exc).__name__})",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
