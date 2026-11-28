"""Exercise the lecturer's running Ocelot gateway against the real User Profile API."""
import argparse
import json
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def request(base, method, path, token=None, body=None, extra=None):
    headers = {"Accept": "application/json", **(extra or {})}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = Request(base.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15) as response:
            status, raw = response.status, response.read()
    except HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        result = json.loads(raw) if raw else None
    except (ValueError, UnicodeDecodeError):
        result = raw.decode("utf-8", errors="replace")
    return status, result


def expect(label, result, status):
    actual, body = result
    if actual != status:
        raise AssertionError(f"{label}: expected {status}, received {actual}")
    print(f"PASS {label}: {status}", flush=True)
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--service", default="http://localhost:5194")
    args = parser.parse_args()
    gateway, service = args.gateway, args.service
    user_id, other_id, admin_id = (str(uuid.uuid4()) for _ in range(3))

    def issue(subject, role, scope):
        response = expect("local token faucet", request(gateway, "POST", "/faucet",
                          body={"claims": {"sub": subject, "role": role, "scope": scope}}), 200)
        return response["value"]

    admin_read = issue(admin_id, "admin", "profile.read")
    admin_write = issue(admin_id, "admin", "profile.write")
    member = issue(user_id, "member", "profile.read")
    wrong_scope = issue(admin_id, "admin", "other.read")
    member_wrong_scope = issue(user_id, "member", "other.read")
    internal = issue(admin_id, "internal-service", "profile.internal.read")
    internal_wrong_scope = issue(admin_id, "internal-service", "profile.read")
    internal_wrong_role = issue(admin_id, "member", "profile.internal.read")
    public = "/user-profiles"
    direct = "/api/user-profiles"
    internal_path = "/internal/user-profiles/" + user_id

    expect("no token", request(gateway, "GET", public), 401)
    expect("invalid token", request(gateway, "GET", public, "invalid-token"), 401)
    expect("wrong scope", request(gateway, "GET", public, wrong_scope), 403)
    expect("wrong role", request(gateway, "GET", public, member,
                               extra={"X-Role": "admin"}), 403)
    expect("wrong self scope", request(gateway, "GET", public + "/me", member_wrong_scope), 403)
    expect("direct API rejects missing JWT", request(service, "GET", direct), 401)
    expect("direct API rejects invalid JWT", request(service, "GET", direct, "invalid-token"), 401)

    created = False
    payload = {"userId": user_id, "displayName": "Gateway check", "bio": "Local verification"}
    try:
        expect("read token cannot write", request(gateway, "POST", public, admin_read, payload), 403)
        expect("create through gateway", request(gateway, "POST", public, admin_write, payload), 201)
        created = True
        expected = expect("direct lookup", request(service, "GET", direct + "/" + user_id, admin_read), 200)
        forwarded = expect("gateway lookup", request(gateway, "GET", public + "/" + user_id, admin_read), 200)
        assert forwarded == expected and forwarded["userId"] == user_id, "Gateway response differs from direct API"
        print("PASS method, route and response agree", flush=True)
        self_profile = expect("JWT subject overrides supplied identity headers",
                              request(gateway, "GET", public + "/me", member,
                                      extra={"X-UserId": other_id, "X-Role": "admin"}), 200)
        assert self_profile == expected, "Self route did not resolve the authenticated subject"
        expect("member cannot read another profile directly", request(service, "GET", direct + "/" + other_id, member), 403)
        expect("member cannot list profiles", request(gateway, "GET", public, member), 403)

        for base, label in ((gateway, "gateway"), (service, "receiving API")):
            expect(label + " internal route without token", request(base, "GET", internal_path), 401)
            expect(label + " internal route with invalid token", request(base, "GET", internal_path, "invalid-token"), 401)
            expect(label + " internal route wrong role", request(base, "GET", internal_path, internal_wrong_role), 403)
            expect(label + " internal route wrong scope", request(base, "GET", internal_path, internal_wrong_scope), 403)
            received = expect(label + " internal route valid service token", request(base, "GET", internal_path, internal), 200)
            assert received == expected, "Internal response differs from direct profile"

        update = {"displayName": "Updated through Ocelot", "bio": "Local verification"}
        updated = expect("update through gateway", request(gateway, "PUT", public + "/" + user_id, admin_write, update), 200)
        assert updated["displayName"] == update["displayName"]
        profiles = expect("list through gateway", request(gateway, "GET", public, admin_read), 200)
        assert any(profile == updated for profile in profiles)
        expect("delete through gateway", request(gateway, "DELETE", public + "/" + user_id, admin_write), 204)
        created = False
        expect("deleted profile is absent", request(service, "GET", direct + "/" + user_id, admin_read), 404)
    finally:
        if created:
            expect("remove test profile", request(service, "DELETE", direct + "/" + user_id, admin_write), 204)
    print("Gateway routing, JWT authorization and identity transformation passed.", flush=True)


if __name__ == "__main__":
    main()
