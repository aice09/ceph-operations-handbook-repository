#!/usr/bin/env python3
"""Small client for the Ceph Dashboard REST API (Squid, Tentacle, Umbrella).

Environment:
  CEPH_DASHBOARD_URL            for example https://ceph-mon-01.example.com:8443
  CEPH_DASHBOARD_USER           a dedicated user; read-only is enough for the report
  CEPH_DASHBOARD_PASSWORD_FILE  file with the password (mode 0600)
  REQUESTS_CA_BUNDLE            CA file, if the dashboard certificate is from a private CA

Run it to print health, capacity, OSD and pool state.
Exit codes: 0 HEALTH_OK, 1 HEALTH_WARN, 2 HEALTH_ERR or API failure.
"""
import os
import sys
import time

import requests


class DashboardError(Exception):
    pass


class Dashboard:
    def __init__(self, url, user, password, timeout=30):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.credentials = {"username": user, "password": password}
        self.http = requests.Session()

    def __enter__(self):
        self.login()
        return self

    def __exit__(self, *exc):
        # Revoke the token, but never hide the error that ended the block.
        try:
            self.call("POST", "/api/auth/logout", json={})
        except (DashboardError, requests.RequestException):
            pass

    def login(self):
        self.http.headers.pop("Authorization", None)
        token = self._send("POST", "/api/auth", json=self.credentials).json()["token"]
        # The server also sets a cookie; use one mechanism only.
        self.http.cookies.clear()
        self.http.headers["Authorization"] = f"Bearer {token}"

    def _send(self, method, path, version="1.0", **kwargs):
        r = self.http.request(
            method,
            self.url + path,
            headers={"Accept": f"application/vnd.ceph.api.v{version}+json"},
            timeout=self.timeout,
            allow_redirects=False,  # a standby mgr redirects; a followed POST loses its body
            **kwargs,
        )
        if r.is_redirect:
            raise DashboardError(f"redirected to {r.headers['Location']}: use the active mgr's URL")
        if not r.ok:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text[:200]
            raise DashboardError(f"{method} {path}: HTTP {r.status_code}: {detail}")
        return r

    def call(self, method, path, version="1.0", **kwargs):
        """Return the decoded body (None if empty). For HTTP 202, wait for the task."""
        r = self._send(method, path, version, **kwargs)
        body = r.json() if r.content else None
        if r.status_code == 202 and isinstance(body, dict) and "name" in body:
            return self.wait_task(body)
        return body

    def wait_task(self, task, limit=600):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            tasks = self._send("GET", "/api/task", params={"name": task["name"]}).json()
            for done in tasks["finished_tasks"]:
                if done["metadata"] == task["metadata"]:
                    if not done["success"]:
                        # openapi.yaml types "exception" as a boolean, so it is not printed
                        raise DashboardError(f"task {task['name']} failed")
                    return done["ret_value"]
            time.sleep(2)
        raise DashboardError(f"task {task['name']} is still running after {limit} s")


def main():
    with open(os.environ["CEPH_DASHBOARD_PASSWORD_FILE"], encoding="utf-8") as f:
        password = f.read().rstrip("\n")
    with Dashboard(os.environ["CEPH_DASHBOARD_URL"], os.environ["CEPH_DASHBOARD_USER"], password) as api:
        health = api.call("GET", "/api/health/minimal")["health"]
        capacity = api.call("GET", "/api/health/get_cluster_capacity")
        osds = api.call("GET", "/api/osd", version="1.1", params={"limit": -1})
        pools = api.call("GET", "/api/pool", params={"attrs": "pool_name,type,size,pg_num"})

    print(f"health    {health['status']}")
    for check in health["checks"]:
        print(f"          {check['type']}: {check['summary']['message']}")
    used = 100 * capacity["total_used_raw_bytes"] / capacity["total_bytes"]
    print(f"capacity  {used:.1f}% raw used of {capacity['total_bytes'] / 2**40:.2f} TiB")
    up, inside = sum(o["up"] for o in osds), sum(o["in"] for o in osds)
    print(f"osds      {len(osds)} total, {up} up, {inside} in")
    for p in pools:
        print(f"pool      {p['pool_name']} {p['type']} size={p['size']} pg_num={p['pg_num']}")
    return {"HEALTH_OK": 0, "HEALTH_WARN": 1}.get(health["status"], 2)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (DashboardError, requests.RequestException) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
