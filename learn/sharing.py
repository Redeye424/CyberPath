"""
Share course progress with a Streak todo.

Streak gives every "site or course" todo a private webhook link
(https://your-streak-site/todos/hook/<secret>/). We POST
{"completed": 3, "total": 4} to it and the todo's progress bar moves.

Because the *server* makes this request to a URL a *user* typed in, this is a
textbook SSRF (server-side request forgery) risk, so this module does what you
would expect from a security course:

  * only https:// links, and only to public internet addresses
    (loopback, private, link-local and cloud-metadata addresses are refused)
  * the link must look like a Streak webhook (/todos/hook/<token>/)
  * no usernames/passwords inside the URL
  * the name is resolved once and we connect to that exact address, so DNS
    can't be swapped to a private address between "check" and "use"
  * redirects are never followed
  * short timeout and a tiny response limit

For local development (Streak on http://localhost:8000) set the environment
variable CYBERPATH_ALLOW_PRIVATE_WEBHOOKS=1 to relax the https/public rules.
"""
import http.client
import ipaddress
import json
import socket
import ssl
import urllib.request
from urllib.parse import urlsplit

WEBHOOK_PATH_PREFIX = "/todos/hook/"
MAX_URL_LENGTH = 500
MAX_RESPONSE_BYTES = 4096
TIMEOUT_SECONDS = 5


class WebhookError(Exception):
    """A problem with the link or sending to it. The message is safe to show the user."""


def _is_public(address):
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # ::ffff:127.0.0.1 is really 127.0.0.1
    return ip.is_global


def validate_webhook_url(url, allow_private=False, resolver=socket.getaddrinfo):
    """
    Check a link. Returns ``(clean_url, ip_to_connect_to)`` or raises WebhookError.
    ``resolver`` can be swapped out in tests.
    """
    if not isinstance(url, str):
        raise WebhookError("Paste the full link from Streak.")
    url = url.strip()
    if not url or len(url) > MAX_URL_LENGTH:
        raise WebhookError("Paste the full link from Streak (it is shorter than 500 characters).")

    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise WebhookError("That doesn't look like a valid link.")

    allowed_schemes = {"https", "http"} if allow_private else {"https"}
    if parts.scheme not in allowed_schemes:
        raise WebhookError("The link must start with https://")
    if not parts.hostname:
        raise WebhookError("That link has no website name in it.")
    if parts.username is not None or parts.password is not None:
        raise WebhookError("The link must not contain a username or password.")

    path = parts.path
    if not path.startswith(WEBHOOK_PATH_PREFIX) or len(path) < len(WEBHOOK_PATH_PREFIX) + 8:
        raise WebhookError("That doesn't look like a Streak progress link (it should contain /todos/hook/...).")

    default_port = 443 if parts.scheme == "https" else 80
    try:
        infos = resolver(parts.hostname, port or default_port, type=socket.SOCK_STREAM)
    except OSError:
        raise WebhookError("Couldn't find that website. Check the link.")

    addresses = []
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise WebhookError("Couldn't find that website. Check the link.")

    if not allow_private and not all(_is_public(address) for address in addresses):
        raise WebhookError("That link points at a private or internal address, which isn't allowed.")

    return url, addresses[0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """Connects to a fixed IP address while still sending the real Host header."""

    def __init__(self, host, port, pinned_ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = pinned_ip

    def connect(self):
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Same, but TLS still checks the certificate against the real host name."""

    def __init__(self, host, port, pinned_ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = pinned_ip
        self._tls_context = ssl.create_default_context()

    def connect(self):
        raw = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        self.sock = self._tls_context.wrap_socket(raw, server_hostname=self.host)


def outbound_proxy(scheme="https"):
    """
    (host, port) of the HTTP proxy this server must use for outbound requests, or None.
    Some hosts (for example PythonAnywhere free accounts) only allow internet access through a proxy,
    and announce it with the usual https_proxy environment variable.
    """
    value = urllib.request.getproxies().get(scheme)
    if not value:
        return None
    parts = urlsplit(value if "://" in value else "http://" + value)
    if not parts.hostname:
        return None
    return parts.hostname, parts.port or 3128


def _describe_response(status, body):
    """Turn Streak's answer into a short message. Returns (ok, message)."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}

    if status == 200 and data.get("ok"):
        message = "Shared. Streak now shows %s%%" % data.get("percent", "?")
        if data.get("complete"):
            message += " and the todo is complete!"
        return True, message
    if status == 404:
        return False, "Streak didn't recognise that link. Copy it again from the todo's Connect button."
    if status == 400:
        return False, "Streak couldn't read the progress we sent."
    if 300 <= status < 400:
        return False, "Streak redirected us, which we don't follow. Check the link."
    return False, "Streak answered with an error (%s)." % status


def send_progress(url, completed, total, allow_private=False, resolver=socket.getaddrinfo):
    """
    POST progress to a Streak webhook. Returns ``(ok, message)`` and never raises,
    so a slow or broken Streak can't break completing a lesson.
    """
    try:
        clean_url, ip = validate_webhook_url(url, allow_private=allow_private, resolver=resolver)
    except WebhookError as error:
        return False, str(error)

    parts = urlsplit(clean_url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    target = parts.path + ("?" + parts.query if parts.query else "")
    body = json.dumps({"completed": int(completed), "total": int(total), "source": "CyberPath"}).encode()

    proxy = outbound_proxy() if parts.scheme == "https" else None
    if proxy:
        # The host only lets us out through a proxy. We still checked above that the name resolves to public
        # addresses, the certificate is still checked against the real host name, and the proxy applies its own rules.
        connection = http.client.HTTPSConnection(proxy[0], proxy[1], timeout=TIMEOUT_SECONDS,
                                                 context=ssl.create_default_context())
        connection.set_tunnel(parts.hostname, port)
    else:
        connection_class = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
        connection = connection_class(parts.hostname, port, ip, TIMEOUT_SECONDS)
    try:
        connection.request("POST", target, body=body, headers={
            "Content-Type": "application/json",
            "User-Agent": "CyberPath-progress-sharing/1.0",
        })
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE_BYTES)
        return _describe_response(response.status, data)
    except ssl.SSLCertVerificationError:
        return False, "Streak's security certificate couldn't be verified."
    except (OSError, http.client.HTTPException) as error:
        if "Tunnel connection failed: 403" in str(error):
            return False, ("This server's network blocked the connection to Streak. On a PythonAnywhere free account only "
                           "allowlisted websites can be reached, so Streak has to be on that list.")
        return False, "Couldn't reach Streak (%s)." % type(error).__name__
    finally:
        connection.close()
